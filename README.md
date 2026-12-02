# doc-to-context

[English](README.en.md)

PDF, Office, 한글(HWP) 문서를 AI가 읽기 쉬운 Markdown으로 바꿉니다.

- 문서 한 개마다 Markdown 한 개와 변환 기록(JSON) 한 개를 `AI_Context/` 폴더에 만듭니다.
- GPU가 없는 노트북에서도 돌아갑니다. NVIDIA GPU가 있으면 표가 있는 PDF 페이지만 granite-docling이 한 번 더 읽습니다.
- 엔진이 없거나 메모리가 모자라서 품질이 낮아지면 결과 파일과 `INDEX.md`에 그 사실을 적습니다. 말없이 낮추지 않습니다.
- 먼저 내 컴퓨터를 점검하고, 사용자가 고른 엔진만 설치합니다.

## 지원 파일과 엔진

| 파일 | 읽는 엔진 |
|---|---|
| `.pdf` | Marker가 모든 페이지를 읽습니다. Marker가 `Table` 블록을 찾은 페이지만 granite-docling이 다시 읽습니다. 표가 없으면 granite-docling은 시작하지 않습니다. |
| `.hwp`, `.hwpx` | hwp-tool (`read`). 한컴오피스가 필요 없습니다. |
| `.docx`, `.pptx`, `.xlsx` | 이 프로젝트가 파일을 HTML로 바꾸고, 브라우저(Chrome, Edge, Chromium)로 PDF를 만든 뒤 PDF와 같습니다. |
| `.doc`, `.ppt`, `.xls` | LibreOffice로 PDF를 만든 뒤 PDF와 같습니다. |

## 필요한 것

아래는 각 엔진 제작사가 문서에 적은 요구 사항입니다. 이 프로젝트가 덧붙인 조건은 따로 표시했습니다.

