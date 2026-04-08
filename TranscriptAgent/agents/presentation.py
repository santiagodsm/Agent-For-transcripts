from __future__ import annotations

from pathlib import Path


def generate_presentation_files(content: dict, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    md_path = output_dir / "presentation.md"
    lines = [f"# {content['title']}", ""]
    for idx, section in enumerate(content.get("sections", []), start=1):
        lines.append(f"## Slide {idx}: {section['heading']}")
        lines.extend([f"- {b}" for b in section.get("bullets", [])])
        lines.append(f"- Citation: {section['citation']}")
        lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return {"markdown": str(md_path)}
