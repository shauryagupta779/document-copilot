"""Page-aware Docling chunking for SEC HTML filings."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from docling.chunking import HybridChunker
from docling_core.transforms.chunker.hierarchical_chunker import HierarchicalChunker
from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from docling_core.types.doc import (
    BoundingBox,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
    Size,
)
from pydantic import ConfigDict

from ingest.sec_tables import ExtractedTable, TableRow, extract_sec_tables

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DOWNLOADS_DIR = DATA_DIR / "downloads"
MANIFEST_PATH = DATA_DIR / "markdown" / "manifest.json"

# gemini-embedding-001 accepts at most 2,048 tokens. A UTF-8 byte count is a
# conservative token upper bound; cap it at 1,536 bytes to leave API headroom.
CHUNK_MAX_TOKEN_BOUND = 1_536
_PAGE_BREAK_RE = re.compile(
    r"page\s*-?\s*break\s*-?\s*after\s*:\s*always", re.IGNORECASE
)
_ITEM_SECTION_RE = re.compile(
    r"^\s*(ITEM\s+\d+[A-Z]?(?:\.\d+)?\.?)(?:\s*[-:|]?\s*)(.{0,180})$",
    re.IGNORECASE,
)
_IGNORED_TAGS = {"script", "style", "ix:hidden"}
_BLOCK_TAGS = {
    "address",
    "article",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "li",
    "p",
    "section",
}


class Utf8ByteTokenizer(BaseTokenizer):
    """Token counter that guarantees generated inputs remain below Gemini's limit."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    max_tokens: int = CHUNK_MAX_TOKEN_BOUND

    def count_tokens(self, text: str) -> int:
        return len(text.encode("utf-8"))

    def get_max_tokens(self) -> int:
        return self.max_tokens

    def get_tokenizer(self) -> Callable[[str], int]:
        return self.count_tokens


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    chunk_index: int
    text: str
    page: str | None
    section: str | None
    token_count: int
    chunk_metadata: dict[str, Any]


