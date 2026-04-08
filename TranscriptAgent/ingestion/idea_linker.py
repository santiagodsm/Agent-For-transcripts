from __future__ import annotations

from collections.abc import Iterable

from TranscriptAgent.schemas import Idea


def link_ideas_temporally(existing: Iterable[Idea], new_ideas: list[Idea]) -> list[Idea]:
    existing_by_topic = {}
    for item in existing:
        existing_by_topic.setdefault(item.topic, []).append(item)

    for idea in new_ideas:
        candidates = existing_by_topic.get(idea.topic, [])
        if not candidates:
            continue
        latest = sorted(candidates, key=lambda x: x.meeting_date)[-1]
        if idea.meeting_date >= latest.meeting_date and idea.statement != latest.statement:
            idea.supersedes = latest.idea_id
            if idea.stance == "proposed":
                idea.stance = "revised"
    return new_ideas
