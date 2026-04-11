# TranscriptAgent

Core package for the Agent for Transcripts platform. See the [root README](../README.md) for full documentation.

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

## Package extras

```bash
pip install -e .[watch]   # watchdog for watch mode
pip install -e .[docx]    # python-docx for .docx transcripts
```

## Notes

Segmentation and extraction use keyword heuristics by default — no LLM or API key required.
To enable LLM-powered extraction, extend `ingestion/segmenter.py` and `ingestion/extractor.py`
using the prompt templates in `templates/prompts/`.
