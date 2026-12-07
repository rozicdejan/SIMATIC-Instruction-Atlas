# Siemens PLC instruction verification rules

Before generating SCL, determine the target CPU family, exact CPU model if relevant, TIA Portal version, firmware and safety/technology CPU status. Ask for missing information when it affects compatibility.

1. Search `manuals/markdown/VERIFIED/<edition>/INDEX.md` or use a text search (e.g. `rg -in 'Program_Alarm' manuals/markdown/VERIFIED`). Open only matching page files, not entire manuals.
2. Select the applicable edition. The four reference editions are not a complete release history. A manual baseline is not an instruction's minimum version.
3. Read the matching row, language cell, CPU column, restrictions and page notes. Confirm shared CPU marks and footnotes against the original PDF; never infer support for every model in a shared column. For a blank marker or missing instruction, distinguish not listed, not covered, and explicitly unsupported.
4. Exact introduction version or minimum firmware requires explicit evidence. Earliest observed support in these four editions is not proof of introduction. Do not equate V15 with V15.1 or infer intermediate releases.
5. Never treat `DRAFT` Markdown, fuzzy matches, unverified data, or model knowledge as confirmed compatibility. If the reviewed source is unavailable, state that and consult the original manual or target-version Siemens online help.
6. Cite edition, PDF page, CPU, programming language and restrictions in the answer. Preserve Siemens instruction spelling. Check the target instruction documentation for signatures and parameters; comparison tables alone are insufficient. Compile in the target TIA version before production use.
7. On changed manuals or CSVs, rerun Atlas validation and export; do not rely on stale Markdown. `3/3 REVIEWED` denotes recorded review approvals, not a guarantee of correctness or independent Siemens validation.