class _FilingPageParser(HTMLParser):
    """Read visible SEC HTML text while retaining its explicit print-page breaks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pages: list[list[str]] = [[]]
        self._ignored: list[str] = []

    def _append(self, text: str) -> None:
        if not self._ignored and text:
            self.pages[-1].append(text)

    def _new_page(self) -> None:
        if any(part.strip() for part in self.pages[-1]):
            self.pages.append([])

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attributes = {key.lower(): value or "" for key, value in attrs}
        style = attributes.get("style", "")
        if tag == "hr" and _PAGE_BREAK_RE.search(style):
            self._new_page()
            return
        if self._ignored:
            if tag not in {"br", "img", "hr", "input", "meta", "link"}:
                self._ignored.append(tag)
            return
        if (
            tag in _IGNORED_TAGS
            or "hidden" in attributes
            or "display:none" in style.replace(" ", "").lower()
        ):
            self._ignored.append(tag)
            return
        if tag in _BLOCK_TAGS or tag == "tr":
            self._append("\n")
        elif tag in {"td", "th"}:
            self._append(" | ")
        elif tag == "br":
            self._append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._ignored:
            for index in range(len(self._ignored) - 1, -1, -1):
                if self._ignored[index] == tag:
                    del self._ignored[index:]
                    break
            return
        if tag in _BLOCK_TAGS or tag in {"tr", "table"}:
            self._append("\n")

    def handle_data(self, data: str) -> None:
        self._append(data)


def load_manifest_html_paths() -> dict[str, str]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    paths: dict[str, str] = {}
    for filing in manifest.get("filings", []):
        paths[filing["accession_number"]] = filing.get(
            "html_local_path",
            str(Path(filing["local_path"]).with_suffix(".htm")),
        )
    return paths


def html_path_for_accession(accession_number: str) -> Path:
    paths = load_manifest_html_paths()
    if accession_number not in paths:
        raise KeyError(f"Accession {accession_number} not found in {MANIFEST_PATH}")
    path = (DOWNLOADS_DIR / paths[accession_number]).resolve()
    if not path.is_relative_to(DOWNLOADS_DIR.resolve()):
        raise ValueError(f"Manifest HTML path escapes {DOWNLOADS_DIR}")
    if not path.is_file():
        raise FileNotFoundError(f"Missing HTML filing: {path}")
    return path


def _provenance(page: int, text: str) -> ProvenanceItem:
    return ProvenanceItem(
        page_no=page,
        bbox=BoundingBox(l=0, t=0, r=1, b=1),
        charspan=(0, len(text)),
    )


def _add_page_text(
    document: DoclingDocument, page_number: int, text_lines: list[str]
) -> None:
    if text_lines:
        text = "\n".join(text_lines)
        document.add_text(
            label=DocItemLabel.TEXT,
            text=text,
            prov=_provenance(page_number, text),
        )
        text_lines.clear()


def _page_labels(parser: _FilingPageParser) -> dict[int, str]:
    labels: dict[int, str] = {}
    for logical_page, raw_parts in enumerate(parser.pages, start=1):
        page_text = "".join(raw_parts)
        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        if logical_page == 1:
            labels[logical_page] = "Cover"
        else:
            last_line = lines[-1] if lines else ""
            is_contents = sum(
                bool(_ITEM_SECTION_RE.match(line)) for line in lines
            ) >= 3 and any(
                "CONTENTS" in line.upper() or "INDEX" == line.upper()
                for line in lines[:8]
            )
            match = re.fullmatch(r"(\d{1,3})\.?", last_line) or re.search(
                r"(?:\||\s)(\d{1,3})\.?\s*$", last_line
            )
            labels[logical_page] = (
                "Contents"
                if is_contents and re.fullmatch(r"\d{1,3}\.?", last_line)
                else match.group(1)
                if match
                else f"HTML page {logical_page}"
            )
    return labels


def _section_heading(lines: list[str], index: int) -> tuple[str, bool] | None:
    match = _ITEM_SECTION_RE.match(lines[index])
    if match is None:
        return None

    title = re.sub(r"(?:\s*\|\s*|\s+)\d+\s*$", "", match.group(2)).strip(" .:-|")
    consumed_next_line = False
    if not title and index + 1 < len(lines):
        candidate = lines[index + 1].strip(" .:-|")
        if candidate and len(candidate) <= 180 and not re.fullmatch(r"\d+", candidate):
            title = candidate
            consumed_next_line = True

    return " ".join(
        part for part in (match.group(1), title) if part
    ), consumed_next_line


def _contents_entry_skip_count(lines: list[str], index: int) -> int:
    match = _ITEM_SECTION_RE.match(lines[index])
    if match is None:
        return 0
    if re.search(r"(?:\s*\|\s*|\s+)\d+\s*$", match.group(2)):
        return 1
    if index + 1 < len(lines) and re.fullmatch(r"\d+", lines[index + 1]):
        return 2
    if (
        index + 2 < len(lines)
        and len(lines[index + 1]) <= 180
        and not _ITEM_SECTION_RE.match(lines[index + 1])
        and re.fullmatch(r"\d+", lines[index + 2])
    ):
        return 3
    return 0


def _docling_document(html_path: Path) -> tuple[DoclingDocument, dict[int, str]]:
    parser = _FilingPageParser()
    parser.feed(html_path.read_text(encoding="utf-8"))
    page_labels = _page_labels(parser)
    document = DoclingDocument(name=html_path.stem)
    current_section: str | None = None

    for page_number, raw_parts in enumerate(parser.pages, start=1):
        page_lines = [
            re.sub(r"\s+", " ", line).strip()
            for line in "".join(raw_parts).splitlines()
        ]
        page_lines = [line.strip(" |") for line in page_lines if line.strip(" |")]
        if not page_lines:
            continue

        document.add_page(page_no=page_number, size=Size(width=1, height=1))
        page_text: list[str] = []

        line_index = 0
        while line_index < len(page_lines):
            line = page_lines[line_index]
            contents_skip_count = _contents_entry_skip_count(page_lines, line_index)
            if contents_skip_count:
                line_index += contents_skip_count
                continue
            heading = _section_heading(page_lines, line_index)
            if heading is not None:
                _add_page_text(document, page_number, page_text)
                current_section, consumed_next_line = heading
                document.add_heading(
                    text=current_section,
                    level=2,
                    prov=_provenance(page_number, current_section),
                )
                line_index += 2 if consumed_next_line else 1
            else:
                page_text.append(line)
                line_index += 1
        _add_page_text(document, page_number, page_text)

    return document, page_labels


def build_hybrid_chunker(max_tokens: int = CHUNK_MAX_TOKEN_BOUND) -> HybridChunker:
    return HybridChunker(
        tokenizer=Utf8ByteTokenizer(max_tokens=max_tokens),
        merge_peers=True,
        repeat_table_header=True,
        always_emit_headings=True,
    )


def build_hierarchical_chunker() -> HierarchicalChunker:
    return HierarchicalChunker()


def _filing_metadata(filing: dict[str, Any]) -> dict[str, Any]:
    return {
        key: filing.get(key)
        for key in (
            "ticker",
            "cik",
            "company_name",
            "form",
            "filing_date",
            "report_date",
            "fiscal_year",
            "accession_number",
            "primary_document",
            "source_url",
        )
    }


def chunk_document(
    html_path: Path,
    filing_metadata: dict[str, Any],
    *,
    max_chunks: int | None = None,
    target_chunk_index: int | None = None,
) -> list[ChunkRecord]:
    document, page_labels = _docling_document(html_path)
    chunker = build_hybrid_chunker()
    records: list[ChunkRecord] = []

    for source_chunk_index, chunk in enumerate(chunker.chunk(dl_doc=document)):
        if target_chunk_index is not None and source_chunk_index < target_chunk_index:
            continue
        if target_chunk_index is not None and source_chunk_index > target_chunk_index:
            break
        if max_chunks is not None and len(records) >= max_chunks:
            break
        text = chunker.contextualize(chunk=chunk)
        token_bound = chunker.tokenizer.count_tokens(text)
        if token_bound > CHUNK_MAX_TOKEN_BOUND:
            raise ValueError(
                f"Chunk {len(records)} exceeds the safe input bound: "
                f"{token_bound} > {CHUNK_MAX_TOKEN_BOUND} UTF-8 bytes"
            )
        provenance = [
            entry
            for item in (getattr(chunk.meta, "doc_items", None) or [])
            for entry in (getattr(item, "prov", None) or [])
        ]
        logical_page = provenance[0].page_no if provenance else None
        page = page_labels.get(logical_page) if logical_page is not None else None
        headings = getattr(chunk.meta, "headings", None) or []
        section = " > ".join(str(heading) for heading in headings) or None

        records.append(
            ChunkRecord(
                chunk_index=source_chunk_index,
                text=text,
                page=page,
                section=section,
                token_count=token_bound,
                chunk_metadata={
                    **_filing_metadata(filing_metadata),
                    "raw_text": chunk.text,
                    "docling_meta": chunk.meta.export_json_dict(),
                    "token_bound": "utf8_bytes",
                    "html_page_number": logical_page,
                },
            )
        )
    if max_chunks is None and target_chunk_index is None:
        for table in extract_sec_tables(html_path.read_text(encoding="utf-8")):
            for row in table.rows:
                row_texts = _table_row_chunk_texts(table, row)
                for part_index, text in enumerate(row_texts):
                    records.append(
                        ChunkRecord(
                            chunk_index=len(records),
                            text=text,
                            page=None,
                            section=table.title,
                            token_count=len(text.encode("utf-8")),
                            chunk_metadata={
                                **_filing_metadata(filing_metadata),
                                "chunk_kind": "table_row",
                                "table_index": table.table_index,
                                "table_title": table.title,
                                "row_label": row.label,
                                "table_part": part_index,
                                "table": table.to_dict(),
                            },
                        )
                    )
    return records


def _table_row_chunk_texts(table: ExtractedTable, row: TableRow) -> list[str]:
    title = table.title or f"Table {table.table_index + 1}"
    prefix = [title]
    if table.units:
        prefix.append(f"Units: {table.units}")
    if table.footnotes:
        prefix.extend(table.footnotes)

    result: list[str] = []
    selected_columns: list[str] = []
    selected_values: list[str] = []

    def render(columns: list[str], values: list[str]) -> str:
        header = "| " + " | ".join(["Metric", *columns]) + " |"
        separator = "| " + " | ".join("---" for _ in range(len(columns) + 1)) + " |"
        body = "| " + " | ".join([row.label, *values]) + " |"
        return "\n".join([*prefix, header, separator, body])

    for column, cell in zip(table.columns[1:], row.cells, strict=True):
        trial = render([*selected_columns, column.label], [*selected_values, cell.text])
        if len(trial.encode("utf-8")) > CHUNK_MAX_TOKEN_BOUND and selected_columns:
            result.append(render(selected_columns, selected_values))
            selected_columns = []
            selected_values = []
            trial = render([column.label], [cell.text])
        if len(trial.encode("utf-8")) > CHUNK_MAX_TOKEN_BOUND:
            raise ValueError(
                f"Normalized table row {row.label!r} exceeds the safe chunk bound "
                "even when split into individual columns."
            )
        selected_columns.append(column.label)
        selected_values.append(cell.text)
    if selected_columns:
        result.append(render(selected_columns, selected_values))
    return result


def chunk_document_hierarchical(html_path: Path) -> list[str]:
    document, _page_labels_by_number = _docling_document(html_path)
    return [chunk.text for chunk in build_hierarchical_chunker().chunk(dl_doc=document)]


def iter_all_html_paths() -> Iterator[tuple[str, Path]]:
    for accession, relative_path in load_manifest_html_paths().items():
        path = (DOWNLOADS_DIR / relative_path).resolve()
        if not path.is_relative_to(DOWNLOADS_DIR.resolve()):
            raise ValueError(f"Manifest HTML path escapes {DOWNLOADS_DIR}")
        if not path.is_file():
            raise FileNotFoundError(f"Missing HTML filing: {path}")
        yield accession, path
