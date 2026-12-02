# doc-to-context

[한국어](README.md)

Converts PDF, Office, and Hangul (HWP) documents into Markdown that an AI can read.

- For each document it writes one Markdown file and one conversion record (JSON) into an `AI_Context/` folder.
- It runs on a laptop without a GPU. On a machine with an NVIDIA GPU, granite-docling reads again only the PDF pages that contain a table.
- If an engine is missing or memory is short and the quality drops, the output file and `INDEX.md` say so. The tool never lowers quality silently.
- It checks your computer first and installs only the engines you choose.

## Supported files and engines

| File | Engine that reads it |
|---|---|
| `.pdf` | Marker reads every page. granite-docling reads again only the pages where Marker found a `Table` block. With no tables, granite-docling never starts. |
| `.hwp`, `.hwpx` | hwp-tool (`read`). Hancom Office is not needed. |
| `.docx`, `.pptx`, `.xlsx` | This project turns the file into HTML, a browser (Chrome, Edge, Chromium) prints a PDF, then the PDF path applies. |
| `.doc`, `.ppt`, `.xls` | LibreOffice makes a PDF, then the PDF path applies. |

## What you need

The items below are the requirements the engine makers wrote in their own documents. Conditions added by this project are marked separately.

**Marker** ([README](https://github.com/datalab-to/marker/blob/master/README.md))
- "You'll need python 3.10+ and PyTorch." This project uses `marker-pdf==2.2.0`.
- Marker works on GPU, CPU, or MPS (Apple Silicon). The `fast` mode "runs 100% in-process on CPU/MPS" and needs no external VLM server. This project always runs Marker with `--mode fast`.

**granite-docling** ([model card](https://huggingface.co/ibm-granite/granite-docling-v2-2b))
- The makers' install command is `pip install "transformers>=5.23.0" torch torchvision pillow docling-core`.
- The makers' Transformers example loads the model with `device_map="cuda"`. The makers give no statement about running it on a CPU. This project does not run granite-docling without an NVIDIA GPU.
- The makers state that the checkpoint needs about 6 GB in bfloat16.

**hwp-tool** ([README](https://github.com/hyunsungko/hwp-tool))
- According to the table in its README, `read` does not need Hancom Office for HWP and HWPX.
- This project installs hwp-tool with only `lxml`, `olefile`, and `pillow`.

**What this project itself needs**
- Python 3.10 or newer to run the script. `scripts/` uses only the standard library.
- To install engines with `setup`, you need uv or a Python 3.11 to 3.13. If you have neither, `doctor` and `setup` say so.
- Installing downloads from GitHub, PyPI, download.pytorch.org (PyTorch), and Hugging Face over the internet.
- granite-docling needs an NVIDIA GPU. Just before it starts, at least 14000 MiB of GPU memory must be free, and `setup granite` installs only when the GPU's total memory is 14000 MiB or more.
- Office files (`.docx`, `.pptx`, `.xlsx`) need Chrome, Edge, or Chromium.
- Old formats (`.doc`, `.ppt`, `.xls`) need LibreOffice.

## Install as a Claude Code plugin

With Claude Code 2.1.275 or later, install in one line.

```
/plugin install doc-to-context --marketplace hyunsungko/Skill-MD-Converter
```

You can also run it as two lines.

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

On macOS and Linux, use `python3`. Run all commands below inside the repository folder. The result folder `AI_Context/` is made in the folder you run the command from. To put it elsewhere, add `-o FOLDER` to `convert`.

## First run

1. See what your computer can do.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py doctor
   ```

   `doctor` shows the engines it found, the browser, LibreOffice, the NVIDIA GPU, the free GPU memory, and the free disk space. It recommends a configuration for this computer (`light` or `full`) and prints the command to run. It installs and changes nothing.

2. Run the `setup` command that `doctor` printed, once. For example:

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup light
   ```

   It shows what it will download, the licences, and the disk space, then asks `진행할까요? [y/N]` (proceed?). Add `--yes` to skip the question. Where it cannot ask (not a terminal) and `--yes` is missing, it changes nothing and exits with code 2. If some engines are already installed, `doctor` lists only the missing engine names.

3. Convert one document.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py convert report.pdf
   ```

   One document can take a long time. Progress goes to standard error (stderr), one line at a time.

4. Open `AI_Context/INDEX.md`. It has one line per document with the page count, the engines used, and warnings.

### `setup` names

| Name | What it installs |
|---|---|
| `hwp-tool` | Reading HWP and HWPX (aliases `hwp`, `hwp_tool`) |
| `marker` | Reading PDF and Office files |
| `granite` | Reading again the PDF pages with tables. Needs an NVIDIA GPU |
| `light` | `hwp-tool` + `marker` |
| `full` | `hwp-tool` + `marker` + `granite` |

- `setup` with no name only prints guidance and exits with code 2.
- An engine that is already installed correctly is skipped. An install that stopped half way is resumed.
- Every engine is installed only inside `DOC_TO_CONTEXT_HOME` (see below). Nothing else on the computer is changed.
- `setup --remove NAME...` deletes that engine's folder. Add `--yes` to skip the question. `--remove` accepts only `hwp-tool`, `marker`, and `granite`, not `light` or `full`. It asks first, and it leaves the download cache alone.
- Exit code 0 means done, 1 means the install failed or you declined, and 2 means a wrong name or no way to ask.

## Configuration by machine

| Machine | Engines to install | Tested |
|---|---|---|
| Windows + NVIDIA GPU | `setup full`: Marker, hwp-tool, granite-docling | Tested |
| Windows laptop without a GPU | `setup light`: Marker, hwp-tool. Pages with tables stay with the Marker result, and the result says so. | Tested |
| macOS | `setup light`: Marker, hwp-tool. granite-docling is not run. | Not tested |
| Linux | `setup full` with an NVIDIA GPU, `setup light` without one. Without a GPU it downloads the CPU build of PyTorch. | Not tested |

- "Not tested" means we have not run it. We cannot say it works or that it fails. `doctor` tells you which engines you can use on that machine.
- granite-docling's makers give no statement about running it on a CPU, and this project does not run granite-docling without an NVIDIA GPU. With an NVIDIA GPU that has less than 14000 MiB of memory, `doctor` also recommends `light`.

## Everyday use

```
python skills/doc-to-context/scripts/doc_to_context.py convert docs/a.pdf docs/b.hwpx docs/c.docx
python skills/doc-to-context/scripts/doc_to_context.py convert docs/ --merge
python skills/doc-to-context/scripts/doc_to_context.py status
```

- Given a folder, it finds the supported files inside it, including subfolders. It leaves out Office lock files (names starting with `~$`) and anything inside the output folder. Unsupported files inside a folder are skipped without a message.
- When you convert the same document again, only what changed is read. A document is read again only if its content (sha256), the options, or this project's version changed, or its output is gone. Use `--force` to read everything again.
- `status` prints one line per record in `AI_Context/records/`, saying whether it still matches the source. Use `-o DIR` for another output folder.

```
report.pdf: 최신, 12쪽, 주의 1건
sub/notes.hwpx: 원본이 바뀜(다시 변환 필요), 3쪽
```

(The output is in Korean.) The state is one of `최신` (up to date), `원본 없음` (source missing), `원본이 바뀜(다시 변환 필요)` (source changed, convert again), or `도구 버전이 바뀜(다시 변환 필요)` (tool version changed, convert again). With no records it says there are no converted documents and ends. `status` always exits with code 0.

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
- A file found by scanning a folder keeps its path below that folder. If `convert docs/` finds `docs/sub/a.pdf`, it writes `AI_Context/sub/a.pdf.md`, `AI_Context/records/sub/a.pdf.json`, and `AI_Context/assets/sub/a.pdf/`.
- If you name two files directly in one call and they have the same name (ignoring case), the second one fails with a message saying why. The first and the others are converted. Move one or rename it and convert it separately.
- `INDEX.md` is a table of document, pages, engines, warnings, and a link.
- A document of two or more pages gets `<!-- 쪽 N · engine -->` comments in the body (the Korean word means "page"), and warnings appear at the top as `> 주의:` lines ("note:").
- `records/<file>.json` holds `source`, `sha256`, `version`, `engine_option`, `pages` (page number and the engine that read it), `warnings`, and `output`.
- `ALL.md` exists only when you use `--merge`.
- With `--no-images`, `assets/` is not created.

## Commands and options

There are four commands: `doctor`, `setup`, `convert`, and `status`.

`convert PATH... [options]`

| Option | Meaning | Default |
|---|---|---|
| `-o DIR` | Output folder | `AI_Context` |
| `--merge` | Also join every document in the result folder (including ones not given this time) into one file, `ALL.md`. | off |
| `--no-images` | Do not save pictures. | off |
| `--engine marker` or `--engine granite` | Fix the engine that reads PDF. If the fixed engine cannot run, the run ends with an error and does not switch engines. It does not apply to HWP, which only adds a warning. | automatic (`auto`) |
| `--force` | Convert again even if nothing changed. | off |
| `--json` | Print the result as JSON. | off |

`doctor --json` prints the check result as JSON. For `setup`, see "`setup` names" above.

`--engine granite` reads every page with granite-docling, including pages without tables. `--engine marker` never uses granite-docling, even for pages with tables.

### Exit codes

| Code | `convert` | Other commands |
|---|---|---|
| 0 | Every document was converted or already up to date | Done (`doctor` and `status` always return 0) |
| 1 | Some documents failed | `setup` failed or was declined |
| 2 | Bad argument, bad `config.json`, or no document to convert | `setup`: wrong name, no way to ask, or bad `config.json` |

If a path you named does not exist or has an unsupported type, the run ends with code 2 before converting anything. Ctrl-C ends with code 130.

## config.json and DOC_TO_CONTEXT_HOME

Engines and settings live in one folder. The default is `.doc-to-context` in your home folder. Change it with the environment variable `DOC_TO_CONTEXT_HOME`.

```
<DOC_TO_CONTEXT_HOME>/
  config.json
  engines/
  cache/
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
- A key not listed above, or invalid JSON, ends the run with exit code 2.
- A key you leave out is searched for in the default place under `engines/` and in common install places.

## Limits

- Values can be missing from tables. The table structure may be read while some cells come out empty.
- Marker decides which pages hold a table. A table that Marker does not notice stays with Marker, and a picture such as a screenshot can be taken for a table.
- Charts and text inside pictures are not read. A note saying so follows each picture.
- OCR can misread letters. Check numbers and proper nouns against the original. If a page yields no text at all, a warning is added.
- PDF pages with tables are read by granite-docling from a page picture. Even the plain text outside the table on those pages can contain misread letters.
- If granite-docling is missing or GPU memory is short, pages with tables stay with the Marker result, and values can be missing or misplaced in merged tables. The output file and `INDEX.md` say so.
- Headers, footers, footnotes, and text boxes of Word files (`.docx`) are not read.
- Charts in Office files are not read. PowerPoint charts and SmartArt are not read, and a note marks where a chart was.
- Office pages with tables are read from a page picture when granite-docling is used. Even if the file holds real text, letters can be misread, so check numbers and proper nouns against the original.
- HWP files are read only by hwp-tool's direct reader. Very old HWP 3 files fail.
- HWP automatic numbers and bullets are lost. Header, footer, and footnote text mixes into the body. Both are known limits of hwp-tool 0.1.4.
- If an engine dies, a page never finishes (it reaches `max_new_tokens`), or the page count does not match, the whole document counts as failed. The tool does not write a partial result.

## Troubleshooting

**No engine found**
Run `doctor` to see which engine is missing. Install it with `setup ENGINE_NAME`, or write the path of an engine you already have in `paths` in `config.json`.

**It says the install tool is missing**
`setup` needs uv (https://docs.astral.sh/uv/) or Python 3.11 to 3.13 to make a virtual environment for each engine. Install one and run it again.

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

1. Remove the engines. Choose them with `setup --remove`.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup --remove hwp-tool marker granite
   ```

2. Remove the plugin. Inside Claude Code:

   ```
   /plugin uninstall doc-to-context@doc-to-context
   /plugin marketplace remove doc-to-context
   ```

   From a terminal, the same thing is:

   ```
   claude plugin uninstall doc-to-context@doc-to-context
   claude plugin marketplace remove doc-to-context
   ```

3. To remove everything, delete `DOC_TO_CONTEXT_HOME` (default `~/.doc-to-context`). The engines, the download cache, and `config.json` are all there.
4. If you do not need the results, delete the `AI_Context/` folder.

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
