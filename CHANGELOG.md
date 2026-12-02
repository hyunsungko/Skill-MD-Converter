# Changelog

## 3.0.1

- hwp-tool 0.1.5: HWP and HWPX keep automatic list numbers and bullets. Header and footer text is marked apart from the body, and footnotes become Markdown footnotes. The warning and the README limit about these are removed.
- README names download.pytorch.org among the install download sources.

## 3.0.0

- Rebuilt around three engines. Marker reads PDF, granite-docling reads again the PDF pages that contain tables (NVIDIA GPU only), and hwp-tool reads HWP and HWPX. docling is no longer used.
- Added the commands `doctor`, `setup`, `convert`, and `status`. `doctor` shows what the machine can run and prints the `setup` command to run. `setup` installs only the engines you choose (`hwp-tool`, `marker`, `granite`, or `light` and `full`), asks before installing, and removes engines with `--remove`. `status` shows whether each converted document still matches its source.
- Works without a GPU. When an engine is missing or GPU memory is short, the result records what was missing and what was done instead.
- New output layout: `INDEX.md`, one `<file.ext>.md` per document, `assets/`, `records/`, and `ALL.md` with `--merge`. A file found by scanning a folder keeps its path below that folder (`sub/a.pdf.md`). Unchanged documents are skipped on the next run.
- Exit codes: 0 all done, 1 some failed, 2 bad arguments. A named path that is missing or unsupported exits 2 before anything is converted.
- hwp-tool is installed with `lxml`, `olefile`, and `pillow` only.
- Added `config.json` and `DOC_TO_CONTEXT_HOME` for engine locations.
- Known limits: headers, footers, footnotes, and text boxes of Word files and charts in Office files are not read; Office pages with tables are read from a page picture when granite-docling is used.
- Breaking: the output layout differs from 2.x. Delete the old `AI_Context/` or convert into another folder.

## 2.x

- Converted every format with docling and read HWP through pyhwpx and python-hwpx.
