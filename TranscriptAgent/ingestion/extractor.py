from __future__ import annotations

import re

from TranscriptAgent.schemas import ExtractionResult, Idea, TopicSegment


ENTITY_PATTERN = re.compile(r"\b([A-Z][A-Za-z0-9_-]{2,})\b")


def extract_from_segment(segment: TopicSegment) -> ExtractionResult:
    lines = [l.strip() for l in segment.full_text.splitlines() if l.strip()]
    result = ExtractionResult()
    ideas: list[Idea] = []

    for idx, line in enumerate(lines):
        low = line.lower()
        result.entities.extend([e for e in ENTITY_PATTERN.findall(line) if e.lower() not in {"the", "and"}])

        if "?" in line:
            result.questions.append(line)
        if any(k in low for k in ["action", "owner", "due", "next step"]):
            result.actions.append(line)
        if any(k in low for k in ["decide", "decision", "agreed", "confirmed"]):
            result.decisions.append(line)

        if any(k in low for k in ["should", "need", "must", "recommend", "approach", "position"]):
            stance = "confirmed" if "confirm" in low else "proposed"
            if any(k in low for k in ["revised", "changed", "updated", "instead"]):
                stance = "revised"
            ideas.append(
                Idea(
                    idea_id=f"{segment.segment_id}-idea-{idx}",
                    statement=line,
                    speaker=segment.speakers[0] if segment.speakers else None,
                    stance=stance,
                    supersedes=None,
                    reasoning="Heuristic extraction from meeting statement",
                    topic=segment.title,
                    meeting_date=segment.meeting_date,
                )
            )

    result.entities = sorted(set(result.entities))
    result.ideas = ideas
    return result
