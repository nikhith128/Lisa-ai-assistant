from pathlib import Path

from fastapi.testclient import TestClient

from lisa.api.app import create_app
from lisa.audit import AuditLog
from lisa.brain import BrainService
from lisa.brain.persona import Persona
from lisa.memory import (
    MemoryStore,
    PersistentSessionStore,
    extract_candidate_memories,
    redact_sensitive,
)
from lisa.providers.echo import EchoTextProvider
from lisa.settings import Settings
from lisa.voice.echo import EchoVoiceProvider


def test_secret_redaction_and_extraction() -> None:
    text = "My token is api_key=AIzaSyFakeKey12345678901234567890"
    redacted, changed = redact_sensitive(text)
    assert changed is True
    assert "AIzaSyFakeKey" not in redacted
    assert "REDACTED" in redacted

    assert extract_candidate_memories("Remember that I like green tea") == [
        ("explicit", "I like green tea."),
        ("preference", "User prefers/likes green tea."),
    ]
    assert extract_candidate_memories("Remember my password=supersecret123") == []
    assert extract_candidate_memories("Forget green tea") == []


async def test_memory_persistence_across_reopen(tmp_path: Path) -> None:
    db_path = tmp_path / "lisa.db"
    store = MemoryStore(db_path)
    record, _ = await store.add_memory("User prefers concise replies.", category="preference")
    sessions = PersistentSessionStore(store, provider="echo")
    session = await sessions.get_or_create()
    brain = BrainService(
        provider=EchoTextProvider(),
        system_prompt=Persona().system_prompt,
        sessions=sessions,
        memory_store=store,
    )
    reply = await brain.respond(session, "Please remember that my favorite color is teal")
    assert reply.startswith("Echo:")
    store.close()

    reopened = MemoryStore(db_path)
    try:
        items = await reopened.list_memories()
        assert any(item.id == record.id for item in items)
        assert any("teal" in item.content.lower() for item in items)
        hits = await reopened.retrieve("favorite color teal")
        assert hits and "teal" in hits[0].content.lower()

        reopened_sessions = PersistentSessionStore(reopened, provider="echo")
        transcript = await reopened_sessions.transcript(session.id)
        assert transcript is not None
        assert len(transcript) == 2

        removed = await reopened.forget_matching("teal")
        assert removed == 1
    finally:
        reopened.close()


def test_memory_api_crud_and_export(tmp_path: Path) -> None:
    db_path = tmp_path / "lisa.db"
    config = Settings(
        _env_file=None,
        LISA_PROVIDER="echo",
        LISA_VOICE_PROVIDER="echo",
        LISA_WORKSPACE_ROOT=str(tmp_path),
        LISA_MEMORY_DB_PATH=str(db_path),
    )
    store = MemoryStore(db_path)
    audit = AuditLog(db_path)
    brain = BrainService(
        provider=EchoTextProvider(),
        system_prompt=Persona().system_prompt,
        sessions=PersistentSessionStore(store, provider="echo"),
        memory_store=store,
    )
    client = TestClient(
        create_app(
            config=config,
            brain=brain,
            voice_provider=EchoVoiceProvider(),
            memory_store=store,
            audit_log=audit,
        )
    )

    try:
        created = client.post(
            "/api/memories",
            json={"content": "Use dark theme", "category": "preference"},
        )
        assert created.status_code == 200
        mem_id = created.json()["memory"]["id"]

        listed = client.get("/api/memories")
        assert any(item["id"] == mem_id for item in listed.json()["memories"])

        updated = client.patch(
            f"/api/memories/{mem_id}",
            json={"content": "Use holographic dark theme"},
        )
        assert updated.status_code == 200
        assert "holographic" in updated.json()["memory"]["content"]

        exported = client.get("/api/memories/export")
        assert exported.status_code == 200
        assert len(exported.json()["memories"]) == 1

        deleted = client.delete(f"/api/memories/{mem_id}")
        assert deleted.status_code == 200
        assert client.delete(f"/api/memories/{mem_id}").status_code == 404
    finally:
        store.close()
        audit.close()
