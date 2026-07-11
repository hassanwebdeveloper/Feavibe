from __future__ import annotations

import threading
from typing import Any, Optional

from app.core.config import settings

# Local, embedded Qdrant is not safe for concurrent client instances, so we use
# a single shared client guarded by a lock.
_lock = threading.Lock()
_client = None
_model_ready = False


def _collection(project_id: int) -> str:
    return f"project_{project_id}"


def _get_client():
    global _client, _model_ready
    if _client is None:
        from qdrant_client import QdrantClient

        _client = QdrantClient(path=str(settings.QDRANT_PATH))
        _client.set_model(settings.EMBEDDING_MODEL)
        _model_ready = True
    return _client


class SearchIndex:
    """Semantic search over features/components/files using fastembed + Qdrant."""

    @staticmethod
    def index_documents(project_id: int, documents: list[dict[str, Any]]) -> bool:
        """documents: [{id:int, text:str, payload:dict}]. Returns success flag."""
        if not documents:
            return True
        try:
            with _lock:
                client = _get_client()
                name = _collection(project_id)
                try:
                    client.delete_collection(name)
                except Exception:
                    pass
                client.add(
                    collection_name=name,
                    documents=[d["text"] for d in documents],
                    metadata=[d["payload"] for d in documents],
                    ids=[d["id"] for d in documents],
                )
            return True
        except Exception:
            return False

    @staticmethod
    def search(project_id: int, query: str, limit: int = 20) -> list[dict[str, Any]]:
        try:
            with _lock:
                client = _get_client()
                hits = client.query(
                    collection_name=_collection(project_id),
                    query_text=query,
                    limit=limit,
                )
            out: list[dict[str, Any]] = []
            for h in hits:
                payload = dict(getattr(h, "metadata", None) or {})
                payload["score"] = float(getattr(h, "score", 0.0) or 0.0)
                out.append(payload)
            return out
        except Exception:
            return []

    @staticmethod
    def delete(project_id: int) -> None:
        try:
            with _lock:
                client = _get_client()
                client.delete_collection(_collection(project_id))
        except Exception:
            pass
