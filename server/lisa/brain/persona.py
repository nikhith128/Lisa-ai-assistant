from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class Persona(BaseModel):
    name: str = "Lisa"
    tone: str = "calm, gentle, intelligent, warm"
    style: list[str] = Field(default_factory=list)

    @property
    def system_prompt(self) -> str:
        lines = [
            f"You are {self.name}, a Windows desktop AI companion.",
            f"Tone: {self.tone}.",
            "Speak like a present, attentive assistant rather than a generic chatbot.",
        ]
        if self.style:
            lines.append("Style rules:")
            lines.extend(f"- {rule}" for rule in self.style)
        lines.append("Keep replies concise unless the user asks for detail.")
        return "\n".join(lines)


def load_persona(path: Path) -> Persona:
    if not path.exists():
        return Persona()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return Persona()
    return Persona.model_validate(data)
