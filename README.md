# doc-to-context

[English](README.en.md)

PDF, Office, 한글(HWP) 문서를 AI가 읽기 쉬운 Markdown으로 바꿉니다.

- 문서 한 개마다 Markdown 한 개와 변환 기록(JSON) 한 개를 `AI_Context/` 폴더에 만듭니다.
- GPU가 없는 노트북에서도 돌아갑니다. NVIDIA GPU가 있으면 표가 있는 PDF 페이지만 granite-docling이 한 번 더 읽습니다.
- 엔진이 없거나 메모리가 모자라서 품질이 낮아지면 결과 파일과 `INDEX.md`에 그 사실을 적습니다. 말없이 낮추지 않습니다.

## 지원 파일과 엔진

| 파일 | 읽는 엔진 |
|---|---|
| `.pdf` | Marker가 모든 페이지를 읽습니다. Marker가 `Table` 블록을 찾은 페이지만 granite-docling이 다시 읽습니다. 표가 없으면 granite-docling은 시작하지 않습니다. |
| `.hwp`, `.hwpx` | hwp-tool (`read`). 한컴오피스가 필요 없습니다. |
| `.docx`, `.pptx`, `.xlsx` | 브라우저(Chrome, Edge, Chromium)로 PDF를 만든 뒤 PDF와 같습니다. |
| `.doc`, `.ppt`, `.xls` | LibreOffice로 PDF를 만든 뒤 PDF와 같습니다. |

## 필요한 것

아래는 각 엔진 제작사가 문서에 적은 요구 사항입니다. 이 프로젝트가 덧붙인 조건은 따로 표시했습니다.

