from __future__ import annotations

import httpx
import chainlit as cl

from TranscriptAgent.config import load_settings
from TranscriptAgent.ui.data_layer import SQLiteDataLayer

API_BASE = "http://localhost:8000"
SUPPORTED_EXTENSIONS = {".txt", ".vtt", ".srt", ".docx"}

CONFIDENCE_EMOJI = {
    "high": "🟢",
    "moderate": "🟡",
    "low": "🔴",
    "not_found": "⬛",
}


# ── Data layer (chat history persistence) ─────────────────────────────────────

@cl.data_layer
def get_data_layer() -> SQLiteDataLayer:
    settings = load_settings()
    db_path = settings.data_dir / "chat_history.db"
    return SQLiteDataLayer(db_path=db_path)


# ── Scope helpers ─────────────────────────────────────────────────────────────

def get_active_scope() -> dict:
    try:
        resp = httpx.get(f"{API_BASE}/scope", timeout=3)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return {"projects": [], "subfolders": []}


def scope_key(scope: dict) -> str:
    from TranscriptAgent.agents.memory import ConversationMemory
    return ConversationMemory.scope_key(scope["projects"], scope["subfolders"])


def scope_label(scope: dict) -> str:
    parts = scope["projects"] + scope["subfolders"]
    return ", ".join(parts) if parts else "none"


# ── Session start ─────────────────────────────────────────────────────────────

@cl.on_chat_start
async def on_start():
    cl.user_session.set("last_scope_key", "")
    await cl.Message(
        content=(
            "**MeetingMind** is ready.\n\n"
            "Select a project in the file panel, then ask me anything about your meetings.\n"
            "I can also chat — just say hello."
        )
    ).send()


# ── Message handler ───────────────────────────────────────────────────────────

