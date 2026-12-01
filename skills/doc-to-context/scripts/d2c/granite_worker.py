"""granite-docling reader. Runs inside the granite venv, never imported by the CLI.

    python granite_worker.py <pdf> <model_dir> <picture_note> [page,page,...]

One JSON line on stdout per event: {"loaded", "total"}, {"page", "md", "seconds", "peak_gib"}, {"error"}.
Exit 0 only when every requested page was read to its end. If the reader of stdout goes away, the next write fails
and the worker ends by itself.
"""

import gc
import json
import os
import sys
import time

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")

DPI = 144
MAX_SIDE = 2400  # a large drawing page must not outgrow GPU memory
MAX_NEW_TOKENS = 16384

# libraries print to stdout; keep it for the JSON lines only
_out = sys.stdout
sys.stdout = sys.stderr


def say(**event):
    try:
        print(json.dumps(event, ensure_ascii=False), file=_out, flush=True)
    except (OSError, ValueError):
        os._exit(1)  # nobody reads stdout any more: the parent died


def render(page):
    width, height = page.get_size()
    scale = min(DPI / 72, MAX_SIDE / max(width, height))
    return page.render(scale=scale).to_pil().convert("RGB")


def main(pdf_path, model_dir, picture_note, pages=""):
    import pypdfium2
    import torch
    from docling_core.transforms.deserializer.doclang import DocLangDocDeserializer
    from transformers import AutoModelForImageTextToText, AutoProcessor

    try:
        pdf = pypdfium2.PdfDocument(pdf_path)
    except pypdfium2.PdfiumError as e:
        say(error=f"PDF를 열지 못했습니다(암호가 걸렸거나 손상): {e}")
        return 1
    numbers = [int(n) for n in pages.split(",")] if pages else list(range(1, len(pdf) + 1))
    if any(n < 1 or n > len(pdf) for n in numbers):
        say(error=f"쪽 번호가 범위 밖입니다(전체 {len(pdf)}쪽)")
        return 1

    started = time.perf_counter()
    processor = AutoProcessor.from_pretrained(model_dir)
    model = AutoModelForImageTextToText.from_pretrained(model_dir, dtype=torch.bfloat16, device_map="cuda")
    say(loaded=round(time.perf_counter() - started, 1), total=len(numbers))

    for number in numbers:
        t = time.perf_counter()
        image = render(pdf[number - 1])
        messages = [{"role": "user", "content": [{"type": "image", "image": image}, {"type": "text", "text": "<doclang>"}]}]
        inputs = processor.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt"
        ).to(model.device, dtype=torch.bfloat16)
        output = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS, do_sample=False)
        generated = output[0, inputs["input_ids"].shape[1]:]
        if len(generated) >= MAX_NEW_TOKENS:
            say(error=f"{number}쪽: 글이 끝나지 않아 멈췄습니다(되풀이 출력일 수 있음)")
            return 1
        doclang = processor.decode(generated, skip_special_tokens=False).removesuffix(processor.tokenizer.eos_token)
        markdown = DocLangDocDeserializer().deserialize_str(doclang).export_to_markdown(
            image_placeholder=picture_note, include_picture_classification=False
        )
        del inputs, output, generated
        gc.collect()
        torch.cuda.empty_cache()
        say(page=number, seconds=round(time.perf_counter() - t, 1), md=markdown,
            peak_gib=round(torch.cuda.max_memory_reserved() / 2**30, 1))
    return 0


if __name__ == "__main__":
    try:
        code = main(*sys.argv[1:])
    except Exception as e:
        say(error=f"{type(e).__name__}: {e}")
        code = 1
    sys.exit(code)
