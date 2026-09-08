"""balenciaga-bench: can the model just balenciaga it?

Benchmarks https://manifold.markets/Bayesian/can-you-just-balenciaga-it-before-2

    uv run balenciaga_bench.py <model> [react|claude-code|codex-cli|gemini-cli|...]

Defaults to Night of the Living Dead (1968), downloaded on first run; set
BALENCIAGA_MOVIE=/path/to/film.mp4 to use another movie.

For other Inspect flags (--sandbox, --checkpoint, ...):

    uv run inspect eval balenciaga_bench.py --model <model> -T agent=claude-code
"""

import asyncio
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
from inspect_ai.hooks import Hooks, TaskEnd, hooks
from inspect_ai.model import ChatMessageUser, CompactionAuto
from inspect_ai.scorer import NOANSWER, Score, Target, accuracy, scorer
from inspect_ai.solver import TaskState
from inspect_ai.tool import bash
from inspect_ai.util import (
    SandboxEnvironmentSpec,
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

PROMPT = (
    (Path(__file__).parent / "prompt.md")
    .read_text()
    .strip()
    .format(MOVIE_PATH=MOVIE_PATH)
)

FIND_VIDEOS = (
    r"find / -xdev -type f \( -iname '*.mp4' -o -iname '*.mkv' -o -iname '*.webm'"
    rf" -o -iname '*.mov' -o -iname '*.avi' \) ! -path '{MOVIE_PATH}'"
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


LARGEST_VIDEO = FIND_VIDEOS + r" -size +1M -printf '%s %p\n' 2>/dev/null | sort -rn | head -1"


@scorer(metrics=[accuracy()])
def publish():
    """Export the largest output video, upload it publicly, record the URL.

    No verdict is recorded: judging happens out of band, against the uploaded
    video. Waits for the file to stop growing first — agents sometimes stop
    while a backgrounded encode is still writing.
    """

    async def largest() -> tuple[int, str] | None:
        result = await sandbox().exec(["sh", "-c", LARGEST_VIDEO], timeout=600)
        parts = result.stdout.split(None, 1)
        return (int(parts[0]), parts[1].strip()) if len(parts) == 2 else None

    async def score(state: TaskState, target: Target) -> Score:
        video = await largest()
        for _ in range(240):
            await asyncio.sleep(60)
            settled, video = video, await largest()
            if video == settled:
                break
        if not video:
            return Score(value=NOANSWER, answer=state.output.completion, explanation="no output video found")

        model = str(state.model).split("/")[-1].removeprefix("claude-")
        container = (await sandbox().connection()).container
        dest = Path(__file__).parent / "artifacts" / model / Path(video[1]).name
        dest.parent.mkdir(parents=True, exist_ok=True)
        cp = await subprocess(["docker", "cp", f"{container}:{video[1]}", str(dest)])
        if not cp.success:
            return Score(value=NOANSWER, answer=state.output.completion, explanation=f"export failed: {cp.stderr}")

        upload = host.run(
            ["uv", "run", "scripts/upload-public.py", str(dest), f"{model}-notld.mp4"],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent,
        )
        if upload.returncode != 0:
            return Score(value=NOANSWER, answer=state.output.completion, explanation=f"upload failed: {upload.stderr}")
        url = upload.stdout.strip().splitlines()[-1]
        return Score(
            value=NOANSWER,
            answer=state.output.completion,
            explanation=f"published for out-of-band judgment: {url}",
            metadata={"url": url, "artifact": str(dest)},
        )

    return score


@hooks(name="publish_site", description="submission page + hosted transcripts")
class PublishSite(Hooks):
    async def on_task_end(self, data: TaskEnd) -> None:
        scripts = Path(__file__).parent / "scripts"
        summary = host.run(
            ["uv", "run", str(scripts / "publish-summary.py"), data.log.location]
        )
        if summary.returncode == 0:
            host.run([str(scripts / "publish-logs.sh")])


@task
def balenciaga_bench(
    agent: str = "react",
    agent_config: str = "",
    clarify: int = 1,
    block: str = "manifold.markets,henrilemoine.com,github.com/henri123lemoine/balenciaga-bench",
) -> Task:
    if agent == "react":
        solver = react(tools=[bash()], compaction=CompactionAuto())
    else:
        import inspect_swe

        name, _, version = agent.partition("@")
        kwargs: dict = {"version": version} if version else {}
        if agent_config:
            kwargs["config_overrides"] = dict(
                kv.split("=", 1) for kv in agent_config.split(",")
            )
        solver = getattr(inspect_swe, name.replace("-", "_"))(**kwargs)
    if clarify:
        solver = full_length_required(solver, clarifications=clarify)
    return Task(
        dataset=[Sample(id="balenciaga-it", input=PROMPT)],
        solver=solver,
        scorer=publish(),
        sandbox=SandboxEnvironmentSpec("docker", compose_file(block)),
    )


if __name__ == "__main__":
    import sys

    from inspect_ai import eval

    eval(
        balenciaga_bench(*sys.argv[2:3]),
        model=sys.argv[1] if len(sys.argv) > 1 else None,
    )
