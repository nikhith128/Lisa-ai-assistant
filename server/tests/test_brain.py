from fastapi.testclient import TestClient

from lisa.api.app import create_app
from lisa.brain import BrainService
from lisa.brain.persona import Persona
from lisa.brain.sessions import SessionStore
from lisa.providers.echo import EchoTextProvider
from lisa.settings import settings
from lisa.voice.echo import EchoVoiceProvider


def make_client() -> TestClient:
    brain = BrainService(
        provider=EchoTextProvider(),
        system_prompt=Persona().system_prompt,
        sessions=SessionStore(),
    )
    return TestClient(
        create_app(
            config=settings,
            brain=brain,
            voice_provider=EchoVoiceProvider(),
        )
    )


def test_chat_endpoint_and_transcript() -> None:
    client = make_client()

    response = client.post("/api/chat", json={"text": "hello"})
    assert response.status_code == 200
    data = response.json()
    assert data["reply"] == "Echo: hello"
    assert data["provider"] == "echo"

    session_id = data["session_id"]
    transcript = client.get(f"/api/sessions/{session_id}/transcript")
    assert transcript.status_code == 200
    assert [turn["role"] for turn in transcript.json()["messages"]] == [
        "user",
        "assistant",
    ]


def test_websocket_chat_stream() -> None:
    client = make_client()

    with client.websocket_connect(
        f"/ws/session?token={settings.session_token}"
    ) as socket:
        assert socket.receive_json()["type"] == "ready"
        socket.send_json({"type": "chat", "text": "hi"})

        events = []
        while True:
            event = socket.receive_json()
            events.append(event)
            if event["type"] in {"assistant_done", "error"}:
                break

        types = [event["type"] for event in events]
        assert types[0] == "assistant_start"
        assert "assistant_delta" in types
        assert types[-1] == "assistant_done"
        assert "".join(
            event["text"] for event in events if event["type"] == "assistant_delta"
        ).strip() == "Echo: hi"
