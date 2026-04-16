from __future__ import annotations

import hashlib
import math

try:
    import numpy as np
except Exception:  # pragma: no cover - optional dependency
    np = None

try:
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover - optional dependency
    SentenceTransformer = None


class EmbeddingService:
    _model_cache: dict[str, object] = {}
    _dim = 384

    def __init__(self, model_name: str):
        self.model_name = model_name

    def _get_model(self):
        if SentenceTransformer is None:
            return None
        model = self._model_cache.get(self.model_name)
        if not model:
            model = SentenceTransformer(self.model_name)
            self._model_cache[self.model_name] = model
        return model

    def _normalize_vector(self, vector: list[float]) -> list[float]:
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def _fallback_embedding(self, text: str, dim: int = 384):
        seed = int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)
        vector = []
        for idx in range(dim):
            value = ((seed + idx * 1103515245 + 12345) % 2_147_483_647) / 2_147_483_647
            vector.append((value * 2.0) - 1.0)
        return self._normalize_vector(vector)

    def _to_result_matrix(self, vectors: list[list[float]]):
        if np is None:
            return vectors
        return np.array(vectors, dtype="float32")

    def embed_texts(self, texts: list[str]):
        texts = [text.strip() for text in texts if text and text.strip()]
        if not texts:
            if np is None:
                return []
            return np.zeros((0, self._dim), dtype="float32")

        try:
            model = self._get_model()
            if model is None:
                raise RuntimeError("SentenceTransformer dependency is not available.")
            vectors = model.encode(texts, normalize_embeddings=True)
            normalized = [self._normalize_vector([float(v) for v in vector]) for vector in vectors]
            return self._to_result_matrix(normalized)
        except Exception:
            vectors = [self._fallback_embedding(text) for text in texts]
            return self._to_result_matrix(vectors)
