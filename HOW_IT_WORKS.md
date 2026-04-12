# How MeetingMind Works — For Dummies

## The Big Idea

You have meeting recordings or transcripts. You want to ask questions about them later.

MeetingMind reads your transcripts, pulls out everything important, stores it in a smart way, and lets you have a conversation about your meetings — like asking a colleague who was in every single meeting you ever had.

---

## The Two Phases

Everything the app does falls into one of two phases:

```
Phase 1 — INGESTION        Phase 2 — CHAT
"Read and understand"       "Answer questions"

You give it a file    →    You ask a question
It reads and learns   →    It finds the answer
It stores what it     →    It shows you where
learned                     the answer came from
```

These are completely separate. You ingest once, then chat as many times as you want.

---

## Phase 1 — Ingestion (What happens when you hit Process)

When you upload a file and hit **Process**, here is exactly what happens, step by step:

### Step 1 — Load the file

The app opens your transcript file and reads every line.

It expects lines that look like this:
```
00:01:05 Santiago: We should use LangGraph as our framework.
00:02:10 Quan: Agreed. Let's confirm that decision.
```

Each line becomes a **Turn** — a timestamp, a speaker name, and what they said.

If the filename has a date in it (like `2025-03-15_meeting.txt`), it remembers that date. Otherwise it uses today.

---

### Step 2 — Segment the transcript

The full transcript gets sent to an AI (Claude Sonnet).

The AI reads the whole thing and breaks it into **Topic Segments** — coherent chunks where everyone was talking about the same thing.

For example, a 1-hour meeting might become:

```
Segment 1: "Agent Architecture Decision"        (turns 0–4)
Segment 2: "Data Governance Gap"               (turns 5–9)
Segment 3: "Q2 Roadmap Planning"               (turns 10–18)
Segment 4: "Action Items and Owners"           (turns 19–22)
```

Each segment gets a descriptive title and a 1–2 sentence summary.

> **Why not just search the raw text?**
> Because people ramble. A single topic might span 20 minutes with tangents and interruptions. Grouping by topic means when you ask "what did we decide about architecture?" you get the architecture chunk, not random scattered lines.

---

### Step 3 — Extract structured knowledge

Each segment is sent to a second AI (Claude Haiku — faster and cheaper).

For each segment, it extracts:

| What | Example |
|---|---|
| **Ideas** | "Agents should be independent and callable from an orchestrator" |
| **Decisions** | "LangGraph confirmed as the framework" |
| **Actions** | "David will draft governance options by Friday" |
| **Questions** | "Do we have a formal data dictionary?" |
| **Entities** | LangGraph, David, data catalog, Q2 |

Each idea also gets a **stance** — was it proposed, confirmed, revised, or abandoned?

---

### Step 4 — Link ideas across meetings

This is where it gets smart.

If you've ingested previous meetings, the app looks at the ideas from those meetings and compares them to the new ones.

If a new meeting has an idea on the same topic as an older meeting, it creates a link:

```
March meeting:  "We should use LangGraph"         → proposed
April meeting:  "LangGraph confirmed as framework" → confirmed, supersedes March idea
```

This means the app knows the April position is the current one, and the March position is outdated.

---

### Step 5 — Calculate how "current" each idea is

Every idea gets a **weight** — a number representing how relevant it still is today.