**Marker** ([README](https://github.com/datalab-to/marker/blob/master/README.md))
- "You'll need python 3.10+ and PyTorch." 이 프로젝트는 `marker-pdf==2.2.0`을 씁니다.
- Marker는 GPU, CPU, MPS(Apple Silicon)에서 돕니다. `fast` 모드는 "runs 100% in-process on CPU/MPS"이고 외부 VLM 서버가 필요 없습니다. 이 프로젝트는 항상 `--mode fast`로 Marker를 실행합니다.

**granite-docling** ([모델 카드](https://huggingface.co/ibm-granite/granite-docling-v2-2b))
- 제작사의 설치 명령은 `pip install "transformers>=5.23.0" torch torchvision pillow docling-core`입니다.
- 제작사의 Transformers 예제는 모델을 `device_map="cuda"`로 올립니다. 제작사는 CPU에서 돌린다는 말을 적지 않았습니다. 이 프로젝트는 NVIDIA GPU가 없으면 granite-docling을 돌리지 않습니다.
- 제작사는 체크포인트가 bfloat16에서 약 6 GB라고 적었습니다.

**hwp-tool** ([README](https://github.com/hyunsungko/hwp-tool))
- README의 표에 따르면 `read`로 HWP와 HWPX를 읽을 때 한컴오피스가 필요 없습니다.
- 이 프로젝트는 hwp-tool을 `lxml`, `olefile`, `pillow`만 설치해서 씁니다.

**이 프로젝트가 직접 필요로 하는 것**
- 스크립트를 돌리는 Python 3.10 이상. `scripts/`는 표준 라이브러리만 씁니다.
- `setup`으로 엔진을 설치하려면 uv 또는 Python 3.11~3.13 중 하나가 있어야 합니다. 둘 다 없으면 `doctor`와 `setup`이 그렇게 알려 줍니다.
- 설치할 때 인터넷으로 GitHub, PyPI, download.pytorch.org(PyTorch), Hugging Face에서 받습니다.
- granite-docling은 NVIDIA GPU가 필요합니다. 시작 직전에 GPU 빈 메모리가 14000 MiB 이상이어야 하고, `setup granite`는 GPU 전체 메모리가 14000 MiB 이상일 때만 설치합니다.
- Office 파일(`.docx`, `.pptx`, `.xlsx`)에는 Chrome, Edge, Chromium 중 하나가 있어야 합니다.
- 옛 형식(`.doc`, `.ppt`, `.xls`)에는 LibreOffice가 있어야 합니다.

## Claude Code 플러그인으로 설치

Claude Code 2.1.275 이상에서는 한 줄로 설치합니다.

```
/plugin install doc-to-context --marketplace hyunsungko/Skill-MD-Converter
```

두 줄로 나눠 실행해도 됩니다.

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

macOS와 Linux에서는 `python3`을 씁니다. 아래 명령은 모두 저장소 폴더 안에서 실행합니다. 결과 폴더 `AI_Context/`는 명령을 실행한 폴더에 생기므로, 다른 곳에 두려면 `convert`에 `-o 폴더`를 붙이십시오.

## 처음 실행

1. 내 컴퓨터가 무엇을 할 수 있는지 봅니다.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py doctor
   ```

   `doctor`는 찾은 엔진, 브라우저, LibreOffice, NVIDIA GPU와 남은 GPU 메모리, 남은 디스크를 보여 줍니다. 그리고 이 컴퓨터에 맞는 구성(`light` 또는 `full`)을 권하고, 칠 명령을 그대로 적어 줍니다. 아무것도 설치하거나 바꾸지 않습니다.

2. `doctor`가 적어 준 `setup` 명령을 한 번 실행합니다. 예:

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup light
   ```

   받을 것, 라이선스, 디스크를 보여 주고 `진행할까요? [y/N]`을 묻습니다. 확인 없이 진행하려면 `--yes`를 붙입니다. 질문을 할 수 없는 환경(터미널이 아닌 곳)에서 `--yes`가 없으면 아무것도 바꾸지 않고 종료 코드 2로 끝납니다. 일부 엔진이 이미 있으면 `doctor`는 모자란 엔진 이름만 적어 줍니다.

3. 문서 한 개를 변환합니다.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py convert report.pdf
   ```

   한 문서에 오래 걸릴 수 있습니다. 진행 상황은 표준 오류(stderr)에 한 줄씩 나옵니다.

4. `AI_Context/INDEX.md`를 엽니다. 문서마다 쪽수, 쓴 엔진, 경고가 한 줄씩 있습니다.

### `setup` 이름

| 이름 | 설치되는 것 |
|---|---|
| `hwp-tool` | HWP, HWPX 읽기 (별칭 `hwp`, `hwp_tool`) |
| `marker` | PDF와 Office 읽기 |
| `granite` | 표가 있는 PDF 페이지를 다시 읽기. NVIDIA GPU 필요 |
| `light` | `hwp-tool` + `marker` |
| `full` | `hwp-tool` + `marker` + `granite` |

- 이름 없이 `setup`만 치면 안내만 하고 종료 코드 2로 끝납니다.
- 이미 맞게 설치된 엔진은 건너뜁니다. 하다 만 설치는 이어서 진행합니다.
- 엔진은 모두 `DOC_TO_CONTEXT_HOME`(아래 참고) 안에만 설치됩니다. 컴퓨터의 다른 곳은 바꾸지 않습니다.
- `setup --remove 이름...`은 그 엔진 폴더를 지웁니다. 묻지 않고 지우려면 `--yes`를 붙입니다. `--remove`는 `hwp-tool`, `marker`, `granite`만 받고 `light`, `full`은 받지 않습니다. 지우기 전에 확인을 묻고, 내려받기 캐시는 그대로 둡니다.
- 종료 코드는 0이면 끝남, 1이면 설치가 실패했거나 사용자가 취소함, 2이면 이름이 틀렸거나 물어볼 수 없음입니다.

## 컴퓨터별 구성

| 컴퓨터 | 설치할 엔진 | 시험 여부 |
|---|---|---|
| Windows + NVIDIA GPU | `setup full`: Marker, hwp-tool, granite-docling | 시험함 |
| Windows 노트북, GPU 없음 | `setup light`: Marker, hwp-tool. 표가 있는 페이지도 Marker 결과로 남고, 결과에 그렇게 적힙니다. | 시험함 |
| macOS | `setup light`: Marker, hwp-tool. granite-docling은 돌리지 않습니다. | 시험 안 함 |
| Linux | NVIDIA GPU가 있으면 `setup full`, 없으면 `setup light`. GPU가 없으면 CPU용 PyTorch를 받습니다. | 시험 안 함 |

- "시험 안 함"은 우리가 돌려 보지 않았다는 뜻입니다. 된다고도 안 된다고도 말할 수 없습니다. `doctor`가 그 컴퓨터에서 쓸 수 있는 엔진을 알려 줍니다.
- granite-docling 제작사는 CPU에서 돌린다는 말을 적지 않았고, 이 프로젝트도 NVIDIA GPU가 없으면 granite-docling을 돌리지 않습니다. GPU 메모리가 14000 MiB보다 적은 NVIDIA GPU에서도 `doctor`는 `light`를 권합니다.

## 평소에 쓰기

```
python skills/doc-to-context/scripts/doc_to_context.py convert docs/a.pdf docs/b.hwpx docs/c.docx
python skills/doc-to-context/scripts/doc_to_context.py convert docs/ --merge
python skills/doc-to-context/scripts/doc_to_context.py status
```

- 폴더를 주면 그 안의 지원하는 파일을 하위 폴더까지 찾습니다. Office 잠금 파일(`~$`로 시작)과 출력 폴더 안의 파일은 뺍니다. 폴더 안의 지원하지 않는 파일은 말없이 건너뜁니다.
- 같은 문서를 다시 변환하면 바뀐 것만 읽습니다. 원본 내용(sha256), 옵션, 이 프로젝트의 버전 중 하나가 바뀌었거나 출력이 없어졌을 때만 다시 읽습니다. 모두 다시 읽으려면 `--force`를 씁니다.
- `status`는 `AI_Context/records/`의 기록마다 원본과 맞는지 한 줄로 보여 줍니다. 다른 출력 폴더는 `-o DIR`로 줍니다.

```
report.pdf: 최신, 12쪽, 주의 1건
sub/notes.hwpx: 원본이 바뀜(다시 변환 필요), 3쪽
```

상태는 `최신`, `원본 없음`, `원본이 바뀜(다시 변환 필요)`, `도구 버전이 바뀜(다시 변환 필요)` 중 하나입니다. 기록이 없으면 "변환한 문서가 없습니다"라고 하고 끝납니다. `status`는 항상 종료 코드 0입니다.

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
- 폴더를 주어 찾은 파일은 그 폴더 아래의 경로를 이름에 남깁니다. `convert docs/`에서 `docs/sub/a.pdf`를 찾았다면 `AI_Context/sub/a.pdf.md`, `AI_Context/records/sub/a.pdf.json`, `AI_Context/assets/sub/a.pdf/`가 생깁니다.
- 한 번에 파일을 직접 둘 이상 주었는데 이름이 같으면(대소문자 무시) 두 번째 파일은 이유를 적고 실패로 처리합니다. 첫 번째와 나머지는 변환합니다. 하나를 옮기거나 이름을 바꿔 따로 변환하십시오.
- `INDEX.md`는 문서, 쪽수, 엔진, 경고, 링크를 표로 보여 줍니다.
- 문서가 두 쪽 이상이면 본문에 `<!-- 쪽 N · 엔진 -->` 주석이 붙고, 경고는 본문 맨 위에 `> 주의:` 줄로 붙습니다.
- `records/<파일>.json`에는 `source`, `sha256`, `version`, `engine_option`, `pages`(쪽 번호와 읽은 엔진), `warnings`, `output`이 들어 있습니다.
- `ALL.md`는 `--merge`를 썼을 때만 생깁니다.
- `--no-images`를 쓰면 `assets/`를 만들지 않습니다.

## 명령과 옵션

명령은 `doctor`, `setup`, `convert`, `status` 네 개입니다.

`convert PATH... [옵션]`

| 옵션 | 뜻 | 기본값 |
|---|---|---|
| `-o DIR` | 출력 폴더 | `AI_Context` |
| `--merge` | 결과 폴더에 있는 모든 문서를(이번에 넘기지 않은 것도) `ALL.md` 한 파일로도 묶습니다. | 끔 |
| `--no-images` | 그림을 저장하지 않습니다. | 끔 |
| `--engine marker` 또는 `--engine granite` | PDF를 읽을 엔진을 고정합니다. 고정한 엔진이 돌 수 없으면 오류로 끝나고 다른 엔진으로 바꾸지 않습니다. HWP에는 적용되지 않고 경고만 남습니다. | 자동(`auto`) |
| `--force` | 바뀐 것이 없어도 다시 변환합니다. | 끔 |
| `--json` | 결과를 JSON으로 출력합니다. | 끔 |

`doctor --json`은 점검 결과를 JSON으로 출력합니다. `setup`은 위 "`setup` 이름"을 보십시오.

`--engine granite`는 표가 없는 페이지를 포함해 모든 페이지를 granite-docling으로 읽습니다. `--engine marker`는 표가 있어도 granite-docling을 쓰지 않습니다.

### 종료 코드

| 코드 | `convert` | 그 밖의 명령 |
|---|---|---|
| 0 | 모든 문서를 변환했거나 이미 변환되어 있음 | 끝남(`doctor`, `status`는 항상 0) |
| 1 | 일부 문서가 실패함 | `setup`이 실패했거나 취소됨 |
| 2 | 인자 오류, `config.json` 오류, 변환할 문서가 없음 | `setup`의 이름 오류, 물어볼 수 없음, `config.json` 오류 |

명시한 경로가 없거나 지원하지 않는 형식이면 아무것도 변환하기 전에 종료 코드 2로 끝납니다. Ctrl-C로 멈추면 종료 코드 130입니다.

## config.json과 DOC_TO_CONTEXT_HOME

엔진과 설정은 한 폴더에 모읍니다. 기본 위치는 사용자 홈 폴더 아래 `.doc-to-context`입니다. 환경 변수 `DOC_TO_CONTEXT_HOME`으로 바꿉니다.

```
<DOC_TO_CONTEXT_HOME>/
  config.json
  engines/
  cache/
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
- 위에 없는 키를 쓰거나 JSON이 틀리면 종료 코드 2로 끝납니다.
- 적지 않은 키는 `engines/` 아래 기본 위치와 흔한 설치 위치에서 찾습니다.

## 한계

- 표의 값이 빠질 수 있습니다. 표 구조는 읽어도 칸의 값이 비는 경우가 있습니다.
- 표가 있는 쪽은 Marker가 찾습니다. Marker가 찾지 못한 표는 granite로 가지 않고 Marker 결과로 남습니다. 화면 캡처 같은 그림을 표로 보는 일도 있습니다.
- 그래프와 그림 속 글자는 읽지 않습니다. 그림 뒤에 그 사실을 적은 표시가 붙습니다.
- OCR이 글자를 잘못 읽을 수 있습니다. 숫자와 고유명사는 원본과 맞춰 보십시오. 글이 하나도 읽히지 않은 쪽이 있으면 경고가 붙습니다.
- 표가 있는 PDF 페이지는 granite-docling이 페이지 그림에서 읽습니다. 그래서 표 밖의 일반 글자에도 잘못 읽은 글자가 섞일 수 있습니다.
- granite-docling이 없거나 GPU 메모리가 모자라면 표가 있는 페이지는 Marker 결과로 남고, 병합된 표에서 값이 빠지거나 자리가 바뀔 수 있습니다. 이 사실은 결과 파일과 `INDEX.md`에 적힙니다.
- Word(`.docx`)의 머리말, 꼬리말, 각주, 텍스트 상자는 읽지 않습니다.
- Office 문서의 차트는 읽지 않습니다. 파워포인트의 차트와 SmartArt는 읽지 않고, 차트가 있던 자리에 표시를 남깁니다.
- 표가 있는 Office 페이지는 granite-docling이 쓰일 때 페이지 그림에서 읽습니다. 파일에 진짜 글자가 들어 있어도 글자를 잘못 읽을 수 있으니, 숫자와 고유명사는 원본과 맞춰 보십시오.
- HWP는 hwp-tool의 직접 읽기만 씁니다. 아주 오래된 HWP 3 파일은 읽지 못하고 실패합니다.
- HWP의 자동 번호와 글머리표는 사라집니다. 머리말, 꼬리말, 각주의 글이 본문에 섞입니다. 둘 다 hwp-tool 0.1.4의 알려진 한계입니다.
- 엔진이 죽거나, 한 페이지가 끝나지 않거나(`max_new_tokens`에 도달), 쪽수가 맞지 않으면 그 문서는 일부만 만들지 않고 실패로 처리합니다.

## 문제 해결

**엔진을 찾지 못했습니다**
`doctor`를 실행해서 어떤 엔진이 없는지 봅니다. `setup 엔진이름`으로 설치하거나, `config.json`의 `paths`에 이미 있는 엔진의 경로를 적습니다.

**설치 도구가 없다고 나옵니다**
`setup`은 uv(https://docs.astral.sh/uv/) 또는 Python 3.11~3.13이 있어야 엔진용 가상환경을 만듭니다. 하나를 설치한 뒤 다시 실행하십시오.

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

1. 엔진을 지웁니다. 지울 엔진을 `setup --remove`로 고릅니다.

   ```
   python skills/doc-to-context/scripts/doc_to_context.py setup --remove hwp-tool marker granite
   ```

2. 플러그인을 지웁니다. Claude Code 안에서는 이렇게 합니다.

   ```
   /plugin uninstall doc-to-context@doc-to-context
   /plugin marketplace remove doc-to-context
   ```

   터미널에서는 같은 일을 이렇게 합니다.

   ```
   claude plugin uninstall doc-to-context@doc-to-context
   claude plugin marketplace remove doc-to-context
   ```

3. 폴더 전체를 지우려면 `DOC_TO_CONTEXT_HOME`(기본 `~/.doc-to-context`)를 지웁니다. 엔진, 내려받기 캐시, `config.json`이 모두 여기에 있습니다.
4. 변환 결과가 필요 없으면 `AI_Context/` 폴더를 지웁니다.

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
