from __future__ import annotations

from datetime import date

from TranscriptAgent.schemas import Idea


def compute_temporal_weight(item: Idea, today: date, mention_count: int = 1, half_life_days: int = 30) -> float:
    days_old = max((today - item.meeting_date).days, 0)
    recency_weight = 0.5 ** (days_old / max(half_life_days, 1))

    if item.supersedes:
        supersession_weight = 1.5
    elif item.stance == "abandoned":
        supersession_weight = 0.1
    else:
        supersession_weight = 1.0

    confirmation_weight = 1.3 if item.stance == "confirmed" else 1.0
    frequency_weight = min(1.0 + (mention_count * 0.1), 2.0)
    return recency_weight * supersession_weight * confirmation_weight * frequency_weight
