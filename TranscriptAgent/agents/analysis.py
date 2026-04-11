from __future__ import annotations

from collections import Counter


def compare_projects(research_results: dict[str, dict]) -> dict:
    comparison = {}
    for project, res in research_results.items():
        topics = [s["topic"] for s in res.get("segments", [])]
        comparison[project] = {
            "topic_count": len(topics),
            "top_topics": Counter(topics).most_common(5),
        }
    return comparison
