# balenciaga-bench

[Inspect](https://inspect.aisi.org.uk/) eval for the Manifold market [*can you just balenciaga it? Before 2028*](https://manifold.markets/Bayesian/can-you-just-balenciaga-it-before-2): give the best general-purpose model a theater-length (1.5h+) movie file and the prompt "balenciaga it"; YES if it produces a similar-length balenciaga meme version at quality ≥ mid-2026 generations. Agents that call video models count; explaining what balenciaga-ing means is not allowed.

All submissions (and the input movie) at [henrilemoine.com/balenciaga-it](https://henrilemoine.com/balenciaga-it/).

## Run

The input movie defaults to [*Night of the Living Dead* (1968)](https://archive.org/details/NightOfTheLivingDeadRemasteredHD1) [96 min, public domain], downloaded on first run; set `BALENCIAGA_MOVIE=/path/to/film.mp4` to use any other internet-downloaded movie.

E.g.:
```sh
uv run inspect eval balenciaga_bench.py --model <model> -T agent=claude-code
```

`scripts/run-all.sh` runs the standard model × scaffold matrix sequentially (each run ends in interactive scoring).

Nothing caps the run — no message/token/time limits are set, API errors retry indefinitely with backoff, bash has no timeout, and context-window fill is handled by compaction. For long runs: tmux, monitor with `inspect view`, add `--checkpoint --retry-on-error=3` to resume crashes via `inspect eval-retry logs/<file>.eval`.

Runs are fully unattended: when the agent stops, the scorer waits for any still-running background encode to settle, exports the largest output video into `artifacts/` (gitignored), uploads it to [henrilemoine.com/balenciaga-it](https://henrilemoine.com/balenciaga-it/), and records the URL in the `.eval` log. No verdict is recorded — judging happens out of band, against the published video.

The agent is root in its container with internet access, and any GPUs on the host are exposed to it automatically. The sandbox substrate itself is a per-run choice (`--sandbox`), e.g. AISI's [inspect-k8s-sandbox](https://k8s-sandbox.aisi.org.uk/) at cluster scale.

## Share

`scripts/upload-public.py` uploads submissions to the `balenciaga-bench` R2 bucket, remuxing with `+faststart` for instant seeking, and prints shareable `henrilemoine.com/balenciaga-it/<name>.mp4` links. See the script docstrings for more detail.
