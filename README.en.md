# doc-to-context

[한국어](README.md)

Converts PDF, Office, and Hangul (HWP) documents into Markdown that an AI can read.

- For each document it writes one Markdown file and one conversion record (JSON) into an `AI_Context/` folder.
- It runs on a laptop without a GPU. On a machine with an NVIDIA GPU, granite-docling reads again only the PDF pages that contain a table.
- If an engine is missing or memory is short and the quality drops, the output file and `INDEX.md` say so. The tool never lowers quality silently.

## Supported files and engines

| File | Engine that reads it |
|---|---|
| `.pdf` | Marker reads every page. granite-docling reads again only the pages where Marker found a `Table` block. With no tables, granite-docling never starts. |
| `.hwp`, `.hwpx` | hwp-tool (`read`). Hancom Office is not needed. |
| `.docx`, `.pptx`, `.xlsx` | A browser (Chrome, Edge, Chromium) prints a PDF, then the PDF path applies. |
| `.doc`, `.ppt`, `.xls` | LibreOffice makes a PDF, then the PDF path applies. |

## What you need

The items below are the requirements the engine makers wrote in their own documents. Conditions added by this project are marked separately.

**Marker** ([README](https://github.com/datalab-to/marker/blob/master/README.md))
- "You'll need python 3.10+ and PyTorch." This project uses `marker-pdf==2.2.0`.
- Marker works on GPU, CPU, or MPS (Apple Silicon). The `fast` mode "runs 100% in-process on CPU/MPS" and needs no external VLM server. This project always runs Marker with `--mode fast`.

**granite-docling** ([model card](https://huggingface.co/ibm-granite/granite-docling-v2-2b))
- The makers' install command is `pip install "transformers>=5.23.0" torch torchvision pillow docling-core`.
- The makers' Transformers example loads the model with `device_map="cuda"`. This project uses granite-docling only on an NVIDIA GPU.
- The makers state that the checkpoint needs about 6 GB in bfloat16.

**hwp-tool** ([README](https://github.com/hyunsungko/hwp-tool))
- According to the table in its README, `read` does not need Hancom Office for HWP and HWPX.

**What this project itself needs**
- Python 3.10 or newer. `scripts/` uses only the standard library.
- Office files (`.docx`, `.pptx`, `.xlsx`) need Chrome, Edge, or Chromium.
- Old formats (`.doc`, `.ppt`, `.xls`) need LibreOffice.

## Install as a Claude Code plugin

Run these in Claude Code, in order.

```
/plugin marketplace add hyunsungko/Skill-MD-Converter
/plugin install doc-to-context@doc-to-context
```

After that, tell Claude "convert the documents in this folder" and the skill runs the commands below. You install the engines separately. Follow "First run".

## Install by hand

```
git clone https://github.com/hyunsungko/Skill-MD-Converter.git
cd Skill-MD-Converter
python skills/doc-to-context/scripts/doc_to_context.py doctor
```

On macOS and Linux, use `python3`. Run all commands below inside the repository folder.

## First run

1. See what your computer can do.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py doctor
   ```

   `doctor` shows the engines it found, the browser, LibreOffice, the NVIDIA GPU, and the free GPU memory.

2. Install Marker, which reads PDF.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup marker
   ```

   It asks for confirmation before installing. Add `--yes` to skip the question.

3. Install the other engines if you need them.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup hwp-tool
   python skills/doc-to-context/scripts/doc_to_context.py setup granite
   ```

   Install `granite` only on a machine with an NVIDIA GPU.

4. Convert one document.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py convert report.pdf
   ```

5. Open `AI_Context/INDEX.md`. It has one line per document with the page count, the engines used, and warnings.

## Configuration by machine

| Machine | Engines to install | Tested |
|---|---|---|
| Windows + NVIDIA GPU | Marker, hwp-tool, granite-docling | Tested |
| Laptop without a GPU | Marker, hwp-tool. Do not install granite-docling. Pages with tables stay with the Marker result, and the result says so. | Not tested |
| macOS | Marker, hwp-tool. granite-docling is not used. | Not tested |
| Linux | Same as the first row with an NVIDIA GPU, same as the laptop without one. | Not tested |

"Not tested" means we have not run it. We cannot say it works or that it fails. `doctor` tells you which engines you can use on that machine.

## Everyday use

```
python skills/doc-to-context/scripts/doc_to_context.py convert docs/a.pdf docs/b.hwpx docs/c.docx
python skills/doc-to-context/scripts/doc_to_context.py convert docs/a.pdf docs/b.hwpx --merge
python skills/doc-to-context/scripts/doc_to_context.py status
```

When you convert the same document again, only what changed is read. A document is read again only if its content (sha256), the options, or this project's version changed, or its output is gone. Use `--force` to read everything again. `status` shows the state of the converted documents.

## What the output looks like

Running `convert report.pdf notes.hwpx --merge` makes a folder like this. The file names are an example.

```
AI_Context/
  INDEX.md
  ALL.md
  report.pdf.md
  notes.hwpx.md
  assets/
    report.pdf/
      img-001.png
  records/
    report.pdf.json
    notes.hwpx.json
```

- File names keep the extension, so `a.pdf` and `a.docx` never overwrite each other.
- `INDEX.md` is a table of document, pages, engines, warnings, and a link.
- `records/<file>.json` holds `source`, `sha256`, `version`, `engine_option`, `pages` (page number and the engine that read it), `warnings`, and `output`.
- `ALL.md` exists only when you use `--merge`.
- With `--no-images`, `assets/` is not created.

## Commands and options

There are four commands: `doctor`, `setup`, `convert`, and `status`.

`convert PATH... [options]`

| Option | Meaning | Default |
|---|---|---|
| `-o DIR` | Output folder | `AI_Context` |
| `--merge` | Also join all documents into one file, `ALL.md`. | off |
| `--no-images` | Do not save pictures. | off |
| `--engine marker` or `--engine granite` | Fix the engine that reads PDF. If the fixed engine cannot run, the run ends with an error and does not switch engines. | automatic |
| `--force` | Convert again even if nothing changed. | off |
| `--json` | Print the result as JSON. | off |

`doctor --json` prints the check result as JSON. `setup ENGINE_NAME` installs that engine, and `--yes` skips the confirmation.

Exit code 0 means everything finished, 1 means some documents failed, and 2 means a bad argument.

## config.json and DOC_TO_CONTEXT_HOME

Engines and settings live in one folder. The default is `.doc-to-context` in your home folder. Change it with the environment variable `DOC_TO_CONTEXT_HOME`.

```
<DOC_TO_CONTEXT_HOME>/
  config.json
  engines/
```

To use an engine that is already installed, write its path in `config.json`. The paths below are examples.

```json
{
  "paths": {
    "marker": "C:/tools/marker-venv/Scripts/marker_single.exe",
    "granite": "C:/tools/granite",
    "hwp_tool": "C:/tools/hwp-tool/hwp_tool.py",
    "browser": "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "soffice": "C:/Program Files/LibreOffice/program/soffice.exe"
  }
}
```

- `marker` is the `marker_single` executable.
- `granite` is the folder that holds `.venv` and `model`.
- `hwp_tool` is `hwp_tool.py`.
- A key not listed above causes an error.
- A key you leave out is searched for in the default place under `engines/` and in common install places.

## Limits

- Values can be missing from tables. The table structure may be read while some cells come out empty.
- Charts and text inside pictures are not read.
- OCR can misread letters. Check numbers and proper nouns against the original.
- PDF pages with tables are read by granite-docling from a page picture. Even the plain text outside the table on those pages can contain misread letters.
- HWP automatic numbers are lost. Header, footer, and footnote text mixes into the body. Both are known limits of hwp-tool 0.1.4.
- If an engine dies, a page never finishes (it reaches `max_new_tokens`), or the page count does not match, the whole document counts as failed. The tool does not write a partial result.

## Troubleshooting

**No engine found**
Run `doctor` to see which engine is missing. Install it with `setup ENGINE_NAME`, or write the path of an engine you already have in `paths` in `config.json`.

**GPU memory is short**
Just before granite-docling starts, the tool checks the free GPU memory. If it is below 14000 MiB, granite-docling does not start and the message shows the numbers it found. In automatic mode, table pages stay with the Marker result and the result says so. If you set `--engine granite` yourself, the run ends with an error. Close other programs that use the GPU and run again.

**Encrypted PDF**
It cannot be converted. Remove the password, save a copy, and try again.

**Corrupt PDF**
That document is counted as failed. Open it in a PDF viewer, save it again, and try the copy.

**No browser for Office files**
Install Chrome, Edge, or Chromium, or write its path as `browser` in `config.json`.

**Old `.doc`, `.ppt`, `.xls` files are not converted**
Old formats need LibreOffice. Install it or write the `soffice` path. Or save the file as `.docx`, `.pptx`, or `.xlsx` and convert that.

**Upgrading from 2.x**
Version 3.0 replaces docling with Marker, granite-docling, and hwp-tool. The output layout also changed. Delete the `AI_Context/` that 2.x made, or choose another folder with `-o`. This tool no longer uses the docling that 2.x needed.

## Uninstall

1. Remove the plugin in Claude Code.

   ```
   /plugin uninstall doc-to-context@doc-to-context
   /plugin marketplace remove doc-to-context
   ```

2. Delete the folder that holds the engines (`DOC_TO_CONTEXT_HOME`, default `~/.doc-to-context`). The engines that `setup` installed and `config.json` are all there.
3. If you do not need the results, delete the `AI_Context/` folder.

If `config.json` points at an engine somewhere else, remove that engine yourself.

## Licences

| What | Licence | Note |
|---|---|---|
| This repository | MIT | |
| Marker code | Apache-2.0 | |
| Marker model weights | Modified OpenRAIL-M | Read the limits below. |
| granite-docling | Apache-2.0 | |
| hwp-tool | MIT | |
| pypdfium2 | BSD-3-Clause, Apache-2.0 (as listed on PyPI) | |

This repository does not include the engines or models above. `setup` downloads them to your computer when you run it.

The [MODEL_LICENSE](https://raw.githubusercontent.com/datalab-to/marker/master/MODEL_LICENSE) of the Marker model weights forbids use in the cases below.

- You, your employer, or the entity you are affiliated with generated more than US$5,000,000 in gross revenue in the prior year. Personal use and research use are exceptions.
- That party raised more than US$5,000,000 in equity or debt funding in total. Personal use and research use are exceptions.
- That party provides a product or service that competes with a product or service of the Marker maker (Datalab). The license states no exception for this case.

If you use the tool for company work, check yourself whether these conditions apply. The Marker makers state that they offer separate licences for use beyond this range ([Marker README](https://github.com/datalab-to/marker/blob/master/README.md)).
