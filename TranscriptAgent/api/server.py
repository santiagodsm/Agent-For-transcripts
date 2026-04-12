from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from TranscriptAgent.config import load_settings
from TranscriptAgent.knowledge.document_store import DocumentStore

app = FastAPI(title="MeetingMind API")

# In-memory scope store (single-user local app)
_active_scope: dict = {"projects": [], "subfolders": []}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_store() -> DocumentStore:
    settings = load_settings()
    return DocumentStore(settings.db_path)


# ── Projects ──────────────────────────────────────────────────────────────────

class ProjectCreate(BaseModel):
    name: str


@app.get("/projects")
def list_projects():
    store = get_store()
    projects = store.list_projects()
    result = []
    for p in projects:
        subfolders = store.list_subfolders(p["name"])
        files = store.list_files(project=p["name"])
        result.append({**p, "subfolders": subfolders, "files": files})
    return result


@app.post("/projects", status_code=201)
def create_project(body: ProjectCreate):
    store = get_store()
    existing = store.get_project(body.name)
    if existing:
        raise HTTPException(status_code=409, detail="Project already exists")
    project = store.create_project(body.name)
    settings = load_settings()
    (settings.data_dir / "inbox" / body.name).mkdir(parents=True, exist_ok=True)
    return project


@app.delete("/projects/{project_name}", status_code=204)
def delete_project(project_name: str):
    store = get_store()
    store.delete_project(project_name)


# ── Subfolders ────────────────────────────────────────────────────────────────

class SubfolderCreate(BaseModel):
    name: str


@app.get("/projects/{project_name}/subfolders")
def list_subfolders(project_name: str):
    store = get_store()
    return store.list_subfolders(project_name)


@app.post("/projects/{project_name}/subfolders", status_code=201)
def create_subfolder(project_name: str, body: SubfolderCreate):
    store = get_store()
    existing = store.get_subfolder(project_name, body.name)
    if existing:
        raise HTTPException(status_code=409, detail="Subfolder already exists")
    settings = load_settings()
    (settings.data_dir / "inbox" / project_name / body.name).mkdir(parents=True, exist_ok=True)
    return store.create_subfolder(project_name, body.name)


# ── Files ─────────────────────────────────────────────────────────────────────

@app.get("/projects/{project_name}/files")
def list_files(project_name: str, subfolder: Optional[str] = None):
    store = get_store()
    return store.list_files(project=project_name, subfolder=subfolder)


@app.get("/files/{file_id}")
def get_file(file_id: str):
    store = get_store()
    f = store.get_file(file_id)
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    return f


@app.post("/projects/{project_name}/upload", status_code=201)
async def upload_files(
    project_name: str,
    subfolder: str = "",
    files: list[UploadFile] = File(...),
):
    store = get_store()
    settings = load_settings()

    # Ensure project exists
    if not store.get_project(project_name):
        store.create_project(project_name)

    # Ensure subfolder exists if specified
    if subfolder and not store.get_subfolder(project_name, subfolder):
        store.create_subfolder(project_name, subfolder)

    dest_dir = settings.data_dir / "inbox" / project_name / subfolder
    dest_dir.mkdir(parents=True, exist_ok=True)

    registered = []
    for upload in files:
        dest_path = dest_dir / upload.filename
        with open(dest_path, "wb") as f:
            shutil.copyfileobj(upload.file, f)

        if store.file_already_registered(str(dest_path)):
            continue

        record = store.register_file(
            project=project_name,
            subfolder=subfolder,
            filename=upload.filename,
            filepath=str(dest_path),
            source="upload",
        )
        registered.append(record)

    return {"registered": len(registered), "files": registered}


@app.post("/files/{file_id}/retry")
def retry_file(file_id: str):
    store = get_store()
    f = store.get_file(file_id)
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    if f["status"] != "failed":
        raise HTTPException(status_code=400, detail="Only failed files can be retried")
    store.update_file_status(file_id, "pending")
    return store.get_file(file_id)


# ── Processing ────────────────────────────────────────────────────────────────

class ProcessRequest(BaseModel):
    project: str
    subfolder: Optional[str] = None


@app.post("/process")
async def process_files(body: ProcessRequest):
    store = get_store()
    pending = store.get_pending_files(body.project, body.subfolder)
    if not pending:
        return {"message": "No pending files", "processed": 0}

    # Run ingestion in a background task so the endpoint returns immediately
    asyncio.create_task(_run_ingestion(pending, store))
    return {"message": f"Processing {len(pending)} file(s)", "queued": len(pending), "file_ids": [f["file_id"] for f in pending]}


async def _run_ingestion(files: list[dict], store: DocumentStore) -> None:
    from TranscriptAgent.process import ingest_file
    for f in files:
        file_id = f["file_id"]
        store.update_file_status(file_id, "ingesting")
        try:
            await asyncio.to_thread(ingest_file, f["filepath"], f["project"])
            store.update_file_status(file_id, "ready")
        except Exception as exc:
            store.update_file_status(file_id, "failed", error_message=str(exc))


# ── Tree (full project tree for the panel) ────────────────────────────────────

@app.get("/tree")
def get_tree():
    store = get_store()
    projects = store.list_projects()
    tree = []
    for p in projects:
        subfolders = store.list_subfolders(p["name"])
        root_files = store.list_files(project=p["name"], subfolder="")
        sf_nodes = []
        for sf in subfolders:
            sf_files = store.list_files(project=p["name"], subfolder=sf["name"])
            sf_nodes.append({**sf, "files": sf_files})
        tree.append({
            **p,
            "root_files": root_files,
            "subfolders": sf_nodes,
        })
    return tree


# ── Active scope (shared between file panel and Chainlit) ─────────────────────

class ScopeUpdate(BaseModel):
    projects: list[str] = []
    subfolders: list[str] = []  # format: "project/subfolder"


@app.get("/scope")
def get_scope():
    return _active_scope


@app.put("/scope")
def set_scope(body: ScopeUpdate):
    global _active_scope
    _active_scope = {"projects": body.projects, "subfolders": body.subfolders}
    return _active_scope
