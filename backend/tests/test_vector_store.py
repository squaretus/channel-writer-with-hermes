"""vector_store: детерминированное имя коллекции (на модель+dims) и форма точки Qdrant."""
import uuid

from app.services import vector_store


def test_collection_name_is_deterministic_and_slugged():
    n1 = vector_store.collection_name("openai_compat", "text-embedding-3-small", 1536)
    n2 = vector_store.collection_name("openai_compat", "text-embedding-3-small", 1536)
    assert n1 == n2
    assert n1 == "news__openai_compat__text_embedding_3_small__1536"
    # разная размерность/модель → разная коллекция
    assert vector_store.collection_name("gemini", "gemini-embedding-001", 3072) != n1


def test_make_point_payload_shape():
    mid = uuid.uuid4()
    p = vector_store.make_point(message_id=mid, status="posted", kind="chunk",
                                chunk_index=2, vector=[0.1, 0.2])
    assert p.payload["message_id"] == str(mid)
    assert p.payload["status"] == "posted"
    assert p.payload["kind"] == "chunk"
    assert p.payload["chunk_index"] == 2
    assert p.vector == [0.1, 0.2]
