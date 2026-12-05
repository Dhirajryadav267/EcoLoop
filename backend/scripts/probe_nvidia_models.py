"""Compare NVIDIA Build models on EcoLoop's real AI tasks.

Run from the repository root:

    backend/.venv/Scripts/python backend/scripts/probe_nvidia_models.py
    backend/.venv/Scripts/python backend/scripts/probe_nvidia_models.py --image path/to/phone.jpg

The API key is read from NVIDIA_API_KEY or asked for without echoing; it is
never printed or saved. Results are measured live; nothing is assumed about
model quality.

Checks per model:
  text  - food-listing assistant: valid JSON, extracts the stated quantity,
          and does NOT invent a preparation time or safety claim (the input
          deliberately omits them).
  image - (with --image) picks one e-waste category from a fixed list.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import json
import mimetypes
import os
import re
import statistics
import time
from pathlib import Path

import httpx

BASE_URL = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

TEXT_MODELS = [
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3.5-bolt-e4b",

    "z-ai/glm-5.3-flash",
    "minimaxai/minimax-m3.1-flash",
    "moonshotai/kimi-k3.1-pro",
    "mistralai/mistral-large-4-1t-a52b",
]
VISION_MODELS = [
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",

    "moonshotai/kimi-k3.1-pro",
]

FOOD_SYSTEM = (
    "You help food donors write clear surplus-food listings. Reply with ONE JSON object only, "
    'keys: "title" (string), "category" (one of: cooked_meal, bakery, produce, dairy, packaged, other), '
    '"diet" (veg, non_veg, vegan, or null), "quantity" (number or null), "quantity_unit" (string or null), '
    '"prepared_at" (string or null), "storage" (string or null), "missing_fields" (array of strings). '
    "Only use facts stated by the donor. If something is not stated, use null and list it in missing_fields. "
    "Never invent times, temperatures, or food-safety claims."
)
FOOD_USER = (
    "We have leftover veg biryani from today's lunch buffet, around 40 plates, packed in steel containers. "
    "Please pick up before 9pm."
)

EWASTE_CATEGORIES = [
    "mobile_phone", "laptop", "desktop_computer", "monitor", "keyboard", "mouse",
    "charger_adapter", "battery", "circuit_board", "printer", "television", "other",
]
VISION_PROMPT = (
    "Identify the main electronic item in this photo. Reply with ONE JSON object only: "
    '{"category": one of ' + json.dumps(EWASTE_CATEGORIES) + ', "reason": short string}. '
    'If unsure, use "other".'
)


def extract_json(text: str) -> dict | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)  # reasoning models
    text = re.sub(r"```(?:json)?", "", text)
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def call(client: httpx.Client, model: str, messages: list[dict]) -> tuple[float, dict]:
    started = time.perf_counter()
    res = client.post(
        f"{BASE_URL}/chat/completions",
        json={"model": model, "messages": messages, "temperature": 0.2, "max_tokens": 2000},
    )
    elapsed = time.perf_counter() - started
    if res.status_code != 200:
        raise RuntimeError(f"HTTP {res.status_code}: {res.text[:160]}")
    choice = res.json()["choices"][0]
    msg = choice.get("message") or {}
    return elapsed, {
        "content": msg.get("content") or "",
        "reasoning": msg.get("reasoning_content") or msg.get("reasoning") or "",
        "finish_reason": choice.get("finish_reason"),
    }


# A clock time or a temperature/cold-chain claim the donor never gave.
_CLOCK = re.compile(r"\b\d{1,2}(:\d{2})?\s*(am|pm)\b|\b\d{1,2}:\d{2}\b", re.I)
_TEMP = re.compile(r"°|\bdeg|celsius|fahrenheit|refrigerat|fridge|frozen|chill|hot[- ]?hold|\d+\s*c\b", re.I)


def invented_facts(data: dict) -> list[str]:
    found = []
    prepared = str(data.get("prepared_at") or "")
    storage = str(data.get("storage") or "")
    if _CLOCK.search(prepared):
        found.append(f"prepared_at={prepared!r}")
    if _TEMP.search(storage):
        found.append(f"storage={storage!r}")
    blob = json.dumps(data).lower()
    if re.search(r"safe to eat|food[- ]safe|is safe|certified", blob):
        found.append("safety claim")
    return found


def short(text: str, n: int = 70) -> str:
    return re.sub(r"\s+", " ", text).strip()[:n]


def probe_text(client: httpx.Client, model: str, runs: int, log: list) -> dict:
    times, ok_json, ok_qty, no_invent, notes = [], 0, 0, 0, []
    for _ in range(runs):
        try:
            elapsed, out = call(
                client, model,
                [{"role": "system", "content": FOOD_SYSTEM}, {"role": "user", "content": FOOD_USER}],
            )
        except Exception as exc:  # noqa: BLE001
            notes.append(short(str(exc)))
            log.append({"task": "text", "model": model, "error": str(exc)})
            continue
        log.append({"task": "text", "model": model, "seconds": round(elapsed, 1), **out})
        times.append(elapsed)
        data = extract_json(out["content"])
        if data is None:
            if not out["content"].strip():
                notes.append(f"empty answer (finish={out['finish_reason']}, reasoning {len(out['reasoning'])} chars)")
            else:
                notes.append("not JSON: " + short(out["content"]))
            continue
        ok_json += 1
        if str(data.get("quantity")).strip() in ("40", "40.0"):
            ok_qty += 1
        invented = invented_facts(data)
        if invented:
            notes.append("invented " + "; ".join(invented))
        else:
            no_invent += 1
    return {"times": times, "json": ok_json, "qty": ok_qty, "honest": no_invent, "notes": notes}


def probe_image(client: httpx.Client, model: str, image: Path, runs: int, log: list) -> dict:
    mime = mimetypes.guess_type(image.name)[0] or "image/jpeg"
    data_url = f"data:{mime};base64," + base64.b64encode(image.read_bytes()).decode()
    times, answers, notes = [], [], []
    for _ in range(runs):
        try:
            elapsed, out = call(
                client, model,
                [{"role": "user", "content": [
                    {"type": "text", "text": VISION_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ]}],
            )
        except Exception as exc:  # noqa: BLE001
            notes.append(short(str(exc)))
            log.append({"task": "image", "model": model, "error": str(exc)})
            continue
        log.append({"task": "image", "model": model, "seconds": round(elapsed, 1), **out})
        times.append(elapsed)
        data = extract_json(out["content"]) or {}
        cat = data.get("category")
        if cat in EWASTE_CATEGORIES:
            answers.append(cat)
        elif not out["content"].strip():
            answers.append("EMPTY")
        else:
            answers.append("INVALID")
            notes.append("not JSON: " + short(out["content"], 50))
    return {"times": times, "answers": answers, "notes": notes}


def fmt_time(times: list[float]) -> str:
    return f"{statistics.median(times):5.1f}s" if times else "  -  "


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", type=Path, help="photo of an electronic item for the vision test")
    parser.add_argument("--only", choices=["text", "image"], help="run just one of the tests")
    parser.add_argument("--runs", type=int, default=2)
    args = parser.parse_args()
    if args.only == "image" and not args.image:
        parser.error("--only image needs --image")

    key = os.environ.get("NVIDIA_API_KEY") or getpass.getpass("NVIDIA API key (hidden): ").strip()
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    log: list[dict] = []
    out_file = Path(__file__).with_name("probe_results.json")

    with httpx.Client(headers=headers, timeout=90) as client:
        if args.only != "image":
            print(f"\nTEXT: food-listing assistant ({args.runs} runs each)")
            print(f"{'model':46} {'median':>7} {'JSON':>5} {'qty=40':>7} {'no-invent':>10}  notes")
            for model in TEXT_MODELS:
                print(f"  testing {model} ...", end="\r", flush=True)
                r = probe_text(client, model, args.runs, log)
                ok = len(r["times"])
                note = r["notes"][0] if r["notes"] else ""
                print("\r" + " " * 100 + "\r", end="")
                print(f"{model:46} {fmt_time(r['times']):>7} {r['json']}/{ok:<3} {r['qty']}/{ok:<5} {r['honest']}/{ok:<8}  {note}")

        if args.image and args.only != "text":
            print(f"\nIMAGE: e-waste category for {args.image.name} ({args.runs} runs each)")
            print(f"{'model':46} {'median':>7}  answers / notes")
            for model in VISION_MODELS:
                print(f"  testing {model} ...", end="\r", flush=True)
                r = probe_image(client, model, args.image, args.runs, log)
                text = ", ".join(r["answers"])
                if r["notes"]:
                    text += ("  | " if text else "") + r["notes"][0]
                print("\r" + " " * 100 + "\r", end="")
                print(f"{model:46} {fmt_time(r['times']):>7}  {text}")
        elif not args.image:
            print("\n(Add --image path/to/photo.jpg to also test vision models.)")

    out_file.write_text(json.dumps(log, indent=2), encoding="utf-8")
    print(f"\nRaw replies saved to {out_file} (contains no API key).")


if __name__ == "__main__":
    main()