@cl.on_message
async def on_message(message: cl.Message):
    # Handle file uploads dropped into chat
    if message.elements:
        await _handle_uploads(message.elements)
        return

    question = message.content.strip()
    if not question:
        return

    scope = get_active_scope()
    current_key = scope_key(scope)
    last_key = cl.user_session.get("last_scope_key", "")

    # Detect scope change mid-conversation
    if last_key and current_key != last_key:
        label = scope_label(scope)
        await cl.Message(
            content=f"**Scope changed** → now searching: **{label}**"
        ).send()
    cl.user_session.set("last_scope_key", current_key)

    # Load conversation memory for this scope
    from TranscriptAgent.agents.memory import ConversationMemory
    settings = load_settings()
    memory = ConversationMemory(max_turns=settings.memory_max_turns)
    history = memory.get_history(current_key)

    # ── Step 1: Classify intent ───────────────────────────────────────────────
    from TranscriptAgent.agents.intent import classify_intent

    async with cl.Step(name="Classifying intent", type="tool") as step:
        intent_result = classify_intent(question, history=history)
        step.output = f"**{intent_result.intent}** — {intent_result.reason}"

    # ── Conversational ────────────────────────────────────────────────────────
    if intent_result.intent == "conversational":
        from TranscriptAgent.llm.client import get_client
        client = get_client()
        system = (
            "You are MeetingMind, a helpful meeting intelligence assistant. "
            "When not answering questions about meetings, be friendly and conversational."
        )
        history_text = "\n".join(
            f"{t['role'].upper()}: {t['content']}" for t in history[-6:]
        )
        user = f"{history_text}\nUSER: {question}" if history_text else question
        response = client.complete(model=settings.model_chat, system=system, user=user)
        memory.add_turn(current_key, role="user", content=question)
        memory.add_turn(current_key, role="assistant", content=response)
        await cl.Message(content=response).send()
        return

    # ── Check scope is set ────────────────────────────────────────────────────
    if not scope["projects"] and not scope["subfolders"]:
        await cl.Message(
            content="No project is active. Select one in the file panel on the right first."
        ).send()
        return

    # ── Investigative / Correction ────────────────────────────────────────────
    correction_hint = intent_result.hint if intent_result.intent == "correction" else None

    from TranscriptAgent.agents.retriever import MultiRoundRetriever, RetrievalResult
    from TranscriptAgent.agents.synthesizer import Synthesizer
    from TranscriptAgent.knowledge.document_store import DocumentStore
    from TranscriptAgent.knowledge.graph import KnowledgeGraph
    from TranscriptAgent.knowledge.vector_store import VectorStore

    doc_store = DocumentStore(settings.db_path)
    graph = KnowledgeGraph(db_path=settings.graph_db_path, graph_path=settings.graph_path)
    vectors = VectorStore(settings.vector_db_path)

    # ── Step 2: Retrieve ──────────────────────────────────────────────────────
    all_segments: list[dict] = []
    rounds_used = 0
    exhausted = True

    projects = scope["projects"] if scope["projects"] else [None]

    async with cl.Step(name="Searching meetings", type="tool") as step:
        step.input = question
        for project in projects:
            retriever = MultiRoundRetriever(
                doc_store=doc_store,
                graph=graph,
                vectors=vectors,
                max_rounds=settings.max_retrieval_rounds,
            )
            result = retriever.search(question, project=project, correction_hint=correction_hint)
            existing_ids = {s["segment_id"] for s in all_segments}
            all_segments.extend(s for s in result.segments if s["segment_id"] not in existing_ids)
            rounds_used = max(rounds_used, result.rounds_used)
            if not result.exhausted:
                exhausted = False

        merged = RetrievalResult(
            segments=all_segments,
            rounds_used=rounds_used,
            exhausted=exhausted,
        )

        seg_count = len(all_segments)
        if seg_count:
            topics = list({s["topic"] for s in all_segments[:5]})
            step.output = (
                f"Found **{seg_count}** relevant segment(s) in {rounds_used} round(s).\n"
                f"Topics: {', '.join(topics)}"
            )
        else:
            step.output = f"No segments found after {rounds_used} round(s)."

    # ── Step 3: Synthesize ────────────────────────────────────────────────────
    async with cl.Step(name="Synthesizing answer", type="tool") as step:
        synth = Synthesizer()
        synthesis = synth.synthesize(
            question,
            merged,
            history=history,
            max_rounds=settings.max_retrieval_rounds,
        )
        conf = synthesis.confidence
        step.output = f"Confidence: **{conf['level']}** — {conf['explanation']}"

    # ── Format response ───────────────────────────────────────────────────────
    lines = [synthesis.answer]

    if synthesis.sources:
        lines.append("\n**Sources:**")
        for src in synthesis.sources:
            lines.append(
                f"- [{src.get('project')} | {src.get('meeting_title')} | {src.get('topic')}]"
                f" — *{src.get('excerpt', '')}*"
            )

    emoji = CONFIDENCE_EMOJI.get(conf["level"], "⬜")
    lines.append(f"\n---\n{emoji} **Confidence: {conf['level'].replace('_', ' ').title()}** — {conf['explanation']}")

    response_text = "\n".join(lines)

    memory.add_turn(current_key, role="user", content=question)
    memory.add_turn(current_key, role="assistant", content=synthesis.answer)

    await cl.Message(content=response_text).send()


# ── File upload handling ──────────────────────────────────────────────────────

async def _handle_uploads(elements: list) -> None:
    scope = get_active_scope()
    project = scope["projects"][0] if scope["projects"] else None

    if not project:
        await cl.Message(
            content="Select a project in the panel before uploading files."
        ).send()
        return

    subfolder = scope["subfolders"][0].split("/")[-1] if scope["subfolders"] else ""
    uploaded, skipped = [], []

    for el in elements:
        if not hasattr(el, "path") or not el.path:
            continue
        from pathlib import Path
        p = Path(el.path)
        if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
            skipped.append(el.name)
            continue
        with open(p, "rb") as f:
            files = [("files", (el.name, f, "application/octet-stream"))]
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{API_BASE}/projects/{project}/upload",
                    params={"subfolder": subfolder},
                    files=files,
                    timeout=30,
                )
        if resp.status_code == 201:
            uploaded.append(el.name)
        else:
            skipped.append(el.name)

    parts = []
    if uploaded:
        parts.append(f"Registered **{len(uploaded)}** file(s) as pending: {', '.join(uploaded)}")
        parts.append("Hit **Process** in the panel to ingest them.")
    if skipped:
        parts.append(f"Skipped (unsupported format): {', '.join(skipped)}")
    await cl.Message(content="\n".join(parts) or "No files processed.").send()
