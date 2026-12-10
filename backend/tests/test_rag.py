import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app import main as main_module
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import SymptomLog
from backend.app.routers.rag import _patient_symptom_context
from backend.app.rag import chains, ingest, retriever


@pytest.fixture()
def temp_chroma_dir(tmp_path):
    """Provide an isolated temporary ChromaDB directory."""
    return tmp_path / "chroma_test_db"


@pytest.fixture()
def patient_client(tmp_path, monkeypatch):
    """Provide a test client with an isolated SQLite database for patient records."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'rag_patient_test.db'}",
        connect_args={"check_same_thread": False},
    )
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    main_module.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main_module.app) as test_client:
            yield test_client, session_factory
    finally:
        main_module.app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _add_symptom(session_factory, patient_id: str, description: str, severity: int = 4):
    with session_factory() as db:
        db.add(
            SymptomLog(
                patient_id=patient_id,
                symptom_description=description,
                severity=severity,
                timestamp=datetime(2026, 12, 1, tzinfo=timezone.utc),
            )
        )
        db.commit()


def test_ingest_and_duplicate_prevention(temp_chroma_dir):
    first_stats = ingest.ingest_knowledge_base(persist_directory=temp_chroma_dir)
    assert first_stats["documents_processed"] == 4
    assert first_stats["chunks_total"] > 0
    assert first_stats["chunks_added"] == first_stats["chunks_total"]
    assert first_stats["chunks_skipped"] == 0

    second_stats = ingest.ingest_knowledge_base(persist_directory=temp_chroma_dir)
    assert second_stats["documents_processed"] == 4
    assert second_stats["chunks_total"] == first_stats["chunks_total"]
    assert second_stats["chunks_added"] == 0
    assert second_stats["chunks_skipped"] == first_stats["chunks_total"]


def test_retrieval_and_source_metadata_preservation(temp_chroma_dir):
    ingest.ingest_knowledge_base(persist_directory=temp_chroma_dir)

    docs = retriever.retrieve_relevant_chunks(
        query="What are common signs of dehydration?",
        persist_directory=temp_chroma_dir,
        top_k=3,
    )
    assert 1 <= len(docs) <= 3
    for doc in docs:
        assert "source_title" in doc.metadata
        assert "source_url" in doc.metadata
        assert doc.metadata["source_url"].startswith("https://medlineplus.gov/")

    titles = [doc.metadata["source_title"] for doc in docs]
    assert any("Dehydration" in title for title in titles)


def test_irrelevant_question_returns_safe_fallback_without_llm(temp_chroma_dir, monkeypatch):
    ingest.ingest_knowledge_base(persist_directory=temp_chroma_dir)

    called = {"llm": False}

    def fail_if_called(api_key: str, model: str):
        called["llm"] = True
        raise AssertionError("LLM should not be called for irrelevant questions")

    monkeypatch.setattr(chains, "_build_llm", fail_if_called)

    response = chains.answer_health_question(
        question="What is the capital city of France and how tall is the Eiffel Tower?",
        persist_directory=temp_chroma_dir,
    )
    assert called["llm"] is False
    assert response.sources == []
    assert response.answer == chains.INSUFFICIENT_INFO_ANSWER
    assert "headache, fever, dehydration, and the common cold" in response.answer
    assert "emergency medical services" not in response.answer.lower()


def test_rag_empty_question_validation():
    client = TestClient(app)
    for bad_question in ["", "   ", "\n\t"]:
        resp = client.post("/rag/ask", json={"question": bad_question})
        assert resp.status_code == 422


def test_rag_question_max_length_boundary(monkeypatch):
    client = TestClient(app)

    too_long_question = "q" * 1001
    err_resp = client.post("/rag/ask", json={"question": too_long_question})
    assert err_resp.status_code == 422

    valid_question = "q" * 1000
    monkeypatch.setattr(
        "backend.app.routers.rag.answer_health_question",
        lambda question: {
            "question": question,
            "answer": chains.INSUFFICIENT_INFO_ANSWER,
            "sources": [],
        },
    )
    ok_resp = client.post("/rag/ask", json={"question": valid_question})
    assert ok_resp.status_code == 200
    assert len(ok_resp.json()["question"]) == 1000


def test_rag_grounded_answer_with_mocked_gemini(temp_chroma_dir, monkeypatch):
    ingest.ingest_knowledge_base(persist_directory=temp_chroma_dir)
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")

    captured = {}

    def fake_build_llm(api_key: str, model: str):
        def _invoke(prompt_value):
            captured["prompt"] = prompt_value.to_string()
            return AIMessage(
                content=(
                    "Common cold symptoms often include a runny or stuffy nose, sore throat, "
                    "and cough (MedlinePlus - Common Cold)."
                )
            )

        return RunnableLambda(_invoke)

    monkeypatch.setattr(chains, "_build_llm", fake_build_llm)
    monkeypatch.setattr(chains, "DEFAULT_CHROMA_DIR", temp_chroma_dir)

    # Point router's default call to temp_chroma_dir via chains.answer_health_question default
    original_fn = chains.answer_health_question

    def wrapped_answer(question: str, **kwargs):
        kwargs.setdefault("persist_directory", temp_chroma_dir)
        return original_fn(question=question, **kwargs)

    monkeypatch.setattr("backend.app.routers.rag.answer_health_question", wrapped_answer)

    client = TestClient(app)
    resp = client.post("/rag/ask", json={"question": "What are common cold symptoms?"})
    assert resp.status_code == 200
    data = resp.json()

    assert data["question"] == "What are common cold symptoms?"
    assert "runny or stuffy nose" in data["answer"]
    assert len(data["sources"]) >= 1
    assert any("Common Cold" in s["title"] for s in data["sources"])
    assert any(s["url"] == "https://medlineplus.gov/commoncold.html" for s in data["sources"])
    assert "MedlinePlus - Common Cold" in captured["prompt"]


def test_format_context_groups_duplicate_sources_and_matches_source_list(monkeypatch):
    docs = [
        Document(
            page_content="Headache chunk 1.",
            metadata={"source_title": "MedlinePlus - Headache", "source_url": "https://medlineplus.gov/headache.html"},
        ),
        Document(
            page_content="Headache chunk 2.",
            metadata={"source_title": "MedlinePlus - Headache", "source_url": "https://medlineplus.gov/headache.html"},
        ),
        Document(
            page_content="Fever chunk 1.",
            metadata={"source_title": "MedlinePlus - Fever", "source_url": "https://medlineplus.gov/fever.html"},
        ),
    ]

    formatted = chains._format_context(docs)
    assert "[Source 1: MedlinePlus - Headache (https://medlineplus.gov/headache.html)]" in formatted
    assert "Headache chunk 1.\n\nHeadache chunk 2." in formatted
    assert "[Source 2: MedlinePlus - Fever (https://medlineplus.gov/fever.html)]" in formatted
    assert "[Source 3:" not in formatted

    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    monkeypatch.setattr(chains, "retrieve_relevant_chunks", lambda **kwargs: docs)
    monkeypatch.setattr(
        chains,
        "_build_llm",
        lambda api_key, model: RunnableLambda(
            lambda prompt: AIMessage(content="Grounded answer [Source 1] [Source 2].")
        ),
    )

    resp = chains.answer_health_question(question="Headache and fever info?")
    assert len(resp.sources) == 2
    assert resp.sources[0].title == "MedlinePlus - Headache"
    assert resp.sources[0].url == "https://medlineplus.gov/headache.html"
    assert resp.sources[1].title == "MedlinePlus - Fever"
    assert resp.sources[1].url == "https://medlineplus.gov/fever.html"


def test_patient_symptom_retrieval_is_scoped_to_requested_patient(patient_client):
    _, session_factory = patient_client
    _add_symptom(session_factory, "patient-a", "Headache", severity=7)
    _add_symptom(session_factory, "patient-b", "Private patient B symptom", severity=10)

    with session_factory() as db:
        context = _patient_symptom_context(db, "patient-a")

    assert "Headache" in context
    assert "severity 7/10" in context
    assert "Private patient B symptom" not in context


def test_patient_question_prompt_never_contains_another_patients_records(patient_client, monkeypatch):
    client, session_factory = patient_client
    _add_symptom(session_factory, "patient-a", "Headaches on several mornings", severity=6)
    _add_symptom(session_factory, "patient-b", "Private patient B symptom", severity=10)
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    monkeypatch.setattr(chains, "retrieve_relevant_chunks", lambda **kwargs: [])

    captured = {}

    def fake_build_llm(api_key: str, model: str):
        def invoke(prompt_value):
            captured["prompt"] = prompt_value.to_string()
            return AIMessage(content="The selected patient recorded headaches at severity 6/10.")

        return RunnableLambda(invoke)

    monkeypatch.setattr(chains, "_build_llm", fake_build_llm)
    response = client.post(
        "/rag/ask",
        json={"question": "What symptoms did I record?", "patient_id": "patient-a"},
    )

    assert response.status_code == 200
    assert "Headaches on several mornings" in captured["prompt"]
    assert "Private patient B symptom" not in captured["prompt"]
    assert "Patient-Recorded Symptom Context" in captured["prompt"]
    assert "The selected patient recorded headaches" in response.json()["answer"]


def test_selected_patient_with_no_records_is_disclosed(patient_client, monkeypatch):
    client, _ = patient_client
    monkeypatch.setattr(chains, "retrieve_relevant_chunks", lambda **kwargs: [])

    response = client.post(
        "/rag/ask",
        json={"question": "What symptoms have I recorded?", "patient_id": "empty-patient"},
    )

    assert response.status_code == 200
    assert response.json()["answer"].startswith(
        "No symptom records were found for the selected patient (empty-patient)."
    )
    assert response.json()["answer"].endswith(chains.INSUFFICIENT_INFO_ANSWER)
    assert response.json()["sources"] == []
