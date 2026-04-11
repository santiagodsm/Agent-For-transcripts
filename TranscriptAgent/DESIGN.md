# Transcript Intelligence Platform — Implementation Plan

## Architecture implemented

- Ingestion pipeline: loader -> segmenter -> extractor -> idea linker -> graph writer.
- Storage triad:
  - SQLite document store (`data/knowledge.db`)
  - NetworkX graph (`data/graph.json`)
  - SQLite lexical vector index (`data/vector.db`)
- Agent layer:
  - Router intent classifier
  - Research (graph-first, vector supplement)
  - Content structuring
  - Presentation artifact generation (markdown deck)
  - Analysis skeleton for cross-project comparison
- Ops:
  - CLI (`main.py`)
  - Batch inbox processing
  - Watch mode (`watch.py`)

## Build phases

1. ✅ Core local ingestion and retrieval
2. ✅ Temporal idea linking and weighting
3. ✅ Structured outputs and presentation artifact generation
4. ✅ Watch mode and test suite

## Configuration files

- `.env.example`: runtime knobs and paths
- `pyproject.toml`: packaging + dependencies + pytest config

## Test plan

1. Loader parses timestamped `.txt` transcript correctly.
2. End-to-end ingest stores segments + ideas and writes processed artifacts.
3. Research returns context grounded in ingested data.
4. Temporal scorer prioritizes recent/superseding ideas.
5. CLI query/presentation command runs successfully.
