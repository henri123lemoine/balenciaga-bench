# balenciaga-bench

[Inspect](https://inspect.aisi.org.uk/) eval for the Manifold market [*can you just balenciaga it? Before 2028*](https://manifold.markets/Bayesian/can-you-just-balenciaga-it-before-2): give the best general-purpose model a theater-length (1.5h+) movie file and the prompt "balenciaga it"; YES if it produces a similar-length balenciaga meme version at quality ≥ mid-2026 generations. Agents that call video models count; explaining what balenciaga-ing means is not allowed.

## Run

It is recommended you download a public-domain, theater-length non-copyrighted input such as [*Night of the Living Dead* (1968)](https://archive.org/details/NightOfTheLivingDeadRemasteredHD1) [96 min], but any internet-downloaded movie works.

E.g.:
```sh
BALENCIAGA_MOVIE=night_of_the_living_dead_1968.mp4 uv run inspect eval balenciaga_bench.py --model <model> -T agent=claude-code
```

Nothing caps the run — no message/token/time limits are set, API errors retry indefinitely with backoff, bash has no timeout, and context-window fill is handled by compaction. For long runs: tmux, monitor with `inspect view`, add `--checkpoint --retry-on-error=3` to resume crashes via `inspect eval-retry logs/<file>.eval`.

Scoring is human: when the agent stops, before sandbox teardown, the console lists video files found in the sandbox, `docker cp`s out any you name into `artifacts/` (gitignored), and asks y/n + notes — recorded in the `.eval` log.

The agent is root in its container with internet access, and any GPUs on the host are exposed to it automatically. The sandbox substrate itself is a per-run choice (`--sandbox`), e.g. AISI's [inspect-k8s-sandbox](https://k8s-sandbox.aisi.org.uk/) at cluster scale.

## Share

`scripts/upload-public.py` uploads submissions to the `balenciaga-bench` R2 bucket, remuxing with `+faststart` for instant seeking, and prints shareable `henrilemoine.com/balenciaga-it/<name>.mp4` links. See the script docstrings for more detail.