**Marker** ([README](https://github.com/datalab-to/marker/blob/master/README.md))
- "You'll need python 3.10+ and PyTorch." 이 프로젝트는 `marker-pdf==2.2.0`을 씁니다.
- Marker는 GPU, CPU, MPS(Apple Silicon)에서 돕니다. `fast` 모드는 "runs 100% in-process on CPU/MPS"이고 외부 VLM 서버가 필요 없습니다. 이 프로젝트는 항상 `--mode fast`로 Marker를 실행합니다.

**granite-docling** ([모델 카드](https://huggingface.co/ibm-granite/granite-docling-v2-2b))
- 제작사의 설치 명령은 `pip install "transformers>=5.23.0" torch torchvision pillow docling-core`입니다.
- 제작사의 Transformers 예제는 모델을 `device_map="cuda"`로 올립니다. 이 프로젝트는 NVIDIA GPU에서만 granite-docling을 씁니다.
- 제작사는 체크포인트가 bfloat16에서 약 6 GB라고 적었습니다.

**hwp-tool** ([README](https://github.com/hyunsungko/hwp-tool))
- README의 표에 따르면 `read`로 HWP와 HWPX를 읽을 때 한컴오피스가 필요 없습니다.

**이 프로젝트가 직접 필요로 하는 것**
- Python 3.10 이상. `scripts/`는 표준 라이브러리만 씁니다.
- Office 파일(`.docx`, `.pptx`, `.xlsx`)에는 Chrome, Edge, Chromium 중 하나가 있어야 합니다.
- 옛 형식(`.doc`, `.ppt`, `.xls`)에는 LibreOffice가 있어야 합니다.

## Claude Code 플러그인으로 설치

Claude Code에서 차례로 실행합니다.

```
/plugin marketplace add hyunsungko/Skill-MD-Converter
/plugin install doc-to-context@doc-to-context
```

설치 뒤에 Claude에게 "이 폴더의 문서를 변환해 줘"라고 말하면 skill이 아래 명령을 실행합니다. 엔진은 따로 설치합니다. "처음 실행"을 따르십시오.

## 손으로 설치

```
git clone https://github.com/hyunsungko/Skill-MD-Converter.git
cd Skill-MD-Converter
python skills/doc-to-context/scripts/doc_to_context.py doctor
```

macOS와 Linux에서는 `python3`을 씁니다. 아래 명령은 모두 저장소 폴더 안에서 실행합니다.

## 처음 실행

1. 내 컴퓨터가 무엇을 할 수 있는지 봅니다.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py doctor
   ```

   `doctor`는 찾은 엔진, 브라우저, LibreOffice, NVIDIA GPU와 남은 GPU 메모리를 보여 줍니다.

2. PDF를 읽을 Marker를 설치합니다.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup marker
   ```

   설치 전에 확인을 받습니다. 확인 없이 진행하려면 `--yes`를 붙입니다.

3. 필요하면 나머지 엔진을 설치합니다.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup hwp-tool
   python skills/doc-to-context/scripts/doc_to_context.py setup granite
   ```

   `granite`는 NVIDIA GPU가 있을 때만 설치합니다.

4. 문서 한 개를 변환합니다.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py convert report.pdf
   ```

5. `AI_Context/INDEX.md`를 엽니다. 문서마다 쪽수, 쓴 엔진, 경고가 한 줄씩 있습니다.

## 컴퓨터별 구성

| 컴퓨터 | 설치할 엔진 | 시험 여부 |
|---|---|---|
| Windows + NVIDIA GPU | Marker, hwp-tool, granite-docling | 시험함 |
| GPU 없는 노트북 | Marker, hwp-tool. granite-docling은 설치하지 않습니다. 표가 있는 페이지도 Marker 결과로 남고, 결과에 그렇게 적힙니다. | 시험 안 함 |
| macOS | Marker, hwp-tool. granite-docling은 쓰지 않습니다. | 시험 안 함 |
| Linux | NVIDIA GPU가 있으면 첫 줄과 같고, 없으면 노트북과 같습니다. | 시험 안 함 |

"시험 안 함"은 우리가 돌려 보지 않았다는 뜻입니다. 된다고도 안 된다고도 말할 수 없습니다. `doctor`가 그 컴퓨터에서 쓸 수 있는 엔진을 알려 줍니다.

## 평소에 쓰기

```
python skills/doc-to-context/scripts/doc_to_context.py convert docs/a.pdf docs/b.hwpx docs/c.docx
python skills/doc-to-context/scripts/doc_to_context.py convert docs/a.pdf docs/b.hwpx --merge
python skills/doc-to-context/scripts/doc_to_context.py status
```

같은 문서를 다시 변환하면 바뀐 것만 읽습니다. 원본 내용(sha256), 옵션, 이 프로젝트의 버전 중 하나가 바뀌었거나 출력이 없어졌을 때만 다시 읽습니다. 모두 다시 읽으려면 `--force`를 씁니다. `status`는 변환한 문서의 상태를 보여 줍니다.

## 출력 모양

`convert report.pdf notes.hwpx --merge`를 실행하면 이런 폴더가 생깁니다. 파일 이름은 예시입니다.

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

- 파일 이름에 확장자를 남깁니다. `a.pdf`와 `a.docx`가 서로 덮어쓰지 않습니다.
- `INDEX.md`는 문서, 쪽수, 엔진, 경고, 링크를 표로 보여 줍니다.
- `records/<파일>.json`에는 `source`, `sha256`, `version`, `engine_option`, `pages`(쪽 번호와 읽은 엔진), `warnings`, `output`이 들어 있습니다.
- `ALL.md`는 `--merge`를 썼을 때만 생깁니다.
- `--no-images`를 쓰면 `assets/`를 만들지 않습니다.

## 명령과 옵션

명령은 `doctor`, `setup`, `convert`, `status` 네 개입니다.

`convert PATH... [옵션]`

| 옵션 | 뜻 | 기본값 |
|---|---|---|
| `-o DIR` | 출력 폴더 | `AI_Context` |
| `--merge` | 모든 문서를 `ALL.md` 한 파일로도 묶습니다. | 끔 |
| `--no-images` | 그림을 저장하지 않습니다. | 끔 |
| `--engine marker` 또는 `--engine granite` | PDF를 읽을 엔진을 고정합니다. 고정한 엔진이 돌 수 없으면 오류로 끝나고 다른 엔진으로 바꾸지 않습니다. | 자동 |
| `--force` | 바뀐 것이 없어도 다시 변환합니다. | 끔 |
| `--json` | 결과를 JSON으로 출력합니다. | 끔 |

`doctor --json`은 점검 결과를 JSON으로 출력합니다. `setup 엔진이름`은 그 엔진을 설치하고, `--yes`로 확인을 건너뜁니다.

종료 코드는 0이면 모두 성공, 1이면 일부 실패, 2이면 인자 오류입니다.

## config.json과 DOC_TO_CONTEXT_HOME

엔진과 설정은 한 폴더에 모읍니다. 기본 위치는 사용자 홈 폴더 아래 `.doc-to-context`입니다. 환경 변수 `DOC_TO_CONTEXT_HOME`으로 바꿉니다.

```
<DOC_TO_CONTEXT_HOME>/
  config.json
  engines/
```

이미 설치된 엔진을 쓰려면 `config.json`에 경로를 적습니다. 아래 경로는 예시입니다.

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

- `marker`는 `marker_single` 실행 파일입니다.
- `granite`는 `.venv`와 `model`이 들어 있는 폴더입니다.
- `hwp_tool`은 `hwp_tool.py`입니다.
- 위에 없는 키를 쓰면 오류가 납니다.
- 적지 않은 키는 `engines/` 아래 기본 위치와 흔한 설치 위치에서 찾습니다.

## 한계

- 표의 값이 빠질 수 있습니다. 표 구조는 읽어도 칸의 값이 비는 경우가 있습니다.
- 그래프와 그림 속 글자는 읽지 않습니다.
- OCR이 글자를 잘못 읽을 수 있습니다. 숫자와 고유명사는 원본과 맞춰 보십시오.
- 표가 있는 PDF 페이지는 granite-docling이 페이지 그림에서 읽습니다. 그래서 표 밖의 일반 글자에도 잘못 읽은 글자가 섞일 수 있습니다.
- HWP의 자동 번호는 사라집니다. 머리말, 꼬리말, 각주의 글이 본문에 섞입니다. 둘 다 hwp-tool 0.1.4의 알려진 한계입니다.
- 엔진이 죽거나, 한 페이지가 끝나지 않거나(`max_new_tokens`에 도달), 쪽수가 맞지 않으면 그 문서는 일부만 만들지 않고 실패로 처리합니다.

## 문제 해결

**엔진을 찾지 못했습니다**
`doctor`를 실행해서 어떤 엔진이 없는지 봅니다. `setup 엔진이름`으로 설치하거나, `config.json`의 `paths`에 이미 있는 엔진의 경로를 적습니다.

**GPU 메모리가 모자랍니다**
granite-docling을 시작하기 직전에 남은 GPU 메모리를 확인합니다. 14000 MiB보다 적으면 시작하지 않고 확인한 수치를 알려 줍니다. 자동 모드에서는 표 페이지를 Marker 결과로 남기고 결과에 적습니다. `--engine granite`를 직접 지정했다면 오류로 끝납니다. GPU를 쓰는 다른 프로그램을 닫고 다시 실행하십시오.

**암호가 걸린 PDF**
변환하지 못합니다. 암호를 풀어 저장한 사본으로 다시 시도하십시오.

**깨진 PDF**
그 문서는 실패로 처리됩니다. PDF 뷰어에서 열어 다시 저장한 사본으로 시도하십시오.

**Office 파일에 쓸 브라우저가 없습니다**
Chrome, Edge, Chromium 중 하나를 설치하거나 `config.json`의 `browser`에 경로를 적습니다.

**`.doc`, `.ppt`, `.xls`가 변환되지 않습니다**
옛 형식은 LibreOffice가 필요합니다. 설치하거나 `soffice` 경로를 적습니다. 아니면 파일을 `.docx`, `.pptx`, `.xlsx`로 저장해서 변환합니다.

**2.x에서 올라왔습니다**
3.0은 엔진을 docling에서 Marker, granite-docling, hwp-tool로 바꿨습니다. 출력 구조도 달라졌습니다. 2.x가 만든 `AI_Context/`는 지우거나 `-o`로 다른 폴더를 지정하십시오. 2.x용으로 설치한 docling은 이 도구가 더 쓰지 않습니다.

## 지우기

1. Claude Code에서 플러그인을 지웁니다.

   ```
   /plugin uninstall doc-to-context@doc-to-context
   /plugin marketplace remove doc-to-context
   ```

2. 엔진이 있는 폴더(`DOC_TO_CONTEXT_HOME`, 기본 `~/.doc-to-context`)를 지웁니다. `setup`이 설치한 엔진과 `config.json`이 모두 여기에 있습니다.
3. 변환 결과가 필요 없으면 `AI_Context/` 폴더를 지웁니다.

`config.json`으로 다른 곳의 엔진을 가리켰다면 그 엔진은 직접 지웁니다.

## 라이선스

| 대상 | 라이선스 | 비고 |
|---|---|---|
| 이 저장소 | MIT | |
| Marker 코드 | Apache-2.0 | |
| Marker 모델 가중치 | 수정된 OpenRAIL-M | 아래 제한을 읽으십시오. |
| granite-docling | Apache-2.0 | |
| hwp-tool | MIT | |
| pypdfium2 | BSD-3-Clause, Apache-2.0 (PyPI 표기) | |

이 저장소는 위 엔진과 모델을 포함하지 않습니다. `setup`을 실행할 때 사용자의 컴퓨터로 직접 받습니다.

Marker 모델 가중치의 [MODEL_LICENSE](https://raw.githubusercontent.com/datalab-to/marker/master/MODEL_LICENSE)는 아래 경우의 사용을 막습니다.

- 사용자, 사용자의 고용주, 또는 소속 기관의 직전 연도 총매출이 500만 US달러를 넘는 경우. 개인 사용과 연구 목적은 예외입니다.
- 그 주체가 지분이나 부채로 500만 US달러를 넘게 조달한 경우. 개인 사용과 연구 목적은 예외입니다.
- 그 주체가 Marker 제작사(Datalab)의 제품이나 서비스와 경쟁하는 제품이나 서비스를 제공하는 경우. 이 조건에는 예외가 적혀 있지 않습니다.

회사 업무에 쓰려면 이 조건에 해당하는지 직접 확인하십시오. Marker 제작사는 이 범위를 넘는 사용에 대한 별도 라이선스를 제공한다고 적었습니다 ([Marker README](https://github.com/datalab-to/marker/blob/master/README.md)).
