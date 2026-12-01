# Changelog

## 3.0.0

- Rebuilt around three engines. Marker reads PDF, granite-docling reads again the PDF pages that contain tables (NVIDIA GPU only), and hwp-tool reads HWP and HWPX. docling is no longer used.
- Added the commands `doctor`, `setup`, `convert`, and `status`. `doctor` shows what the machine can run, and `setup` installs only the engines you choose.
- Works without a GPU. When an engine is missing or GPU memory is short, the result records what was missing and what was done instead.
- New output layout: `INDEX.md`, one `<file.ext>.md` per document, `assets/`, `records/`, and `ALL.md` with `--merge`. Unchanged documents are skipped on the next run.
- Added `config.json` and `DOC_TO_CONTEXT_HOME` for engine locations.
- Breaking: the output layout differs from 2.x. Delete the old `AI_Context/` or convert into another folder.

## 2.x

- Converted every format with docling and read HWP through pyhwpx and python-hwpx.
