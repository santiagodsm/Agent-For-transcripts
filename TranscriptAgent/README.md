# Transcript Intelligence Platform (Local, Mac-ready)

A local-first agentic platform for transcript ingestion, topic segmentation, idea extraction, temporal tracking, graph-first retrieval, and grounded responses.

## Quick start

```bash
cd TranscriptAgent
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
cp .env.example .env
python main.py ingest --file tests/fixtures/sample_meeting.txt --project MyProject
python main.py ask --question "What is the current position on agent architecture?" --project MyProject
pytest -q
```

## Features implemented

- Multi-format loaders: `.txt`, `.vtt`, `.srt`, `.docx`
- Topic segmentation into coherent sections
- Idea/entity/decision/question/action extraction
- Temporal linking and supersession tracking
- Temporal weighting with recency + supersession + confirmation boosts
- Graph store (NetworkX) + document store (SQLite) + lightweight vector index (SQLite token overlap)
- Router + Research + Content + Presentation + Analysis agents
- Drop-in ingestion flow + batch + watch mode

## Notes

This is a production-ready scaffold with deterministic local extraction logic by default.
You can wire LLM APIs by extending the prompt drivers in `ingestion/segmenter.py` and `ingestion/extractor.py`.
