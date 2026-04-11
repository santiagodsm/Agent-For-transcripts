from __future__ import annotations

import argparse
from pathlib import Path

from TranscriptAgent.agents.content import build_structured_content
from TranscriptAgent.agents.presentation import generate_presentation_files
from TranscriptAgent.agents.research import run_research
from TranscriptAgent.agents.router import classify_intent
from TranscriptAgent.config import load_settings
from TranscriptAgent.ingestion.batch_processor import process_inbox
from TranscriptAgent.process import ingest_file


def cmd_ingest(args: argparse.Namespace) -> None:
    result = ingest_file(args.file, args.project)
    print(result)


def cmd_batch(_: argparse.Namespace) -> None:
    settings = load_settings()
    processed = process_inbox(settings.data_dir / "inbox")
    print({"processed": len(processed), "files": processed})


def cmd_ask(args: argparse.Namespace) -> None:
    intent = classify_intent(args.question)
    research = run_research(args.question, project=args.project)

    if intent == "question":
        print("Answer context:")
        for item in research["context"][:10]:
            print(item["citation"])
            print(item["text"][:220], "\n")
        return

    content = build_structured_content(research, tone="executive")
    if intent in {"content_generation", "analysis"}:
        print(content)
        return

    settings = load_settings()
    files = generate_presentation_files(content, settings.output_dir)
    print({"presentation_files": files, "title": content["title"]})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Transcript Intelligence Platform")
    sub = p.add_subparsers(dest="cmd", required=True)

    ingest = sub.add_parser("ingest")
    ingest.add_argument("--file", required=True)
    ingest.add_argument("--project", required=True)
    ingest.set_defaults(func=cmd_ingest)

    batch = sub.add_parser("batch")
    batch.set_defaults(func=cmd_batch)

    ask = sub.add_parser("ask")
    ask.add_argument("--question", required=True)
    ask.add_argument("--project")
    ask.set_defaults(func=cmd_ask)
    return p


if __name__ == "__main__":
    parser = build_parser()
    ns = parser.parse_args()
    ns.func(ns)
