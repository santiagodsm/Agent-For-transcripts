from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(slots=True)
class Settings:
    # Storage
    data_dir: Path = Path(os.getenv("DATA_DIR", "./data"))
    db_path: Path = Path(os.getenv("DB_PATH", "./data/knowledge.db"))
    graph_path: Path = Path(os.getenv("GRAPH_PATH", "./data/graph.json"))   # legacy, used for migration only
    graph_db_path: Path = Path(os.getenv("GRAPH_DB_PATH", "./data/graph.db"))
    vector_db_path: Path = Path(os.getenv("VECTOR_DB_PATH", "./data/vector.db"))
    output_dir: Path = Path(os.getenv("OUTPUT_DIR", "./data/outputs"))
    half_life_days: int = int(os.getenv("HALF_LIFE_DAYS", "30"))

    # LLM
    llm_provider: str = os.getenv("LLM_PROVIDER", "anthropic")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "")
    model_segmentation: str = os.getenv("MODEL_SEGMENTATION", "claude-sonnet-4-6")
    model_extraction: str = os.getenv("MODEL_EXTRACTION", "claude-haiku-4-5-20251001")
    model_chat: str = os.getenv("MODEL_CHAT", "claude-sonnet-4-6")
    max_retrieval_rounds: int = int(os.getenv("MAX_RETRIEVAL_ROUNDS", "3"))
    memory_max_turns: int = int(os.getenv("MEMORY_MAX_TURNS", "20"))

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "inbox").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "processed").mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
