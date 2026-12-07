# Changelog

## 1.6.1 — 2026-12-07

- Fixed the S7-1500 filter for the 2025 edition: it now reads the shared
  S7-1500/G2 source column and labels those rows with `shared=yes`.
- CPU migration check uses the shared column for S7-1500 and skips comparing
  two labels that resolve to the same shared column.
- The explorer shows both `S7-1500` and the shared column when S7-1500 is
  selected, so provenance stays visible.
- Added shared-column regression tests; test suite is now 53 tests.

## 1.6.0 — 2026-12-07

- Added **per-edition verified publication**: each edition gets its own manifest
  and CSV, and the app can show verified and draft editions together.
- Added **Mixed mode** banner and per-edition verified badges/downloads.
- Editing one edition now invalidates only that edition's verified release plus
  the combined release; other verified editions remain usable.
- Full publication also writes per-edition manifests.
- Added per-edition publication tests; test suite is now 51 tests.

## 1.5.0 — 2026-12-07

- Added **CPU migration check**: compare a source and target CPU and list rows
  where one has a positive source marker and the other does not.
- Supports source-only, target-only and both directions, citations, source
  highlighting and CSV export.
- Explicitly keeps restricted markers visible; blank/— is not treated as proof
  of unsupported status.
- Added migration tests; test suite is now 50 tests.

## 1.4.0 — 2026-12-07

- Added a repeatable **machine audit**: runs twice, compares input digests,
  reports duplicates, unresolved cells, coverage gaps and source sizes, and
  writes `data/audit_report.json`.
- Added a **Machine audit** panel to the Import page (no approval; human 3-pass
  review remains mandatory).
- Fixed 2017 LAD/FBD split-body extraction and removed exact duplicate rows.
- Fixed validation so a legitimate `?=` mnemonic is not treated as an
  unresolved cell, and page notes can explain restricted marks.
- 2017 draft rows reduced from 996 to 947 after duplicate removal.
- Audit result: stable twice, 0 errors, 15 warnings; official PDF sizes and
  SHA-256 values match all four local snapshots.
- Added tests for audit helpers and `?=` validation.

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
