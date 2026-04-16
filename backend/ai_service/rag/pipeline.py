from __future__ import annotations

import re
import textwrap

from django.conf import settings
from django.db.models import Q

try:
    from openai import OpenAI
except Exception:  # pragma: no cover - optional dependency
    OpenAI = None

from product_service.models import Product, Review

from .embeddings import EmbeddingService
from .faiss_store import FaissVectorStore


class RAGPipeline:
    _STOPWORDS = {
        "toi",
        "can",
        "hoc",
        "cho",
        "mua",
        "nhu",
        "cau",
        "duoi",
        "tren",
        "gia",
        "ve",
        "mot",
        "san",
        "pham",
    }

    def __init__(self):
        self.embedding_service = EmbeddingService(settings.EMBEDDING_MODEL_NAME)
        self.vector_store = FaissVectorStore(
            index_path=settings.RAG_INDEX_PATH,
            metadata_path=settings.RAG_META_PATH,
            dimension=384,
        )

    def _build_documents(self) -> list[dict]:
        documents = []

        products = Product.objects.filter(is_active=True).select_related("category")
        for product in products:
            documents.append(
                {
                    "text": f"Product: {product.name}. Category: {product.category.name}. Description: {product.description}",
                    "metadata": {
                        "source": "product",
                        "product_id": product.id,
                        "name": product.name,
                        "category": product.category.name,
                        "price": str(product.price),
                    },
                }
            )

        reviews = Review.objects.select_related("product")[:20000]
        for review in reviews:
            if not review.comment:
                continue
            documents.append(
                {
                    "text": f"Review for {review.product.name}: {review.comment}",
                    "metadata": {
                        "source": "review",
                        "product_id": review.product_id,
                        "rating": review.rating,
                    },
                }
            )

        return documents

    def rebuild_index(self) -> dict:
        documents = self._build_documents()
        texts = [doc["text"] for doc in documents]
        payloads = [{"text": doc["text"], **doc["metadata"]} for doc in documents]

        self.vector_store.reset()
        if texts:
            vectors = self.embedding_service.embed_texts(texts)
            self.vector_store.add(vectors=vectors, payloads=payloads)
        self.vector_store.save()

        return {
            "status": "ok",
            "documents_indexed": len(documents),
            "index_total": self.vector_store.count,
        }

    def retrieve(self, question: str, top_k: int = 5) -> list[dict]:
        query_vector = self.embedding_service.embed_texts([question])
        hits = self.vector_store.search(query_vector=query_vector, top_k=top_k)
        contexts = [
            {
                "score": round(hit["score"], 6),
                **hit["payload"],
            }
            for hit in hits
        ]

        keywords = self._extract_keywords(question)
        contexts = self._rerank_with_keywords(contexts=contexts, keywords=keywords)

        if keywords and not self._has_keyword_hit(contexts, keywords):
            contexts.extend(self._keyword_fallback_contexts(keywords=keywords, top_k=top_k))

        deduped = []
        seen = set()
        for context in contexts:
            key = (
                context.get("source"),
                context.get("product_id"),
                context.get("name"),
                context.get("text"),
            )
            if key in seen:
                continue
            seen.add(key)
            deduped.append(context)

        deduped.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
        return deduped[:top_k]

    def _extract_keywords(self, question: str) -> list[str]:
        normalized = question.lower()
        keywords = {
            token
            for token in re.findall(r"[a-z0-9]{4,}", normalized)
            if token not in self._STOPWORDS
        }

        intent_aliases = {
            "laptop": ["laptop", "notebook", "macbook"],
            "phone": ["phone", "smartphone", "iphone", "android"],
            "watch": ["watch", "dongho"],
            "book": ["book", "sach"],
        }
        for key, aliases in intent_aliases.items():
            if any(alias in normalized for alias in aliases):
                keywords.add(key)

        return list(keywords)

    def _keyword_match_score(self, context: dict, keywords: list[str]) -> float:
        if not keywords:
            return 0.0

        blob = " ".join(
            [
                str(context.get("name", "")).lower(),
                str(context.get("category", "")).lower(),
                str(context.get("text", "")).lower(),
            ]
        )
        tokens = set(re.findall(r"[a-z0-9]+", blob))
        name_tokens = set(re.findall(r"[a-z0-9]+", str(context.get("name", "")).lower()))
        category_tokens = set(re.findall(r"[a-z0-9]+", str(context.get("category", "")).lower()))
        score = 0.0
        for keyword in keywords:
            if keyword in tokens:
                score += 5.0
                if keyword in name_tokens:
                    score += 2.0
                if keyword in category_tokens:
                    score += 1.0
        return score

    def _rerank_with_keywords(self, contexts: list[dict], keywords: list[str]) -> list[dict]:
        if not contexts or not keywords:
            return contexts

        ranked = []
        for context in contexts:
            adjusted = dict(context)
            adjusted["score"] = round(float(context.get("score", 0.0)) + self._keyword_match_score(context, keywords), 6)
            ranked.append(adjusted)
        ranked.sort(key=lambda item: item.get("score", 0.0), reverse=True)
        return ranked

    def _has_keyword_hit(self, contexts: list[dict], keywords: list[str]) -> bool:
        if not keywords:
            return bool(contexts)
        return any(self._keyword_match_score(context, keywords) > 0 for context in contexts)

    def _keyword_fallback_contexts(self, keywords: list[str], top_k: int) -> list[dict]:
        if not keywords:
            return []

        query = Q()
        for keyword in keywords:
            query |= Q(name__icontains=keyword) | Q(description__icontains=keyword) | Q(category__name__icontains=keyword)

        products = (
            Product.objects.filter(is_active=True)
            .select_related("category")
            .filter(query)
            .order_by("-cached_rating", "-review_count", "-created_at")[:top_k]
        )

        return [
            {
                "score": 2.0,
                "text": f"Product: {product.name}. Category: {product.category.name}. Description: {product.description}",
                "source": "product",
                "product_id": product.id,
                "name": product.name,
                "category": product.category.name,
                "price": str(product.price),
            }
            for product in products
        ]

    def _generate_with_openai(self, question: str, contexts: list[dict]) -> str | None:
        if not settings.OPENAI_API_KEY or OpenAI is None:
            return None

        context_lines = [f"- {ctx.get('text', '')}" for ctx in contexts[:6]]
        context_block = "\n".join(context_lines)
        prompt = textwrap.dedent(
            f"""
            You are an ecommerce assistant.
            Answer in concise Vietnamese.

            User question:
            {question}

            Retrieved context:
            {context_block}
            """
        ).strip()

        try:
            client = OpenAI(api_key=settings.OPENAI_API_KEY)
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
            )
            return response.choices[0].message.content
        except Exception:
            return None

    def _generate_fallback(self, question: str, contexts: list[dict]) -> str:
        if not contexts:
            return (
                "Minh chua co du ngu canh san pham de tra loi chinh xac. "
                "Ban co the mo ta them nhu cau hoac tu khoa san pham ban quan tam."
            )

        product_names = []
        for context in contexts:
            name = context.get("name")
            if name and name not in product_names:
                product_names.append(name)

        top_products = ", ".join(product_names[:3]) or "mot so san pham lien quan"
        return (
            f"Dua tren du lieu hien co, cac san pham phu hop gom: {top_products}. "
            f"Neu ban muon, minh co the loc tiep theo muc gia, thuong hieu hoac muc dich su dung cho cau hoi: '{question}'."
        )

    def answer_query(self, question: str, user_id: str, top_k: int = 5) -> dict:
        contexts = self.retrieve(question=question, top_k=top_k)
        index_stale = False

        if not contexts:
            self.rebuild_index()
            contexts = self.retrieve(question=question, top_k=top_k)
            index_stale = True

        answer = self._generate_with_openai(question=question, contexts=contexts)
        if not answer:
            answer = self._generate_fallback(question=question, contexts=contexts)

        return {
            "user_id": user_id,
            "answer": answer,
            "contexts": contexts,
            "index_stale": index_stale,
        }
