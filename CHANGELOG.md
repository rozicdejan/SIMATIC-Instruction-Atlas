# Changelog

## 1.3.0 — 2026-12-07

- Added **Out of scope** pages: zero-row pages can be detected and explicitly
  excluded from the three-pass review. Pages with extracted rows cannot be ignored.
- Coverage and publication now count out-of-scope pages as satisfied, while the
  readiness dashboard reports them separately.
- Added a review-page notice for ignored pages and an `out of scope` page label.
- Added tests for ignored-page coverage, approval refusal and publication.

## 1.2.0 — 2026-12-07

- Added **Review readiness** dashboard: automatic checks for all source pages,
  status counts, issues/audit notes, CSV export and a jump-to-next-unfinished action.
- Added automatic advance to the next unfinished page after the third pass.
- Cached readiness calculation by source/review/audit file fingerprints.
- The DRAFT banner still requires a full 3/3 review and published release; the
  dashboard never approves pages automatically.

## 1.1.0 — 2026-12-07

- Added **Batch compatibility check**: paste mnemonics and get an exact-match
  matrix across selected manual editions, with CPU/language evidence, notes,
  pages and citations.
- Added **source evidence** in the explorer and batch result inspector:
  the selected row is highlighted in the original PDF page and a
  copy-pasteable citation is shown.
- Added `queries.py` with pure, unit-tested helpers for mnemonic parsing,
  batch matching, citations and source geometry.
- Added tests for the new query helpers and CPU glyph encoding.
  Test suite is now 28 tests.
- Fixed UTF-8 mojibake in source files caused by a PowerShell encoding round-trip.
- Fixed the sidebar rendering a Python expression and `DeltaGenerator` docs
  instead of a normal status message.
- Replaced the blank import-status `st.dataframe` with a compact `st.table`.
- Added explicit caching for PDF digests, draft/audit JSON, CSV and review
  state, plus a **Revalidate local PDFs / clear caches** action.
- Switched to `pymupdf` and removed deprecated `use_container_width` usage.
- Added `.gitignore` for local PDFs, generated data, virtualenv and caches.
