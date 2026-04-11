# TranscriptAgent — Claude Context

## What this project is

A **local-first transcript intelligence platform**. It ingests meeting transcripts (`.txt`, `.vtt`, `.srt`, `.docx`), extracts structured knowledge (segments, ideas, entities, decisions, actions), stores everything in a three-layer knowledge base, and answers natural-language questions grounded in that knowledge — no cloud dependencies required by default.

---

## Repository layout

```
TranscriptAgent/
├── main.py               # CLI entry point (ingest | batch | ask)
├── process.py            # Core ingest_file() function — the main pipeline
├── watch.py              # Watchdog-based folder watcher for live ingestion
├── config.py             # Settings dataclass, reads from env vars
├── schemas.py            # All data types: TranscriptTurn, RawTranscript, TopicSegment, Idea, ExtractionResult
│
├── ingestion/
│   ├── loader.py         # Parses .txt/.vtt/.srt/.docx → RawTranscript
│   ├── segmenter.py      # Keyword-heuristic topic segmentation → TopicSegment[]
│   ├── extractor.py      # Regex/heuristic extraction of ideas, entities, decisions, questions, actions
│   ├── idea_linker.py    # Links new ideas to prior ones on the same topic (temporal supersession)
│   ├── graph_writer.py   # Writes segment + ideas into all three stores
│   ├── temporal_scorer.py # Computes a recency/stance/frequency weight for each Idea
│   ├── batch_processor.py # Walks data/inbox/, ingests all supported files
│   └── file_organizer.py  # Copies raw file + writes segments.json / ideas.json to data/processed/
│
├── knowledge/
│   ├── document_store.py # SQLite — tables: segments, ideas
│   ├── graph.py          # In-memory NetworkX-style graph persisted as graph.json
│   └── vector_store.py   # SQLite TF cosine similarity (no embeddings API needed)
│
├── agents/
│   ├── router.py         # Keyword intent classifier → "question" | "analysis" | "content_generation" | "presentation"
│   ├── research.py       # Graph-first retrieval, falls back to vector search; applies temporal weights
│   ├── content.py        # Structures research result into titled sections with bullets
│   ├── presentation.py   # Writes a markdown slide deck to data/outputs/presentation.md
│   └── analysis.py       # Cross-project topic comparison (skeleton)
│
├── ui/app.py             # Placeholder for Chainlit/Streamlit — currently just wraps run_research()
├── templates/prompts/    # Placeholder .txt files for future LLM prompt templates
└── tests/
    ├── fixtures/sample_meeting.txt   # 5-turn timestamped transcript used by all tests
    └── test_pipeline.py              # 4 tests: loader, end-to-end ingest, research, temporal weight
```

---

## Data flow

```
File on disk
  └─► loader.py          → RawTranscript (turns list)
        └─► segmenter.py → TopicSegment[] (keyword-bucketed)
              └─► extractor.py   → ExtractionResult (ideas, entities, decisions, questions, actions)
                    └─► idea_linker.py  → ideas with .supersedes / .stance filled in
                          └─► graph_writer.py → writes to:
                                ├── DocumentStore (SQLite: segments + ideas tables)
                                ├── KnowledgeGraph (JSON: nodes/edges)
                                └── VectorStore (SQLite: TF text index)
                          └─► file_organizer.py → data/processed/<project>/meetings/<date_title>/
                                                      raw.<ext>, segments.json, ideas.json
```

**Query flow:**
```
question text
  └─► router.py        → intent string
        └─► research.py → graph.traverse(terms) → matched segment IDs
                           └─► if no graph hits: vector_store.search()
                                 └─► temporal_scorer ranks ideas
                                       → returns {context, segments, idea_weights}
              └─► content.py / presentation.py / print  (depending on intent)
```

---

## Storage: three layers

