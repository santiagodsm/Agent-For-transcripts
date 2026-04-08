from __future__ import annotations

import json
import shutil
from pathlib import Path


def persist_processed_artifacts(
    source_file: Path,
    project: str,
    meeting_title: str,
    meeting_date: str,
    segments_payload: list[dict],
    ideas_payload: list[dict],
    processed_root: Path,
) -> Path:
    dest = processed_root / project / "meetings" / f"{meeting_date}_{meeting_title}"
    dest.mkdir(parents=True, exist_ok=True)

    shutil.copy2(source_file, dest / f"raw{source_file.suffix.lower()}")
    (dest / "segments.json").write_text(json.dumps(segments_payload, indent=2), encoding="utf-8")
    (dest / "ideas.json").write_text(json.dumps(ideas_payload, indent=2), encoding="utf-8")
    return dest
