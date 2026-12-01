#!/usr/bin/env python3
"""doc-to-context: PDF, Office and HWP files to Markdown that an AI can read.

    doc_to_context.py doctor [--json]
    doc_to_context.py setup [engine ...] [--yes] [--remove]
    doc_to_context.py convert PATH... [-o DIR] [--merge] [--no-images] [--engine auto|marker|granite] [--force] [--json]
    doc_to_context.py status [-o DIR]

Exit codes: 0 all done, 1 some documents failed, 2 bad arguments or configuration.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from d2c import config, output, pipeline  # noqa: E402

DEFAULT_OUT = "AI_Context"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="doc_to_context.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="이 컴퓨터에서 되는 일과 안 되는 일을 보여 줍니다")
    d.add_argument("--json", action="store_true", help="JSON으로 냅니다")

    s = sub.add_parser("setup", help="고른 엔진만 설치합니다")
    s.add_argument("names", nargs="*", help="light, full, 또는 hwp-tool marker granite 가운데 고른 것")
    s.add_argument("--remove", action="store_true", help="설치한 엔진의 폴더를 지웁니다")
    s.add_argument("--yes", action="store_true", help="묻지 않고 설치합니다")

    c = sub.add_parser("convert", help="문서를 Markdown으로 바꿉니다")
    c.add_argument("paths", nargs="+", type=Path, help="파일 또는 폴더")
    c.add_argument("-o", "--output", type=Path, default=Path(DEFAULT_OUT), help=f"결과 폴더(기본 {DEFAULT_OUT})")
    c.add_argument("--merge", action="store_true", help="모든 문서를 ALL.md 하나로도 묶습니다")
    c.add_argument("--no-images", action="store_true", help="그림 파일을 내보내지 않습니다")
    c.add_argument("--engine", choices=pipeline.ENGINES, default="auto",
                   help="PDF 엔진을 고정합니다. 고른 엔진이 못 돌면 오류로 끝냅니다")
    c.add_argument("--force", action="store_true", help="이미 변환한 문서도 다시 바꿉니다")
    c.add_argument("--json", action="store_true", help="결과를 JSON으로 냅니다")

    t = sub.add_parser("status", help="변환한 문서와 원본이 맞는지 봅니다")
    t.add_argument("-o", "--output", type=Path, default=Path(DEFAULT_OUT))
    return ap


def log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def cmd_convert(cfg: config.Config, args) -> int:
    missing = [p for p in args.paths if not p.exists()]
    unsupported = [p for p in args.paths if p.is_file() and p.suffix.lower() not in pipeline.SUPPORTED]
    if missing or unsupported:
        if missing:
            log("없는 경로입니다: " + ", ".join(map(str, missing)))
        if unsupported:
            log("지원하지 않는 형식입니다: " + ", ".join(map(str, unsupported)))
        return 2
    results = pipeline.convert_all(cfg, args.paths, args.output, args.engine, args.merge, not args.no_images, args.force, log)
    if not results:
        log("변환할 문서가 없습니다(PDF, HWP, HWPX, DOCX, PPTX, XLSX, DOC, PPT, XLS).")
        return 2
    if args.json:
        print(json.dumps([r.__dict__ for r in results], ensure_ascii=False, indent=2))
    else:
        marks = {"done": "변환", "skipped": "건너뜀", "failed": "실패"}
        for r in results:
            print(f"[{marks[r.status]}] {r.name}" + (f" - {r.message}" if r.message else f" ({r.pages}쪽)"))
            for w in r.warnings:
                print(f"    주의: {w}")
        done = sum(r.status == "done" for r in results)
        failed = sum(r.status == "failed" for r in results)
        print(f"\n변환 {done}, 건너뜀 {len(results) - done - failed}, 실패 {failed}. 결과: {args.output}")
    return 1 if any(r.status == "failed" for r in results) else 0


def cmd_status(args) -> int:
    recs = output.records(args.output)
    if not recs:
        print(f"{args.output}에 변환한 문서가 없습니다.")
        return 0
    for r in recs:
        source = Path(r["source"])
        if not source.is_file():
            state = "원본 없음"
        elif output.sha256_file(source) != r["sha256"]:
            state = "원본이 바뀜(다시 변환 필요)"
        elif r["version"] != output.__version__:
            state = "도구 버전이 바뀜(다시 변환 필요)"
        elif not (args.output / r["output"]).is_file():
            state = "결과 파일이 없음(다시 변환 필요)"
        else:
            state = "최신"
        print(f"{r['output'][:-3]}: {state}, {len(r['pages'])}쪽" + (f", 주의 {len(r['warnings'])}건" if r["warnings"] else ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        cfg = config.load()
    except config.ConfigError as e:
        log(str(e))
        return 2
    try:
        if args.command == "doctor":
            from d2c import doctor

            return doctor.run(cfg, args.json)
        if args.command == "setup":
            from d2c import setup_engines

            return setup_engines.run(cfg, args.names, args.yes, remove=args.remove)
        if args.command == "status":
            return cmd_status(args)
        return cmd_convert(cfg, args)
    except KeyboardInterrupt:
        log("중단했습니다.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
