from __future__ import annotations

from TranscriptAgent.schemas import RawTranscript, TopicSegment


def build_segmentation_prompt(transcript: RawTranscript) -> tuple[str, str]:
    """Returns (system, user) prompt for transcript segmentation."""
    system = """You are an expert meeting analyst. Your job is to segment meeting transcripts into coherent topic sections.

Analyze the transcript and identify distinct topic segments — natural groupings of conversation around a single theme or agenda item.

Return ONLY a JSON array with no extra text. Each element must have:
- "title": short, descriptive topic title (3-8 words)
- "summary": 1-2 sentence summary of what was discussed
- "start_turn": index of the first turn in this segment (0-based)
- "end_turn": index of the last turn in this segment (0-based)

Rules:
- Every turn must belong to exactly one segment
- Segments must be contiguous and cover all turns
- Aim for 3-8 segments depending on meeting length
- Titles should be specific and meaningful, not generic (e.g. "API Rate Limiting Decision" not "Technical Discussion")"""

    turns_text = "\n".join(
        f"[{i}] {turn.speaker or 'Unknown'}: {turn.text}"
        for i, turn in enumerate(transcript.turns)
    )

    user = f"""Segment this meeting transcript into topic sections.

Meeting: {transcript.meeting_title}
Date: {transcript.meeting_date}
Project: {transcript.project}

Transcript ({len(transcript.turns)} turns):
{turns_text}

Return a JSON array of segments."""

    return system, user


def build_extraction_prompt(segment: TopicSegment) -> tuple[str, str]:
    """Returns (system, user) prompt for idea/entity/decision extraction from a segment."""
    system = """You are an expert meeting analyst. Extract structured knowledge from a meeting transcript segment.

Return ONLY a JSON object with no extra text, with these keys:

- "ideas": array of objects with:
  - "statement": the core idea or position (1-2 sentences, clear and self-contained)
  - "speaker": speaker name or null
  - "stance": one of "proposed", "confirmed", "revised", "abandoned"
  - "reasoning": brief explanation of why this is notable

- "decisions": array of strings — concrete decisions that were made

- "actions": array of objects with:
  - "description": what needs to be done
  - "owner": person responsible or null
  - "due": due date or timeframe mentioned, or null

- "questions": array of strings — open questions raised but not resolved

- "entities": array of strings — important named things: systems, tools, teams, concepts, people (proper nouns only)

Rules:
- Only extract what is explicitly stated, do not infer
- Ideas should be meaningful positions or recommendations, not casual remarks
- Decisions must be clearly agreed upon, not just suggested
- Keep statements concise and self-contained"""

    user = f"""Extract structured knowledge from this meeting segment.

Topic: {segment.title}
Summary: {segment.summary}
Date: {segment.meeting_date}

Transcript:
{segment.full_text}

Return a JSON object with ideas, decisions, actions, questions, and entities."""

    return system, user
