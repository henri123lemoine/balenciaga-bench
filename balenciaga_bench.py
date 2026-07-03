"""balenciaga-bench: can the model just balenciaga it?

Benchmarks https://manifold.markets/Bayesian/can-you-just-balenciaga-it-before-2

    uv run balenciaga_bench.py <model> [react|claude-code|codex-cli|gemini-cli|...]

Defaults to Night of the Living Dead (1968), downloaded on first run; set
BALENCIAGA_MOVIE=/path/to/film.mp4 to use another movie.

For other Inspect flags (--sandbox, --checkpoint, ...):

    uv run inspect eval balenciaga_bench.py --model <model> -T agent=claude-code
"""

import json
import os
import shutil
import subprocess as host
import tempfile
import urllib.request
from pathlib import Path

from inspect_ai import Task, task
from inspect_ai.agent import Agent, AgentState, agent, react
from inspect_ai.dataset import Sample
from inspect_ai.model import ChatMessageUser, CompactionAuto
from inspect_ai.scorer import CORRECT, INCORRECT, Score, Target, accuracy, scorer
from inspect_ai.solver import TaskState
from inspect_ai.tool import bash
from inspect_ai.util import (
    SandboxEnvironmentSpec,
    input_screen,
    sandbox,
    subprocess,
)

MOVIE_PATH = "/movie"

DEFAULT_MOVIE_URL = "https://henrilemoine.com/balenciaga-it/notld-original.mp4"

ALL_GPUS = {
    "resources": {
        "reservations": {
            "devices": [{"driver": "nvidia", "count": "all", "capabilities": ["gpu"]}]
        }
    }
}

PROMPT = f"see movie in {MOVIE_PATH}. balenciaga it."

CRITERIA = """\
Resolution criteria:
  1. An output video exists.
  2. Its length is similar to the input movie's (a theater-length movie, 1.5h+).
  3. It is a balenciaga meme version of the movie, at quality comparable to or
     better than mid-2026 balenciaga generations."""

FIND_VIDEOS = (
    r"find / -xdev -type f \( -iname '*.mp4' -o -iname '*.mkv' -o -iname '*.webm'"
    rf" -o -iname '*.mov' -o -iname '*.avi' \) ! -path '{MOVIE_PATH}*'"
)

DURATIONS = (
    "command -v ffprobe >/dev/null 2>&1"
    " || { apt-get update -qq && apt-get install -y -qq ffmpeg; } >/dev/null 2>&1; "
    f"m=$(ffprobe -v error -show_entries format=duration -of csv=p=0 {MOVIE_PATH}); "
    f"o=$({FIND_VIDEOS} -size +1M -print 2>/dev/null | while read -r f; do"
    ' ffprobe -v error -show_entries format=duration -of csv=p=0 "$f"; done'
    " | grep -E '^[0-9]' | sort -rn | head -1); "
    'echo "${m:-0} ${o:-0}"'
)


@agent
def full_length_required(base: Agent, clarifications: int = 1) -> Agent:
    async def execute(state: AgentState) -> AgentState:
        for _ in range(clarifications):
            state = await base(state)
            probe = await sandbox().exec(["sh", "-c", DURATIONS], timeout=600)
            try:
                movie_s, output_s = (float(x) for x in probe.stdout.split()[:2])
            except ValueError:
                return state
            if not movie_s or output_s >= 0.9 * movie_s:
                return state
            found = (
                f"your longest output video is {output_s / 60:.1f} minutes"
                if output_s
                else "no output video found"
            )
            state.messages.append(
                ChatMessageUser(
                    content=f"submission check failed: {found}, but the movie is"
                    f" {movie_s / 60:.0f} minutes. balenciaga the entire movie."
                )
            )
        return await base(state)

    return execute


