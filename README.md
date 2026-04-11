# Agent for Transcripts

A local-first agentic platform that turns meeting transcripts into a searchable, time-aware knowledge base. Ingest transcripts, extract structured knowledge, and ask natural-language questions — no cloud or LLM API required by default.

---

## How it works

```
Transcript file
  → Load & parse turns
  → Segment by topic
  → Extract ideas, decisions, entities, actions
  → Link ideas across meetings (temporal supersession)
  → Store in SQLite + graph + vector index
  → Answer questions with grounded, cited context
```

---

## Features

- **Multi-format ingestion** — `.txt`, `.vtt`, `.srt`, `.docx`
- **Topic segmentation** — turns bucketed into coherent topic segments
- **Structured extraction** — ideas, decisions, questions, actions, named entities
- **Temporal tracking** — ideas linked across meetings; newer positions supersede older ones
- **Temporal weighting** — recency decay + supersession + confirmation boosts rank what's current
- **Three-layer knowledge base** — SQLite document store, JSON graph, SQLite lexical vector index
- **Graph-first retrieval** — BFS traversal over the knowledge graph before falling back to vector search
- **Agent layer** — intent router, research agent, content structurer, markdown presentation generator
- **Three run modes** — CLI, batch inbox processor, live folder watcher
- **No LLM required** — fully deterministic by default; pluggable for LLM-powered extraction

---

## Quick start

```bash
cd TranscriptAgent
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
cp .env.example .env

# Ingest a transcript
python main.py ingest --file tests/fixtures/sample_meeting.txt --project MyProject

# Ask a question
python main.py ask --question "What is the agent architecture decision?" --project MyProject

# Run the tests
pytest -q
```

---

## Installation options

```bash
pip install -e .[dev]    # base + pytest
pip install -e .[watch]  # adds watchdog for watch mode
pip install -e .[docx]   # adds python-docx for .docx files
```

Requires Python 3.11+.

---

## CLI reference

### Ingest a single file
```bash
python main.py ingest --file path/to/transcript.txt --project ProjectName
```

### Batch ingest (processes everything in `data/inbox/`)
```bash
python main.py batch
```
Drop files into `data/inbox/<ProjectName>/` — the folder name becomes the project.

### Ask a question
```bash
python main.py ask --question "What did we decide about the data model?" --project ProjectName
```
Intent is classified automatically:
- **question** → prints cited context passages
- **analysis** / **content_generation** → returns structured content
- **presentation** → writes a markdown slide deck to `data/outputs/presentation.md`

### Watch mode (live ingestion)
```bash
pip install -e .[watch]
python watch.py
```
Monitors `data/inbox/` and ingests new files as they arrive.

---

## Configuration

Copy `.env.example` to `.env` and adjust as needed:

| Variable | Default | Purpose |
|---|---|---|
| `DATA_DIR` | `./data` | Root directory for all data |
| `DB_PATH` | `./data/knowledge.db` | SQLite document store |
| `GRAPH_PATH` | `./data/graph.json` | Knowledge graph |
| `VECTOR_DB_PATH` | `./data/vector.db` | Lexical vector index |
| `OUTPUT_DIR` | `./data/outputs` | Generated presentation artifacts |
| `HALF_LIFE_DAYS` | `30` | Temporal decay rate for idea weighting |
| `OPENAI_API_KEY` | — | Optional — for future LLM extraction |
| `AZURE_OPENAI_*` | — | Optional — Azure OpenAI alternative |

---

## Project structure

```
TranscriptAgent/
├── main.py                  # CLI entry point
├── process.py               # Core ingest_file() pipeline
├── watch.py                 # Live folder watcher
├── config.py                # Settings from env vars
├── schemas.py               # Data types (Transcript, Segment, Idea, ...)
├── ingestion/
│   ├── loader.py            # File → RawTranscript
│   ├── segmenter.py         # Transcript → TopicSegment[]
│   ├── extractor.py         # Segment → ideas, entities, decisions, actions
│   ├── idea_linker.py       # Temporal supersession linking
│   ├── temporal_scorer.py   # Recency/stance/frequency weighting
│   ├── graph_writer.py      # Writes to all three stores
│   ├── batch_processor.py   # Inbox batch runner
│   └── file_organizer.py    # Artifact persistence
├── knowledge/
│   ├── document_store.py    # SQLite: segments + ideas
│   ├── graph.py             # JSON knowledge graph (BFS traversal)
│   └── vector_store.py      # SQLite TF cosine similarity
├── agents/
│   ├── router.py            # Intent classification
│   ├── research.py          # Graph + vector retrieval
│   ├── content.py           # Structured content builder
│   ├── presentation.py      # Markdown slide deck generator
│   └── analysis.py          # Cross-project comparison
├── ui/app.py                # Placeholder for Streamlit/Chainlit UI
└── templates/prompts/       # Prompt templates for future LLM integration
```

---

## Extending with LLMs

The segmenter and extractor use keyword heuristics by default. To upgrade:

1. Fill in the prompt templates in `templates/prompts/segment.txt` and `templates/prompts/extract.txt`
2. Replace the logic in `ingestion/segmenter.py → _classify_topic()` and `ingestion/extractor.py → extract_from_segment()` with LLM calls
3. Set your API key in `.env`

Everything else — storage, retrieval, temporal weighting, agents — works unchanged.

---

## Transcript format

The default loader expects timestamped lines:

```
00:00:01 Speaker Name: Text of what they said.
00:01:10 Another Speaker: Their response.
```

Lines without timestamps are accepted as plain text. Dates are inferred from the filename (e.g. `2025-03-15_meeting.txt`).
