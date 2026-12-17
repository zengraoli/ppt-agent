import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def now() -> datetime:
    return datetime.now(timezone.utc)


class JsonMixin:
    @staticmethod
    def dumps(v) -> str | None:
        return None if v is None else json.dumps(v, ensure_ascii=False)

    @staticmethod
    def loads(v):
        return None if v is None else json.loads(v)


class Conversation(Base, JsonMixin):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String, default="新对话")
    stage: Mapped[str] = mapped_column(String, default="intake")  # intake|clarify|outline|generating|ready
    summary: Mapped[str | None] = mapped_column(Text)
    requirements_json: Mapped[str | None] = mapped_column(Text)
    outline_json: Mapped[str | None] = mapped_column(Text)
    image_mode: Mapped[str | None] = mapped_column(String)  # ai|news|none|user
    template_id: Mapped[str | None] = mapped_column(String)
    gen_mode: Mapped[str | None] = mapped_column(String)  # template|html (v0.3.1); empty = template
    deck_id: Mapped[str | None] = mapped_column(String)
    skill_json: Mapped[str | None] = mapped_column(Text)  # frozen skill snapshot (v0.3.2), None = no skill
    asked: Mapped[int] = mapped_column(Integer, default=0)  # ask_user already used before outline approval
    last_input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Message(Base, JsonMixin):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String)  # user|assistant|tool
    kind: Mapped[str] = mapped_column(String)
    content_json: Mapped[str] = mapped_column(Text)
    compacted: Mapped[int] = mapped_column(Integer, default=0)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    @property
    def content(self):
        return json.loads(self.content_json)


class File(Base, JsonMixin):
    __tablename__ = "files"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String)
    mime: Mapped[str] = mapped_column(String, default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    path: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)  # document|image
    role: Mapped[str] = mapped_column(String, default="unknown")  # content|illustration|template_ref|unknown
    text_path: Mapped[str | None] = mapped_column(String)
    summary: Mapped[str | None] = mapped_column(Text)
    meta_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, default="parsing")  # parsing|ready|failed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Deck(Base):
    __tablename__ = "decks"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String, default="")
    template_id: Mapped[str | None] = mapped_column(String)
    current_version_id: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class DeckVersion(Base):
    __tablename__ = "deck_versions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    deck_id: Mapped[str] = mapped_column(ForeignKey("decks.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    author: Mapped[str] = mapped_column(String)  # agent|user
    label: Mapped[str] = mapped_column(String, default="")
    deck_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Template(Base):
    __tablename__ = "templates"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String)  # builtin|generated|from_image
    style_brief: Mapped[str] = mapped_column(Text, default="")
    dir_path: Mapped[str | None] = mapped_column(String)
    origin_conversation_id: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Skill(Base, JsonMixin):
    """A way of making a deck (v0.3.2): rule text plus a few settings. Built-in rows mirror assets/skills/*.md."""
    __tablename__ = "skills"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String, default="")
    scenarios: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String)  # builtin|custom
    version: Mapped[int] = mapped_column(Integer, default=1)
    markdown: Mapped[str] = mapped_column(Text, default="")
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String)  # upload|generated_image|news_image|template_bg|snapshot
    path: Mapped[str] = mapped_column(String)
    mime: Mapped[str] = mapped_column(String, default="image/png")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    source_json: Mapped[str | None] = mapped_column(Text)
    prompt: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Font(Base):
    __tablename__ = "fonts"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    family: Mapped[str] = mapped_column(String)
    display_name: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)  # sans|serif|kai|display|brush
    weight: Mapped[int] = mapped_column(Integer, default=400)
    ttf_path: Mapped[str] = mapped_column(String)
    woff2_path: Mapped[str] = mapped_column(String)
    license: Mapped[str] = mapped_column(String, default="OFL-1.1")
    source_url: Mapped[str] = mapped_column(String, default="")
