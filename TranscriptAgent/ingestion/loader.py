from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from TranscriptAgent.schemas import RawTranscript, TranscriptTurn


TS_LINE = re.compile(r"^(?P<ts>\d{1,2}:\d{2}:\d{2})\s*(?P<speaker>[^:]+)?:?\s*(?P<text>.*)$")


def _infer_date_from_filename(path: Path) -> date:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", path.name)
    if m:
        return datetime.strptime(m.group(1), "%Y-%m-%d").date()
    return date.today()


def _parse_lines(lines: list[str]) -> list[TranscriptTurn]:
    turns: list[TranscriptTurn] = []
    for idx, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        match = TS_LINE.match(line)
        if match:
            speaker = match.group("speaker")
            text = match.group("text")
            turns.append(TranscriptTurn(match.group("ts"), speaker.strip() if speaker else None, text.strip()))
        else:
            turns.append(TranscriptTurn(f"00:00:{idx:02d}", None, line))
    return turns


def load_transcript(path: str | Path, project: str) -> RawTranscript:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in {".txt", ".vtt", ".srt"}:
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    elif suffix == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise RuntimeError("python-docx is required to read .docx files") from exc
        doc = Document(str(p))
        lines = [par.text for par in doc.paragraphs if par.text.strip()]
    else:
        raise ValueError(f"Unsupported transcript format: {suffix}")

    turns = _parse_lines(lines)
    return RawTranscript(
        source_file=str(p),
        project=project,
        meeting_title=p.stem,
        meeting_date=_infer_date_from_filename(p),
        turns=turns,
    )
