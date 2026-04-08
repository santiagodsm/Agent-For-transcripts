from __future__ import annotations


def build_structured_content(research_result: dict, tone: str = "executive") -> dict:
    sections = []
    for seg in research_result.get("segments", [])[:8]:
        sections.append(
            {
                "heading": seg["topic"],
                "key_point": seg["summary"],
                "bullets": [x.strip() for x in seg["full_text"].split(".")[:3] if x.strip()],
                "citation": f"[Meeting: {seg['meeting_title']} | Topic: {seg['topic']}]",
            }
        )

    return {
        "title": f"{research_result.get('project') or 'Cross-Project'} Readout",
        "tone": tone,
        "sections": sections,
    }