| Layer | File | What's stored |
|---|---|---|
| DocumentStore | `data/knowledge.db` | `segments` table (full text, topic, speakers) + `ideas` table (statement, stance, supersedes) |
| KnowledgeGraph | `data/graph.json` | Nodes: Project, Meeting, TopicSegment, Idea, Entity. Edges: belongs_to, has_topic, expresses, supersedes, mentions |
| VectorStore | `data/vector.db` | TF token vectors per segment; cosine similarity search — **no embedding API needed** |

---

## Key design decisions

1. **No LLM required by default.** Segmentation (`segmenter.py`) and extraction (`extractor.py`) are pure keyword/regex heuristics. LLM integration is intended to replace these via the prompt templates in `templates/prompts/`.

2. **Graph-first retrieval.** `research.py` traverses the knowledge graph up to 2 hops from query terms before falling back to the vector index. This surfaces structurally related content even when exact terms don't match.

3. **Temporal weighting formula** (`temporal_scorer.py`):
   `weight = recency × supersession_boost × confirmation_boost × frequency_boost`
   - Recency decays with a configurable half-life (`HALF_LIFE_DAYS`, default 30 days)
   - `supersedes` link → ×1.5 boost
   - `stance == "abandoned"` → ×0.1 penalty
   - `stance == "confirmed"` → ×1.3 boost

4. **Project scoping.** Everything is keyed by a `project` string. All three stores support per-project filtering.

5. **Watch mode derives project name from folder.** Drop transcripts into `data/inbox/<ProjectName>/file.txt` and `watch.py` will ingest them with `project = folder_name`.

6. **Segment IDs are namespaced:** `<project>:<meeting_title>:<seg-N>`. Idea IDs: `idea:<project>:<seg-N>-idea-<line>`.

---

## Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DATA_DIR` | `./data` | Root for all data |
| `DB_PATH` | `./data/knowledge.db` | SQLite document store |
| `GRAPH_PATH` | `./data/graph.json` | Knowledge graph |
| `VECTOR_DB_PATH` | `./data/vector.db` | Vector index |
| `OUTPUT_DIR` | `./data/outputs` | Generated artifacts |
| `HALF_LIFE_DAYS` | `30` | Temporal decay rate |
| `OPENAI_API_KEY` | — | Optional: for future LLM extraction |
| `AZURE_OPENAI_*` | — | Optional: Azure OpenAI alternative |

---

## How to run

```bash
cd TranscriptAgent
python -m venv .venv && source .venv/bin/activate
pip install -e .[dev]          # base + pytest
pip install -e .[watch]        # adds watchdog for watch mode
pip install -e .[docx]         # adds python-docx for .docx files
cp .env.example .env           # edit paths/keys as needed

# Ingest a transcript
python main.py ingest --file tests/fixtures/sample_meeting.txt --project MyProject

# Ask a question
python main.py ask --question "What is the agent architecture decision?" --project MyProject

# Batch ingest everything in data/inbox/
python main.py batch

# Watch mode (live folder monitoring)
python watch.py

# Tests
pytest -q
```

---

## Extension points

- **Add LLM extraction:** Replace `_classify_topic()` in `segmenter.py` and `extract_from_segment()` in `extractor.py` with LLM calls using the prompt templates in `templates/prompts/segment.txt` / `extract.txt`.
- **Add real embeddings:** Replace `VectorStore` with a proper embedding-based store (e.g. ChromaDB, sqlite-vec) while keeping the same `.upsert()` / `.search()` interface.
- **Add a UI:** Wire `ui/app.py` into Streamlit or Chainlit — it already wraps `run_research()`.
- **Cross-project analysis:** `agents/analysis.py` has a `compare_projects()` skeleton.

---

## What the tests cover

| Test | What it checks |
|---|---|
| `test_loader_parses_turns` | Loader parses 5-turn `.txt` fixture correctly |
| `test_end_to_end_ingest` | Full pipeline runs, produces segments + artifacts |
| `test_research_returns_context` | Research agent finds context after ingestion |
| `test_temporal_weight_favors_recent_superseding` | Temporal scorer ranks a newer confirmed idea over an older proposed one |
