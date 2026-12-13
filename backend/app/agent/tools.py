"""Function-tool registry. Each tool: JSON schema, a user-facing Chinese label, an implementation and availability."""
import json
from dataclasses import dataclass, field
from typing import Any, Callable

from sqlalchemy.orm import Session

from ..models import Conversation


@dataclass
class ToolContext:
    db: Session
    conv: Conversation
    emit: Callable[[str, dict], None]
    cancelled: Callable[[], bool]
    current_images: list[dict] = field(default_factory=list)
    turn_version: str | None = None


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    fn: Callable[[ToolContext, dict], Any]
    label: Callable[[dict, ToolContext], str]
    terminal: bool = False  # ends the turn (waits for the user)
    available: Callable[[ToolContext], bool] = lambda ctx: True

    def spec(self) -> dict:
        return {"type": "function", "name": self.name, "description": self.description,
                "parameters": self.parameters, "strict": False}


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, parameters: dict, label, terminal: bool = False, available=None):
    def deco(fn):
        REGISTRY[name] = Tool(name, description, parameters, fn, label if callable(label) else (lambda a, c, s=label: s),
                              terminal, available or (lambda ctx: True))
        return fn
    return deco


def obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


def specs(ctx: ToolContext) -> list[dict]:
    return [t.spec() for t in REGISTRY.values() if t.available(ctx)]


def to_output(result: Any) -> str:
    return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


# Importing the modules registers their tools.
from . import tools_deck, tools_flow, tools_images, tools_search, tools_template  # noqa: E402,F401
