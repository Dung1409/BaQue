from __future__ import annotations

import math
import pickle
from pathlib import Path

try:
    import numpy as np
except Exception:  # pragma: no cover - optional dependency
    np = None

try:
    import faiss
except Exception:  # pragma: no cover - optional dependency
    faiss = None


class FaissVectorStore:
    def __init__(self, index_path: str, metadata_path: str, dimension: int = 384):
        self.index_path = Path(index_path)
        self.metadata_path = Path(metadata_path)
        self.dimension = dimension
        self._use_faiss = faiss is not None and np is not None

        self.index = faiss.IndexFlatIP(self.dimension) if self._use_faiss else None
        self._vectors: list[list[float]] = []
        self.metadata: list[dict] = []
        self._load()

    @property
    def count(self) -> int:
        if self._use_faiss and self.index is not None:
            return int(self.index.ntotal)
        return len(self._vectors)

    def _normalize_vector(self, vector: list[float]) -> list[float]:
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def _coerce_to_matrix(self, vectors) -> list[list[float]]:
        if np is not None and hasattr(vectors, "tolist"):
            vectors = vectors.tolist()
        if not vectors:
            return []
        if isinstance(vectors[0], (int, float)):
            return [[float(value) for value in vectors]]
        return [[float(value) for value in row] for row in vectors]

    def _load(self) -> None:
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.metadata_path.parent.mkdir(parents=True, exist_ok=True)

        if self._use_faiss and self.index_path.exists():
            self.index = faiss.read_index(str(self.index_path))
        if self._use_faiss and self.metadata_path.exists():
            with open(self.metadata_path, "rb") as meta_file:
                self.metadata = pickle.load(meta_file)
        if not self._use_faiss and self.index_path.exists():
            with open(self.index_path, "rb") as vector_file:
                payload = pickle.load(vector_file)
                vectors = payload.get("vectors", [])
                self._vectors = self._coerce_to_matrix(vectors)
                self.metadata = payload.get("metadata", [])

    def reset(self) -> None:
        if self._use_faiss:
            self.index = faiss.IndexFlatIP(self.dimension)
        else:
            self._vectors = []
        self.metadata = []

    def add(self, vectors, payloads: list[dict]) -> None:
        matrix = self._coerce_to_matrix(vectors)
        if not matrix:
            return
        if len(matrix[0]) != self.dimension:
            raise ValueError(f"Vector dimension mismatch. Expected {self.dimension}")

        if self._use_faiss and self.index is not None:
            vectors_np = np.asarray(matrix, dtype="float32")
            if vectors_np.size == 0:
                return
            faiss.normalize_L2(vectors_np)
            self.index.add(vectors_np)
        else:
            self._vectors.extend(self._normalize_vector(row) for row in matrix)
        self.metadata.extend(payloads)

    def search(self, query_vector, top_k: int = 5) -> list[dict]:
        if self.count == 0:
            return []

        matrix = self._coerce_to_matrix(query_vector)
        if not matrix:
            return []
        query = self._normalize_vector(matrix[0])

        if self._use_faiss and self.index is not None:
            query_np = np.asarray([query], dtype="float32")
            faiss.normalize_L2(query_np)
            scores, indices = self.index.search(query_np, top_k)
            scored = list(zip(scores[0].tolist(), indices[0].tolist()))
        else:
            scored = []
            for idx, vector in enumerate(self._vectors):
                score = sum(v * q for v, q in zip(vector, query))
                scored.append((score, idx))
            scored.sort(key=lambda item: item[0], reverse=True)
            scored = scored[:top_k]

        results = []
        for score, index in scored:
            if index == -1:
                continue
            results.append(
                {
                    "score": float(score),
                    "payload": self.metadata[index],
                }
            )
        return results

    def save(self) -> None:
        if self._use_faiss and self.index is not None:
            faiss.write_index(self.index, str(self.index_path))
            with open(self.metadata_path, "wb") as meta_file:
                pickle.dump(self.metadata, meta_file)
            return

        with open(self.index_path, "wb") as vector_file:
            pickle.dump({"vectors": self._vectors, "metadata": self.metadata}, vector_file)
