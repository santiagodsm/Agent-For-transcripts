from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from TranscriptAgent.config import load_settings
from TranscriptAgent.ingestion.extractor import extract_from_segment
from TranscriptAgent.ingestion.file_organizer import persist_processed_artifacts
from TranscriptAgent.ingestion.graph_writer import write_segment
from TranscriptAgent.ingestion.idea_linker import link_ideas_temporally
from TranscriptAgent.ingestion.loader import load_transcript
from TranscriptAgent.ingestion.segmenter import segment_transcript
from TranscriptAgent.knowledge.document_store import DocumentStore
from TranscriptAgent.knowledge.graph import KnowledgeGraph
from TranscriptAgent.knowledge.vector_store import VectorStore
from TranscriptAgent.schemas import Idea


def ingest_file(path: str | Path, project: str) -> dict:
    settings = load_settings()
    doc_store = DocumentStore(settings.db_path)
    graph = KnowledgeGraph(db_path=settings.graph_db_path, graph_path=settings.graph_path)
    vectors = VectorStore(settings.vector_db_path)

    transcript = load_transcript(path, project)
    segments = segment_transcript(transcript)

    existing_ideas = []
    for row in doc_store.get_ideas(project=project):
        existing_ideas.append(
            Idea(
                idea_id=row["idea_id"].split(":")[-1],
                statement=row["statement"],
                speaker=row["speaker"],
                stance=row["stance"],
                supersedes=row["supersedes"],
                reasoning="from store",
                topic=row["topic"],
                meeting_date=datetime.strptime(row["meeting_date"], "%Y-%m-%d").date(),
            )
        )

    seg_payload, idea_payload = [], []
    for segment in segments:
        extracted = extract_from_segment(segment)
        extracted.ideas = link_ideas_temporally(existing_ideas, extracted.ideas)
        write_segment(transcript, segment, extracted, doc_store, graph, vectors)
        sp = asdict(segment)
        sp["meeting_date"] = sp["meeting_date"].isoformat() if hasattr(sp["meeting_date"], "isoformat") else sp["meeting_date"]
        seg_payload.append(sp)
        for i in extracted.ideas:
            ip = asdict(i)
            ip["meeting_date"] = ip["meeting_date"].isoformat() if hasattr(ip["meeting_date"], "isoformat") else ip["meeting_date"]
            idea_payload.append(ip)

    graph.save()

    out_dir = persist_processed_artifacts(
        source_file=Path(path),
        project=project,
        meeting_title=transcript.meeting_title,
        meeting_date=transcript.meeting_date.isoformat(),
        segments_payload=seg_payload,
        ideas_payload=idea_payload,
        processed_root=settings.data_dir / "processed",
    )

    return {"status": "ok", "segments": len(seg_payload), "ideas": len(idea_payload), "artifact_dir": str(out_dir)}
