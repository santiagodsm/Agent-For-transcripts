from __future__ import annotations

from TranscriptAgent.knowledge.document_store import DocumentStore
from TranscriptAgent.knowledge.graph import KnowledgeGraph
from TranscriptAgent.knowledge.vector_store import VectorStore
from TranscriptAgent.schemas import ExtractionResult, RawTranscript, TopicSegment


def write_segment(
    transcript: RawTranscript,
    segment: TopicSegment,
    extracted: ExtractionResult,
    doc_store: DocumentStore,
    graph: KnowledgeGraph,
    vectors: VectorStore,
) -> None:
    seg_id = f"{transcript.project}:{transcript.meeting_title}:{segment.segment_id}"

    doc_store.upsert_segment(
        {
            "segment_id": seg_id,
            "project": transcript.project,
            "meeting_title": transcript.meeting_title,
            "meeting_date": transcript.meeting_date.isoformat(),
            "topic": segment.title,
            "summary": segment.summary,
            "full_text": segment.full_text,
            "speakers": ", ".join(segment.speakers),
        }
    )

    graph.add_node(transcript.project, "Project", name=transcript.project, project=transcript.project)
    meet_id = f"meeting:{transcript.project}:{transcript.meeting_title}"
    graph.add_node(meet_id, "Meeting", title=transcript.meeting_title, date=transcript.meeting_date.isoformat(), project=transcript.project)
    graph.add_edge(meet_id, transcript.project, "belongs_to")

    graph.add_node(seg_id, "TopicSegment", title=segment.title, summary=segment.summary, project=transcript.project)
    graph.add_edge(meet_id, seg_id, "has_topic")

    for entity in extracted.entities:
        entity_id = f"entity:{entity.lower()}"
        graph.add_node(entity_id, "Entity", name=entity)
        graph.add_edge(seg_id, entity_id, "mentions")

    for idea in extracted.ideas:
        idea_id = f"idea:{transcript.project}:{idea.idea_id}"
        graph.add_node(idea_id, "Idea", statement=idea.statement, stance=idea.stance, project=transcript.project, topic=idea.topic, date=idea.meeting_date.isoformat())
        graph.add_edge(seg_id, idea_id, "expresses", stance=idea.stance)
        if idea.supersedes:
            prev = f"idea:{transcript.project}:{idea.supersedes}"
            graph.add_edge(idea_id, prev, "supersedes")

        doc_store.upsert_idea(
            {
                "idea_id": idea_id,
                "segment_id": seg_id,
                "topic": idea.topic,
                "statement": idea.statement,
                "speaker": idea.speaker,
                "stance": idea.stance,
                "supersedes": f"idea:{transcript.project}:{idea.supersedes}" if idea.supersedes else None,
                "meeting_date": idea.meeting_date.isoformat(),
            }
        )

    vectors.upsert(seg_id, f"{segment.title}\n{segment.summary}\n{segment.full_text}", transcript.project)
