from __future__ import annotations

from pathlib import Path

from TranscriptAgent.process import ingest_file


SUPPORTED = {".txt", ".vtt", ".srt", ".docx"}


def process_inbox(inbox_root: Path) -> list[str]:
    processed: list[str] = []
    for file in inbox_root.rglob("*"):
        if not file.is_file() or file.suffix.lower() not in SUPPORTED:
            continue
        project = file.parent.name
        ingest_file(file, project)
        processed.append(str(file))
    return processed
