"""Convert SEC filing HTML downloads to year-organized Markdown with Docling."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from docling.document_converter import DocumentConverter

DATA_DIR = Path(__file__).resolve().parent
INPUT_DIR = DATA_DIR / "downloads"
OUTPUT_DIR = DATA_DIR / "markdown"
SKIP_EXISTING = True


def _manifest_filings(manifest_path: Path) -> list[dict[str, Any]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    filings = manifest.get("filings", [])
    if not filings:
        raise ValueError(f"No filings listed in {manifest_path}")
    return filings


def _path_under(directory: Path, relative_path: str) -> Path:
    path = (directory / relative_path).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise ValueError(f"Manifest path escapes {directory}: {relative_path}")
    return path


def convert_downloads_to_markdown() -> dict[str, Any]:
    input_manifest_path = INPUT_DIR / "manifest.json"
    if not input_manifest_path.is_file():
        raise FileNotFoundError(
            f"Missing {input_manifest_path}. Run `uv run data/download.py` first."
        )

    source_manifest = json.loads(input_manifest_path.read_text(encoding="utf-8"))
    filings = _manifest_filings(input_manifest_path)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    converter = DocumentConverter()
    output_manifest: dict[str, Any] = {
        "source": source_manifest.get("source", "SEC EDGAR"),
        "converted_at_utc": datetime.now(UTC).isoformat(),
        "form": source_manifest.get("form", "10-K"),
        "downloaded_count": source_manifest.get("downloaded_count", len(filings)),
        "converted_count": 0,
        "filings": [],
    }

    for filing in filings:
        html_relative = str(Path(filing["local_path"]))
        html_path = _path_under(INPUT_DIR, html_relative)
        if not html_path.is_file():
            raise FileNotFoundError(f"Missing HTML filing: {html_path}")

        markdown_relative = str(Path(html_relative).with_suffix(".md"))
        markdown_path = _path_under(OUTPUT_DIR, markdown_relative)
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        if SKIP_EXISTING and markdown_path.is_file():
            print(f"Skipping existing {markdown_relative}")
        else:
            print(f"Converting {html_relative}...")
            document = converter.convert(html_path).document
            markdown_path.write_text(document.export_to_markdown(), encoding="utf-8")

        output_manifest["filings"].append(
            {
                **filing,
                "html_local_path": html_relative,
                "local_path": markdown_relative,
            }
        )
        output_manifest["converted_count"] += 1

    manifest_path = OUTPUT_DIR / "manifest.json"
    manifest_path.write_text(
        json.dumps(output_manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_manifest


if __name__ == "__main__":
    result = convert_downloads_to_markdown()
    print(
        f"Converted {result['converted_count']} filing(s) from {INPUT_DIR} to {OUTPUT_DIR}"
    )
    print(f"Manifest: {OUTPUT_DIR / 'manifest.json'}")
