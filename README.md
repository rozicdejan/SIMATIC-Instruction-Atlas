# Markdown add-on for SIMATIC Instruction Atlas V1

Copy `export_markdown.py` into the existing Atlas root, alongside `app.py`, `review.py`, and `sources.json`. The included `sources.json` is the same source list from V1; use it for a standalone draft export or keep the existing identical file. Merge the supplied `AGENTS.md` into your existing OpenCode project instructions. Do not overwrite your custom rules.

Place the four original PDFs in the existing `manuals/` directory, using names from `sources.json`. Draft mode also accepts `manuals/pdf/`, but the V1 review system requires the originals directly under `manuals/`.

Install the existing requirements, or for standalone draft mode: `python -m pip install pdfplumber pymupdf`.

## Web app (v1.2.0)

Run from this directory:

```text
streamlit run app.py
```

The app reads the four PDFs from `manuals/`; it never downloads or caches
documents from Siemens. The local file is the source of truth. Replacing a PDF
changes its SHA-256 and invalidates draft rows, review state and publication.

- **Instruction explorer** — fuzzy/exact search with CPU, language and edition filters.
- **Batch compatibility check** — paste mnemonics and compare exact matches across editions.
- **CPU migration check** — compare source/target CPUs and list differences with citations.
  For 2025, S7-1500 uses the shared S7-1500/G2 column and is marked `shared=yes`.
- **Source evidence** — highlighted row in the original PDF and a copyable citation.
- **Compare versions** — exact-mnemonic comparison across the four reference editions.
- **Import & 3-pass review** — source import status, extraction audit, page review,
  a **Review readiness** dashboard with issues and next-page navigation, explicit
  **Out of scope** handling for zero-row pages, and a repeatable **Machine audit**
  (two runs, digest comparison, no automatic approval).
- **Manual library** — local file validation (page count and cover date).

Draft data is always labelled `DRAFT`; a verified release is used automatically
once all pages pass the three recorded reviews. Editions can be verified and
published individually, so a fully reviewed 2025 edition can be used while
older editions remain draft. Use **Revalidate local PDFs / clear caches** after
replacing a manual.

## Machine audit

```text
python audit_data.py --full-remote
```

The audit runs twice, compares input digests, reports duplicates, unresolved
cells, coverage gaps and (with `--full-remote`) the SHA-256 of the official
Siemens PDFs. It writes `data/audit_report.json` and never approves pages.

## Streamlit Cloud

If a deployment shows `KeyError: 'review'` immediately after a git push, reboot
the app. This is a Streamlit module-reload race during “Pulling code changes”,
not a data or review error. The server file watcher is disabled in
`.streamlit/config.toml` to reduce this; local auto-reload can be enabled with
`streamlit run app.py --server.fileWatcherType=auto`.

Streamlit Cloud resets the container on reboot. Review state
(`data/review_*.json`) and published CSVs are local files; commit them (for
example with `git add -f`) if the web deployment must keep the reviewed state.

## Commands

- `python export_markdown.py draft` — raw draft Markdown per PDF page, with two native text extractions, detected table geometry and JSON glyph/colour evidence. No guessed CPU assignments. Not for production decisions.
- `python export_markdown.py draft --edition 2025-02 --images` — also saves original page images for review.
- `python export_markdown.py verified` — exports page-level Markdown from Atlas' fully approved CSV release. The existing Atlas review module must validate all four original PDFs, all three recorded reviews per page and CSV fingerprints. Refuses otherwise.

Output: `manuals/markdown/DRAFT/V15...` and `manuals/markdown/VERIFIED/V15...`. Each edition has an INDEX.md and page files. Use `rg` or an agent's search to retrieve only matching pages. The reviewed index covers pages with reviewed rows; original PDFs retain all front matter and non-table content. Draft files include every page. Source PDF page numbers are 1-based physical page numbers, not printed page labels. Table layout extraction is best effort; text order, glyphs, merged cells and colours may require manual verification. No OCR is used. Do not use draft content as authoritative. The verified export faithfully renders stored reviewed rows; correctness of the recorded approvals remains a human engineering responsibility. Previously exported Markdown is a snapshot: after source/review changes, remove stale VERIFIED content from the AI's search scope until a new successful export. The exporter checks release validity at export time, not continuously.

No original PDF or completed instruction Markdown tables are bundled: the original binaries were unavailable in the build environment. The four source links are in `sources.json`. This package is a local conversion tool, not a verified instruction database.
