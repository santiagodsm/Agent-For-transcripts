from __future__ import annotations

import time
from pathlib import Path

from TranscriptAgent.config import load_settings
from TranscriptAgent.knowledge.document_store import DocumentStore

SUPPORTED = {".txt", ".vtt", ".srt", ".docx"}


def main() -> None:
    try:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer
    except ImportError as exc:
        raise RuntimeError("watchdog is required for watch mode: pip install -e .[watch]") from exc

    settings = load_settings()
    store = DocumentStore(settings.db_path)

    class InboxHandler(FileSystemEventHandler):
        def on_created(self, event):
            if event.is_directory:
                return
            p = Path(event.src_path)
            if p.suffix.lower() not in SUPPORTED:
                return
            if store.file_already_registered(str(p)):
                return

            # Derive project and subfolder from folder structure:
            # inbox/<project>/<subfolder>/file  OR  inbox/<project>/file
            rel = p.relative_to(inbox)
            parts = rel.parts
            if len(parts) == 1:
                project = inbox.name
                subfolder = ""
            elif len(parts) == 2:
                project = parts[0]
                subfolder = ""
            else:
                project = parts[0]
                subfolder = parts[1]

            # Ensure project + subfolder exist in the store
            if not store.get_project(project):
                store.create_project(project)
            if subfolder and not store.get_subfolder(project, subfolder):
                store.create_subfolder(project, subfolder)

            record = store.register_file(
                project=project,
                subfolder=subfolder,
                filename=p.name,
                filepath=str(p),
                source="folder",
            )
            print(f"Detected {p.name} → project={project}, subfolder={subfolder!r}, status=pending (file_id={record['file_id']})")

    inbox = settings.data_dir / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)

    observer = Observer()
    observer.schedule(InboxHandler(), str(inbox), recursive=True)
    observer.start()
    print(f"Watching: {inbox}  (files registered as pending — hit Process in the UI to ingest)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()


if __name__ == "__main__":
    main()
