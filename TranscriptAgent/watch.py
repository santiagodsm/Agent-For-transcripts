from __future__ import annotations

import time
from pathlib import Path

from TranscriptAgent.config import load_settings
from TranscriptAgent.process import ingest_file


def main() -> None:
    try:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer
    except ImportError as exc:
        raise RuntimeError("watchdog is required for watch mode") from exc

    class InboxHandler(FileSystemEventHandler):
        def on_created(self, event):
            if event.is_directory:
                return
            p = Path(event.src_path)
            if p.suffix.lower() not in {".txt", ".vtt", ".srt", ".docx"}:
                return
            project = p.parent.name
            ingest_file(p, project)
            print(f"Processed {p} for project={project}")

    settings = load_settings()
    inbox = settings.data_dir / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)

    observer = Observer()
    observer.schedule(InboxHandler(), str(inbox), recursive=True)
    observer.start()
    print(f"Watching: {inbox}")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()


if __name__ == "__main__":
    main()
