from __future__ import annotations

import logging
from dataclasses import dataclass, field

from TranscriptAgent.agents.retriever import RetrievalResult
from TranscriptAgent.llm.client import get_client, parse_json_response

logger = logging.getLogger(__name__)

SYSTEM = """You are a meeting intelligence assistant. You answer questions based strictly on provided meeting transcript excerpts.

Rules:
- Answer in clear, complete, well-organized sentences
- Synthesize across multiple sources if available — do not just repeat raw text
- Only use information from the provided excerpts — never invent or infer beyond what is stated
- If the excerpts do not contain enough information to answer fully, say so clearly

Return ONLY a JSON object with:
- "answer": your full synthesized answer as a string
- "sources": array of objects, each with: segment_id, project, meeting_title, topic, excerpt (1 sentence from the source)"""


@dataclass
class SynthesisResult:
    answer: str
    sources: list[dict]
    confidence: dict
    rounds_used: int = 1


class Synthesizer:

    def synthesize(
        self,
        question: str,
        retrieval: RetrievalResult,
        history: list[dict],
        max_rounds: int | None = None,
    ) -> SynthesisResult:
        from TranscriptAgent.config import load_settings
        settings = load_settings()
        if max_rounds is None:
            max_rounds = settings.max_retrieval_rounds

        confidence = self._compute_confidence(retrieval, max_rounds=max_rounds)

        if not retrieval.segments:
            return SynthesisResult(
                answer="I searched your meetings but could not find relevant content for this question. Try ingesting more transcripts or broadening your scope.",
                sources=[],
                confidence=confidence,
                rounds_used=retrieval.rounds_used,
            )

        context = self._format_context(retrieval.segments)
        history_text = self._format_history(history)

        user = f"""Question: {question}

{history_text}
Meeting excerpts:
{context}

Answer the question based on the excerpts above."""

        try:
            client = get_client()
            raw = client.complete(
                model=settings.model_chat,
                system=SYSTEM,
                user=user,
                max_tokens=4096,
            )
            data = parse_json_response(raw)
            return SynthesisResult(
                answer=data.get("answer", ""),
                sources=data.get("sources", []),
                confidence=confidence,
                rounds_used=retrieval.rounds_used,
            )
        except Exception as exc:
            logger.warning("Synthesis LLM call failed (%s), returning raw excerpts.", exc)
            fallback_answer = "\n\n".join(
                f"**{s['topic']}** ({s['meeting_title']}):\n{s['full_text'][:400]}"
                for s in retrieval.segments[:5]
            )
            return SynthesisResult(
                answer=fallback_answer or "Could not generate a synthesized answer.",
                sources=[
                    {"segment_id": s["segment_id"], "project": s["project"],
                     "meeting_title": s["meeting_title"], "topic": s["topic"],
                     "excerpt": s["full_text"][:120]}
                    for s in retrieval.segments[:5]
                ],
                confidence=confidence,
                rounds_used=retrieval.rounds_used,
            )

    def _compute_confidence(
        self,
        retrieval: RetrievalResult,
        max_rounds: int = 3,
    ) -> dict:
        n = len(retrieval.segments)

        if n == 0:
            return {
                "level": "not_found",
                "explanation": "No relevant content found after exhausting all search rounds.",
            }

        rounds_used = retrieval.rounds_used
        exhausted_rounds = rounds_used >= max_rounds

        if n >= 3 and not exhausted_rounds:
            level = "high"
            explanation = f"Found {n} relevant segments across your meetings."
        elif n >= 2 or (n >= 1 and not exhausted_rounds):
            level = "moderate"
            explanation = f"Found {n} relevant segment(s). There may be additional context in meetings not yet ingested."
        else:
            level = "low"
            explanation = f"Only partial matches found after {rounds_used} search round(s). Answer may be incomplete."

        return {"level": level, "explanation": explanation}

    def _format_context(self, segments: list[dict]) -> str:
        parts = []
        for s in segments[:8]:
            text = s['full_text'][:1500]  # cap per-segment to keep total context manageable
            parts.append(
                f"[{s['project']} | {s['meeting_title']} | {s['meeting_date']} | {s['topic']}]\n{text}"
            )
        return "\n\n---\n\n".join(parts)

    def _format_history(self, history: list[dict]) -> str:
        if not history:
            return ""
        recent = history[-6:]
        lines = ["Recent conversation context:"]
        for turn in recent:
            lines.append(f"{turn['role'].upper()}: {turn['content'][:300]}")
        return "\n".join(lines) + "\n\n"
