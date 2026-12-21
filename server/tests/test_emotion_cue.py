from collections.abc import AsyncIterator, Sequence

from lisa.brain import BrainService
from lisa.brain.service import VisualCue
from lisa.brain.sessions import SessionStore
from lisa.providers.base import ChatMessage, TextProvider


class RecordingProvider(TextProvider):
    name = "recording"

    def __init__(self) -> None:
        self.last_prompt = ""

    async def generate(self, messages: Sequence[ChatMessage], system_prompt: str) -> str:
        del messages
        self.last_prompt = system_prompt
        return "Okay!"

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        system_prompt: str,
    ) -> AsyncIterator[str]:
        yield await self.generate(messages, system_prompt)


def test_visual_cue_caps_confidence_and_asks_gently() -> None:
    cue = VisualCue(label="active movement", confidence=0.99)
    note = cue.to_prompt_note()
    assert note is not None
    assert "0.65" in note
    assert "ask gently" in note.lower()
    assert VisualCue(label="low conf", confidence=0.1).to_prompt_note() is None


async def test_brain_injects_visual_cue_note() -> None:
    provider = RecordingProvider()
    sessions = SessionStore()
    brain = BrainService(provider=provider, system_prompt="Base prompt.", sessions=sessions)
    session = await sessions.get_or_create()

    await brain.respond(
        session,
        "Hey Lisa",
        visual_cue=VisualCue(label="quiet and still", confidence=0.9),
    )
    assert "quiet and still" in provider.last_prompt
    assert "0.65" in provider.last_prompt
    assert "Never assert the user's emotion as fact" in provider.last_prompt
