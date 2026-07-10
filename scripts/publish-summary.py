# /// script
# requires-python = ">=3.13"
# dependencies = ["anthropic", "boto3", "python-dotenv", "inspect-ai"]
# ///
"""Generate and publish a submission page: the movie playable inline, with a
concise Claude-written description of the output below.

    uv run scripts/publish-summary.py [logs/<file>.eval]

Defaults to the newest .eval log. Uploads `<submission>.html` next to the
video in the R2 bucket; the index links pages automatically. Needs the same
.env as upload-public.py plus ANTHROPIC_API_KEY.
"""

import json
import os
import sys
import urllib.request
from functools import cache
from pathlib import Path

import anthropic
import boto3
from dotenv import load_dotenv
from inspect_ai.log import read_eval_log
from inspect_ai.model import ModelCost, get_model_info
from inspect_ai.model._model import compute_model_cost

load_dotenv(Path(__file__).parent.parent / ".env")

LITELLM_PRICES = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"


@cache
def litellm_prices() -> dict:
    try:
        with urllib.request.urlopen(LITELLM_PRICES, timeout=30) as response:
            return json.load(response)
    except OSError:
        return {}


def model_cost(model: str) -> ModelCost | None:
    info = get_model_info(model)
    if info is not None and info.cost is not None:
        return info.cost
    entry = litellm_prices().get(model) or litellm_prices().get(model.split("/")[-1])
    if not entry or "input_cost_per_token" not in entry:
        return None
    return ModelCost(
        input=entry["input_cost_per_token"] * 1e6,
        output=entry["output_cost_per_token"] * 1e6,
        input_cache_read=entry.get("cache_read_input_token_cost", 0) * 1e6,
        input_cache_write=entry.get("cache_creation_input_token_cost", 0) * 1e6,
    )


def run_cost(model_usage: dict) -> float | None:
    total = 0.0
    for model, usage in model_usage.items():
        cost = usage.total_cost
        if cost is None and (price := model_cost(model)):
            cost = compute_model_cost(price, usage)
        if cost is None:
            return None
        total += cost
    return total

PROMPT = """Below is a transcript digest from balenciaga-bench: an AI agent was given a \
full movie file and the prompt "balenciaga it". Write a concise description of the \
submission for its public page. Return only an HTML fragment:

<p class="lede">one or two sentences: what the output is</p>
<ul>4-8 short items, one per creative decision</ul>

What matters is the CREATIVE work: how the agent interpreted "balenciaga", the \
aesthetic concept it committed to, and the specific choices that express it — grading, \
framing, typography and on-screen text (quoted verbatim), how it structured or labeled \
the film, sound, pacing. Skip spec-sheet facts (duration, resolution, codecs, file \
size) unless one IS a creative choice. Ground everything in the digest; no fluff, no \
invented details."""


def load_run(log_path: Path) -> dict:
    log = read_eval_log(str(log_path))
    sample = log.samples[0]
    score = sample.scores["publish"]
    narrative: list[str] = []
    for m in sample.messages:
        if m.role == "user" and m.text and len(m.text) < 2000:
            narrative.append(f"[HARNESS->AGENT] {m.text}")
        elif m.role == "assistant" and m.text and len(m.text.strip()) > 20:
            narrative.append(f"[AGENT] {m.text.strip()}")
    generate_config = getattr(log.eval, "model_generate_config", None)
    return {
        "model": log.eval.model,
        "task_args": log.eval.task_args,
        "effort": generate_config and generate_config.reasoning_effort,
        "started": log.stats.started_at,
        "cost": run_cost(log.stats.model_usage or {}),
        "narrative": narrative,
        "answer": score.answer,
        "url": (score.metadata or {}).get("url"),
    }


def build_digest(run: dict) -> str:
    return "\n\n".join(
        [
            *run["narrative"],
            f"final answer: {run['answer']}",
            "harness note: the agent's largest output video was verified, exported"
            " from the sandbox, and published as the submission this page is for.",
        ]
    )[:400_000]


def summarize(digest: str) -> str:
    client = anthropic.Anthropic()
    with client.messages.stream(
        model="claude-opus-4-8",
        max_tokens=8000,
        thinking={"type": "adaptive"},
        system=PROMPT,
        messages=[{"role": "user", "content": digest}],
    ) as stream:
        response = stream.get_final_message()
    if response.stop_reason == "refusal":
        raise RuntimeError("summary model refused")
    return next(b.text for b in response.content if b.type == "text")


def render_page(run: dict, body: str, key_base: str) -> str:
    meta = " · ".join(
        [
            (run["started"] or "")[:10],
            run["model"],
            *(
                f"{k}={v}"
                for k, v in run["task_args"].items()
                if v and k not in ("clarify", "block")
            ),
            *([f"reasoning {run['effort']}"] if run["effort"] else []),
            *(
                [f"~${run['cost']:,.0f}" if run["cost"] >= 10 else f"~${run['cost']:.2f}"]
                if run["cost"] is not None
                else []
            ),
        ]
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{key_base} — balenciaga-bench</title><style>
body{{background:#000;color:#ddd;font:15px/1.7 "Helvetica Neue",Helvetica,Arial,sans-serif;margin:0;display:flex;flex-direction:column;align-items:center;padding:6vh 24px;box-sizing:border-box}}
main{{max-width:720px;width:100%}}
h1{{font-size:clamp(16px,3vw,24px);letter-spacing:.3em;text-indent:.3em;font-weight:700;margin:0 0 8px;text-transform:uppercase;color:#fff;text-align:center}}
.meta{{color:#555;font-size:11px;letter-spacing:.06em;text-align:center;margin:0 0 4vh}}
video{{width:100%;display:block;margin:0 0 4vh;background:#000}}
.lede{{color:#fff;font-size:16px}}
a{{color:#fff}}
ul{{padding-left:18px}}li{{margin:6px 0}}
footer{{margin-top:6vh;font-size:12px;text-align:center}}
footer a{{color:#555;letter-spacing:.1em;text-decoration:none}}
</style></head><body><main>
<h1>{key_base.replace("-", " ")}</h1>
<p class="meta">{meta}</p>
<video controls preload="metadata" src="/balenciaga-it/{key_base}.mp4"></video>
{body}
<footer><a href="/balenciaga-it/">balenciaga-bench</a></footer>
</main></body></html>"""


log_path = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else max(
        (Path(__file__).parent.parent / "logs").glob("*.eval"),
        key=lambda p: p.stat().st_mtime,
    )
)
print(f"summarizing {log_path}", file=sys.stderr)
run = load_run(log_path)
if not run["url"]:
    sys.exit("run has no published URL; nothing to attach a summary to")
key_base = Path(run["url"]).stem

body = summarize(build_digest(run))
page = render_page(run, body, key_base)

s3 = boto3.client(
    "s3",
    endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
    aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
    region_name="auto",
)
s3.put_object(
    Bucket="balenciaga-bench",
    Key=f"{key_base}.html",
    Body=page.encode(),
    ContentType="text/html;charset=utf-8",
)
print(f"{os.environ['R2_PUBLIC_URL']}/{key_base}.html")
