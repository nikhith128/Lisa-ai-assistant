import json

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


def receive_event(socket) -> dict:
    while True:
        message = socket.receive()
        if message.get("bytes") is None:
            return json.loads(message["text"])


def test_voice_audio_transcript_and_controls() -> None:
    client = make_client()

    with client.websocket_connect(
        f"/ws/session?token={settings.session_token}"
    ) as socket:
        ready = socket.receive_json()
        assert ready["voice_provider"] == "echo"

        socket.send_json({"type": "session.start"})
        assert receive_event(socket)["type"] == "session.started"

        socket.send_bytes(b"\x00\x10" * 1600)
        audio = None
        transcripts = []
        for _ in range(4):
            message = socket.receive()
            if message.get("bytes") is not None:
                audio = message["bytes"]
                continue
            event = json.loads(message["text"])
            if event["type"] == "transcript":
                transcripts.append(event)
                if event["source"] == "model":
                    break

        assert audio
        assert len(audio) > 1000
        assert [event["source"] for event in transcripts] == ["user", "model"]

        socket.send_json({"type": "mic.state", "muted": True})
        while True:
            event = receive_event(socket)
            if event["type"] == "mic.state":
                assert event["muted"] is True
                break

        socket.send_json({"type": "interruption"})
        while True:
            event = receive_event(socket)
            if event["type"] == "interrupted":
                break


def test_health_reports_voice_provider() -> None:
    client = make_client()
    data = client.get("/health").json()
    assert data["voice_provider"] == "echo"
    assert data["voice_configured"] is True


def test_voice_send_audio_error_surfaces_to_client() -> None:
    from lisa.voice.base import VoiceConnection, VoiceProvider

    class FailingVoiceConnection(VoiceConnection):
        async def send_audio(self, pcm: bytes) -> None:
            del pcm
            raise RuntimeError("upstream voice socket closed")

        async def set_muted(self, muted: bool) -> None:
            del muted

        async def interrupt(self) -> None:
            return None

        async def events(self):
            if False:
                yield None

        async def close(self) -> None:
            return None

    class FailingVoiceProvider(VoiceProvider):
        name = "failing"

        async def open(self, system_prompt: str) -> VoiceConnection:
            del system_prompt
            return FailingVoiceConnection()

    brain = BrainService(
        provider=EchoTextProvider(),
        system_prompt=Persona().system_prompt,
        sessions=SessionStore(),
    )
    client = TestClient(
        create_app(
            config=settings,
            brain=brain,
            voice_provider=FailingVoiceProvider(),
        )
    )

    with client.websocket_connect(
        f"/ws/session?token={settings.session_token}"
    ) as socket:
        assert socket.receive_json()["type"] == "ready"
        socket.send_json({"type": "session.start"})
        assert receive_event(socket)["type"] == "session.started"
        socket.send_bytes(b"\x00\x10" * 1600)
        error_event = receive_event(socket)
        assert error_event["type"] == "error"
        assert "upstream voice socket closed" in error_event["error"]
