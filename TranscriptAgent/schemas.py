from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(slots=True)
class TranscriptTurn:
    timestamp: str
    speaker: str | None
    text: str


@dataclass(slots=True)
class RawTranscript:
    source_file: str
    project: str
    meeting_title: str
    meeting_date: date
    turns: list[TranscriptTurn]


@dataclass(slots=True)
class TopicSegment:
    segment_id: str
    title: str
    summary: str
    start_turn: int
    end_turn: int
    speakers: list[str]
    full_text: str
    meeting_date: date


@dataclass(slots=True)
class Idea:
    idea_id: str
    statement: str
    speaker: str | None
    stance: str
    supersedes: str | None
    reasoning: str
    topic: str
    meeting_date: date


@dataclass(slots=True)
class ExtractionResult:
    entities: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    ideas: list[Idea] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    relationships: list[tuple[str, str, str]] = field(default_factory=list)
