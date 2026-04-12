from __future__ import annotations

import httpx
import chainlit as cl
from chainlit import user_session

API_BASE = "http://localhost:8000"
SUPPORTED_EXTENSIONS = {".txt", ".vtt", ".srt", ".docx"}


# ── Helpers ───────────────────────────────────────────────────────────────────

def get_active_scope() -> dict:
    """Returns {projects: [...], subfolders: [...]} checked by user."""
    return user_session.get("active_scope", {"projects": [], "subfolders": []})


def set_active_scope(scope: dict) -> None:
    user_session.set("active_scope", scope)


def scope_label(scope: dict) -> str:
    if not scope["projects"] and not scope["subfolders"]:
        return "No project selected"
    parts = []
    for p in scope["projects"]:
        parts.append(p)
    for s in scope["subfolders"]:
        parts.append(s)
    return ", ".join(parts)


# ── Session start ─────────────────────────────────────────────────────────────

@cl.on_chat_start
async def on_start():
    user_session.set("active_scope", {"projects": [], "subfolders": []})

    await cl.Message(
        content=(
            "**MeetingMind** is ready.\n\n"
            "Use the panel on the right to:\n"
            "- Create a project and subfolders\n"
            "- Upload or drop transcript files\n"
            "- Hit **Process** to ingest pending files\n"
            "- Check projects/subfolders to set your chat scope\n\n"
            "Then ask me anything about your meetings."
        )
    ).send()


# ── Message handler ───────────────────────────────────────────────────────────

@cl.on_message
async def on_message(message: cl.Message):
    scope = get_active_scope()

    # Handle file uploads dropped into chat
    if message.elements:
        await _handle_uploads(message.elements, scope)
        return

    if not scope["projects"] and not scope["subfolders"]:
        await cl.Message(
            content="No project is active. Select a project or subfolder in the panel on the right first."
        ).send()
        return

    question = message.content.strip()
    if not question:
        return

    # Determine which projects to search
    projects = scope["projects"] if scope["projects"] else [None]

    thinking = await cl.Message(content="Searching your meetings...").send()

    from TranscriptAgent.agents.router import classify_intent
    from TranscriptAgent.agents.research import run_research
    from TranscriptAgent.agents.content import build_structured_content
    from TranscriptAgent.agents.presentation import generate_presentation_files
    from TranscriptAgent.config import load_settings

    intent = classify_intent(question)

    # Merge research across all active projects
    all_context = []
    all_segments = []
    for project in projects:
        result = run_research(question, project=project)
        all_context.extend(result.get("context", []))
        all_segments.extend(result.get("segments", []))

    await thinking.remove()

    if not all_context:
        await cl.Message(
            content="I couldn't find relevant content in your meetings. Try ingesting more transcripts or broadening your scope."
        ).send()
        return

    if intent == "question":
        lines = [f"**Active scope:** {scope_label(scope)}\n"]
        for item in all_context[:8]:
            lines.append(f"> {item['citation']}")
            lines.append(f"{item['text'][:400]}\n")
        await cl.Message(content="\n".join(lines)).send()

    elif intent in {"content_generation", "analysis"}:
        merged = {"project": scope_label(scope), "segments": all_segments, "context": all_context}
        content = build_structured_content(merged, tone="executive")
        lines = [f"# {content['title']}\n"]
        for section in content["sections"]:
            lines.append(f"## {section['heading']}")
            lines.append(section["key_point"])
            for bullet in section.get("bullets", []):
                lines.append(f"- {bullet}")
            lines.append(f"*{section['citation']}*\n")
        await cl.Message(content="\n".join(lines)).send()

    elif intent == "presentation":
        settings = load_settings()
        merged = {"project": scope_label(scope), "segments": all_segments, "context": all_context}
        content = build_structured_content(merged, tone="executive")
        files = generate_presentation_files(content, settings.output_dir)
        md_path = files["markdown"]
        md_text = open(md_path).read()
        elements = [cl.Text(name="presentation.md", content=md_text, display="inline")]
        await cl.Message(
            content=f"Presentation generated: `{md_path}`",
            elements=elements,
        ).send()


# ── File upload handling ───────────────────────────────────────────────────────

async def _handle_uploads(elements: list, scope: dict) -> None:
    project = scope["projects"][0] if scope["projects"] else None

    if not project:
        await cl.Message(
            content="Select a project in the panel before uploading files."
        ).send()
        return

    subfolder = scope["subfolders"][0].split("/")[-1] if scope["subfolders"] else ""

    uploaded = []
    skipped = []
    for el in elements:
        if not hasattr(el, "path") or not el.path:
            continue
        from pathlib import Path as _Path
        p = _Path(el.path)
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

    msg_parts = []
    if uploaded:
        msg_parts.append(f"Registered **{len(uploaded)}** file(s) as pending: {', '.join(uploaded)}")
        msg_parts.append("Hit **Process** in the panel to ingest them.")
    if skipped:
        msg_parts.append(f"Skipped (unsupported format): {', '.join(skipped)}")

    await cl.Message(content="\n".join(msg_parts) or "No files processed.").send()
