---
name: doc-to-context
description: "PDF, HWP, HWPX, Word, PowerPoint, Excel 문서를 AI가 읽을 수 있는 구조화된 Markdown(AI_Context/)으로 변환합니다. 문서 변환, 마크다운으로, AI가 읽을 수 있게, context 만들어, 새 문서 넣었어 같은 요청에 씁니다. Use when asked to convert PDF, HWP, Word, PowerPoint or Excel files to Markdown, or to make documents readable by AI."
---

# doc-to-context

문서를 Markdown으로 바꾸는 도구입니다. 아래 `D2C`는 이 명령을 뜻합니다. macOS와 Linux에서는 `python3`을 쓰고, Python 3.10 이상이 필요합니다.

```
python "${CLAUDE_SKILL_DIR}/scripts/doc_to_context.py"
```

## 순서

1. **환경 검사.** `D2C doctor`를 실행합니다. 이미 있는 엔진, 이 컴퓨터에서 되는 일과 안 되는 일, 권하는 구성(`light` 또는 `full`)과 칠 명령이 나옵니다. 아무것도 바꾸지 않습니다.
2. **추천을 사용자에게 보여 주고 고르게 합니다.** 결과를 그대로 전하고 설치할 것을 사용자가 고르게 합니다. 사용자가 고르기 전에는 아무것도 설치하지 않습니다. GPU가 없으면 GPU 엔진은 추천에서 빠집니다. 없는 것을 있는 것처럼 권하지 않습니다.
3. **고른 것만 설치합니다.** `D2C setup <light | full | hwp-tool marker granite 중 고른 것>`. 사용자가 동의한 뒤에만 `--yes`를 붙입니다. 실패하면 출력의 이유를 그대로 전하고 다른 엔진으로 조용히 바꾸지 않습니다. 지우기는 `D2C setup --remove <엔진>`입니다.
4. **변환.** `D2C convert <파일 또는 폴더...>` (옵션: `-o 폴더`, `--merge`, `--no-images`, `--engine marker|granite`, `--force`, `--json`). 기본 출력은 `AI_Context/`이고, 같은 입력은 다시 변환하지 않습니다. 한 문서에 몇 분 걸릴 수 있으니 백그라운드로 실행하고, 진행 상황은 stderr에 나옵니다. 끝나기 전에 끝났다고 말하지 않습니다.
5. **결과 확인.** 변환이 끝났다고 말하기 전에 다음을 봅니다.
   - `AI_Context/INDEX.md`: 문서별 엔진, 쪽수, 경고.
   - `AI_Context/records/<파일>.json`: 쪽마다 어느 엔진이 읽었는지, 경고.
   - 경고가 있으면 사용자에게 그대로 전합니다. 줄이거나 지우지 않습니다.
   - 중요한 표는 원본과 숫자를 맞춰 봅니다. 맞춰 보지 않았으면 "확인 안 함"이라고 씁니다.
6. **선택: 상태.** `D2C status`는 변환한 문서가 원본과 아직 맞는지 한 줄씩 보여 줍니다(`최신`, `원본이 바뀜` 등).
7. **선택: 정리.** 사용자가 원하면 변환 결과를 깔끔한 문서로 다시 구조화합니다(제목 단계, 표, 목록 정돈). 원문에 없는 내용을 넣지 않고, 원본 변환 파일을 덮어쓰지 않고 새 파일로 둡니다.

## 한계 (사용자에게 숨기지 않습니다)

- 표의 값이 빠질 수 있습니다. granite 없이 읽은 병합 표는 값이 다른 행이나 열에 붙어 나올 수 있습니다. granite로 읽어도 표가 있는 쪽은 쪽 그림에서 읽어 글자가 틀릴 수 있습니다.
- 그림과 차트 안의 글자는 읽지 않습니다. Word의 머리말, 꼬리말, 각주, 텍스트 상자도 읽지 않습니다.

## 종료 코드

0 모두 완료, 1 일부 실패, 2 인자 오류(없는 경로, 지원하지 않는 형식 포함). 1이면 실패한 문서를 이름으로 알리고, 부분 결과를 완성본처럼 넘기지 않습니다.
