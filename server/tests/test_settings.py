from pathlib import Path

from lisa.brain.persona import Persona, load_persona
from lisa.providers.echo import EchoTextProvider
from lisa.settings import Settings


def test_lisa_env_aliases(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LISA_PROVIDER", "echo")
    monkeypatch.setenv("LISA_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("LISA_GEMINI_TEXT_MODEL", "custom-text-model")
    monkeypatch.setenv("LISA_VOICE_PROVIDER", "echo")
    monkeypatch.setenv("LISA_VOICE_NAME", "Aoede")

    config = Settings(_env_file=None)

    assert config.provider == "echo"
    assert config.workspace_root == str(tmp_path)
    assert config.gemini_text_model == "custom-text-model"
    assert config.voice_provider == "echo"
    assert config.voice_name == "Aoede"
    assert config.persona_path == tmp_path / "config" / "persona.md"


def test_persona_prompt_includes_rules() -> None:
    persona = Persona(name="Lisa", tone="warm", style=["Be concise."])
    prompt = persona.system_prompt
    assert "You are Lisa" in prompt
    assert "Tone: warm" in prompt
    assert "- Be concise." in prompt


def test_missing_persona_file_uses_default(tmp_path: Path) -> None:
    persona = load_persona(tmp_path / "persona.md")
    assert persona.name == "Lisa"


def test_echo_provider() -> None:
    provider = EchoTextProvider()
    assert provider.configured is True
    assert provider.name == "echo"