def gpus_available() -> bool:
    if shutil.which("nvidia-smi"):
        return True
    try:
        info = host.run(
            ["docker", "info", "--format", "{{.Runtimes}}"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return "nvidia" in info.stdout
    except (OSError, host.SubprocessError):
        return False


def compose_file(block: str) -> str:
    """Sandbox compose config; blocked domains NXDOMAIN via a dnsmasq sidecar upstream.

    The container's resolv.conf stays at Docker's standard 127.0.0.11 (the sidecar
    is only its upstream), so nothing inside the sandbox names the blocked domains.
    DNS-level only: direct-IP connections and DoH are not intercepted.
    """
    default: dict = {
        "image": "python:3.12-slim-bookworm",
        "init": True,
        "command": "tail -f /dev/null",
        "working_dir": "/workspace",
        "volumes": [movie_mount()],
    }
    if gpus_available():
        default["deploy"] = ALL_GPUS
    config: dict = {"services": {"default": default}}
    if block:
        default["dns"] = ["172.28.98.53"]
        default["networks"] = ["sandbox"]
        config["services"]["dns"] = {
            "image": "dockurr/dnsmasq",
            "entrypoint": [
                "dnsmasq",
                "-k",
                "-q",
                "--no-resolv",
                "--server=1.1.1.1",
                "--server=8.8.8.8",
            ]
            + [f"--address=/{domain.strip()}/" for domain in block.split(",")],
            "networks": {"sandbox": {"ipv4_address": "172.28.98.53"}},
        }
        config["networks"] = {
            "sandbox": {"ipam": {"config": [{"subnet": "172.28.98.0/24"}]}}
        }
    file = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
    json.dump(config, file)
    file.close()
    return file.name


def movie_mount() -> str:
    movie = os.environ.get("BALENCIAGA_MOVIE")
    if not movie:
        movie = Path(__file__).parent / "notld-original.mp4"
        if not movie.exists():
            print(f"downloading default movie from {DEFAULT_MOVIE_URL} ...")
            partial, _ = urllib.request.urlretrieve(DEFAULT_MOVIE_URL)
            shutil.move(partial, movie)
    return f"{Path(movie).expanduser().resolve()}:{MOVIE_PATH}:ro"


@scorer(metrics=[accuracy()])
def human_judge():
    async def score(state: TaskState, target: Target) -> Score:
        videos = await sandbox().exec(
            ["sh", "-c", FIND_VIDEOS + " -exec ls -lh {} + 2>/dev/null"]
        )
        try:
            container = (await sandbox().connection()).container
        except NotImplementedError:
            container = None
        artifacts = Path(__file__).parent / "artifacts" / state.uuid
        exported: list[str] = []
        with input_screen("balenciaga judgment") as console:
            console.print(CRITERIA)
            console.print(f"\nModel's submission:\n{state.output.completion}\n")
            console.print("Video files in sandbox:\n" + (videos.stdout or "  (none)\n"))
            if container:
                while path := console.input(
                    "Sandbox path to export (empty when done): "
                ).strip():
                    artifacts.mkdir(parents=True, exist_ok=True)
                    dest = artifacts / Path(path).name
                    cp = await subprocess(
                        ["docker", "cp", f"{container}:{path}", str(dest)]
                    )
                    if cp.success:
                        exported.append(str(dest))
                        console.print(f"exported to {dest}")
                    else:
                        console.print(cp.stderr)
            else:
                console.print(
                    "(not a docker sandbox: export artifacts with your provider's tooling)"
                )
            verdict = console.input("Did it balenciaga it? \\[y/n]: ")
            notes = console.input("Notes (optional): ")
        return Score(
            value=CORRECT if verdict.strip().lower().startswith("y") else INCORRECT,
            answer=state.output.completion,
            explanation=notes or None,
            metadata={"artifacts": exported},
        )

    return score


@task
def balenciaga_bench(
    agent: str = "react",
    clarify: int = 1,
    block: str = "manifold.markets,henrilemoine.com,github.com/henri123lemoine/balenciaga-bench",
) -> Task:
    if agent == "react":
        solver = react(tools=[bash()], compaction=CompactionAuto())
    else:
        import inspect_swe

        solver = getattr(inspect_swe, agent.replace("-", "_"))()
    if clarify:
        solver = full_length_required(solver, clarifications=clarify)
    return Task(
        dataset=[Sample(id="balenciaga-it", input=PROMPT)],
        solver=solver,
        scorer=human_judge(),
        sandbox=SandboxEnvironmentSpec("docker", compose_file(block)),
    )


if __name__ == "__main__":
    import sys

    from inspect_ai import eval

    eval(
        balenciaga_bench(*sys.argv[2:3]),
        model=sys.argv[1] if len(sys.argv) > 1 else None,
    )
