from __future__ import annotations


def classify_intent(text: str) -> str:
    l = text.lower()
    if any(k in l for k in ["powerpoint", "presentation", "slides"]):
        return "presentation"
    if any(k in l for k in ["compare", "trend", "analysis"]):
        return "analysis"
    if any(k in l for k in ["create", "summary", "readout", "write"]):
        return "content_generation"
    return "question"
