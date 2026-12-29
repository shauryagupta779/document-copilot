# Data

Local data artifacts for development live here.

- `downloads/` holds raw source files fetched from SEC EDGAR, grouped by year.
- `markdown/` holds Docling-converted Markdown exports with the same year layout and manifest.
- Downloaded and converted payloads are gitignored because the corpus can get large.
- Fetch a sample corpus with `uv run data/download.py`.
- Convert HTML filings with `cd backend && uv run python ../data/convert_to_markdown.py`.
- Load Markdown and filing metadata into `source_documents` with `uv run python -m ingest.load_source_documents` from `backend/`.