The weight goes up if:
- The idea is recent (newer = more relevant)
- The idea supersedes an older one (it's an update)
- The idea was confirmed (not just proposed)

The weight goes down if:
- The idea is old (decays over time, like a half-life of 30 days)
- The idea was abandoned

When you ask a question, ideas with higher weights float to the top of the answer.

---

### Step 6 — Store everything in three places

Everything extracted gets written to three different stores:

**Store 1 — Document Store (SQLite database)**
A structured table with every segment and every idea. Think of it like a spreadsheet you can query.

**Store 2 — Knowledge Graph (JSON file)**
A web of connections. Nodes are things (projects, meetings, segments, ideas, entities). Edges are relationships (belongs to, expresses, supersedes, mentions).

```
MyProject
  └── April 11 Meeting
        ├── Segment: Agent Architecture
        │     ├── Idea: "Agents should be independent"
        │     └── Entity: LangGraph
        └── Segment: Data Governance
              ├── Idea: "Need a data catalog"
              └── Action: "David drafts options"
```

**Store 3 — Vector Index (SQLite)**
A simple search index. Each segment is stored as a bag of words so the app can find segments that are similar to your question even if you don't use the exact same words.

---

### Step 7 — Save artifacts to disk

A copy of everything is saved to `data/processed/<ProjectName>/meetings/<date_title>/`:
- `raw.txt` — the original file
- `segments.json` — all the topic segments
- `ideas.json` — all the extracted ideas

---

## Phase 2 — Chat (What happens when you ask a question)

### Step 1 — Understand your intent

Your question gets classified into one of four types:

| You ask... | Intent | What happens |
|---|---|---|
| "What did we decide about LangGraph?" | question | Returns cited passages |
| "Summarize the architecture discussions" | content generation | Returns a structured readout |
| "Compare decisions across meetings" | analysis | Returns a comparison |
| "Create a presentation on Q2 plans" | presentation | Generates a markdown slide deck |

---

### Step 2 — Search the knowledge graph first

The app takes the key words from your question and walks the knowledge graph looking for matching nodes.

For "agent architecture decision":
- It finds the "Agent Architecture" segment node
- It follows edges 2 hops out — getting the meeting it came from, the ideas expressed in it, the entities mentioned

This finds content that is **structurally related** to your question, not just text-matched.

---

### Step 3 — Fall back to vector search if needed

If the graph search finds nothing, it falls back to the vector index.

It converts your question into a word frequency vector and finds the segments whose word distribution is most similar. This is how it catches cases where you use different words than the transcript did.

---

### Step 4 — Rank by recency and relevance

The matching segments get ranked by:
1. How many of your query terms appear in them
2. How recent the meeting was

So a segment from last week ranks above a segment from six months ago, all else equal.

---

### Step 5 — Return a grounded answer

The top segments are assembled into a response. Every piece of the answer includes a citation showing exactly where it came from:

```
[Project: MyProject | Meeting: april_11_meeting | Topic: Agent Architecture]
Agents should be kept independent and callable from an orchestrator...
```

You can always trace every answer back to the exact meeting and topic it came from. The app never makes things up — it only returns what is in your transcripts.

---

## The Three Apps Running at Once

When you run `./start.sh`, three things start:

```
http://localhost:8000  — The API (FastAPI)
                         The brain behind the scenes.
                         Handles files, projects, ingestion,
                         and stores the active scope.

http://localhost:5173  — The File Panel (React)
                         The right-side panel where you manage
                         projects, upload files, and set what
                         is active for the chat.

http://localhost:8080  — The Chat (Chainlit)
                         Where you ask questions and get answers.
```

They talk to each other like this:

```
File Panel  ──PUT /scope──►  API  ◄──GET /scope──  Chainlit
                              │
                    POST /process
                              │
                         runs ingestion pipeline
                         updates file status
```

When you check a project in the file panel, it tells the API "this is now active." When you send a message in the chat, Chainlit asks the API "what is currently active?" and searches only those projects.

---

## The Folder Structure on Disk

```
data/
├── inbox/                    ← Drop files here or upload via UI
│   └── MyProject/
│       └── Q1/
│           └── meeting.txt   ← Detected as pending automatically
│
├── processed/                ← Created after ingestion
│   └── MyProject/
│       └── meetings/
│           └── 2026-04-11_meeting/
│               ├── raw.txt
│               ├── segments.json
│               └── ideas.json
│
├── knowledge.db              ← SQLite: segments, ideas, files, projects
├── graph.json                ← Knowledge graph
├── vector.db                 ← Vector search index
└── outputs/
    └── presentation.md       ← Generated when you ask for a presentation
```

---

## The LLM Calls — What Gets Sent to AI and When

Only two things ever call the AI, and only during ingestion:

| Call | Model | When | What it receives | What it returns |
|---|---|---|---|---|
| Segmentation | Claude Sonnet | Once per file | The full transcript | List of topic segments with titles and summaries |
| Extraction | Claude Haiku | Once per segment | One segment's text | Ideas, decisions, actions, questions, entities |

The chat itself does **not** call an AI. It searches your stored data and returns passages from your own transcripts. This means:
- Answers are fast (no LLM call at query time)
- Answers are always grounded in your actual meetings
- It costs nothing to ask questions, only to ingest

---

## What Could Go Wrong and Why

| Symptom | Likely cause |
|---|---|
| "No project is active" | You haven't checked a project in the file panel |
| File stuck on ⏸ pending | You haven't hit Process yet |
| File stuck on ⟳ ingesting | Ingestion is running — wait for it |
| File shows ✗ failed | The LLM call failed (check your API key) or the file format is unsupported |
| Answer says "no relevant content" | The project has no ingested files, or your question terms don't match anything stored |
| Chat answers from wrong meetings | Check which projects are active in the panel |
