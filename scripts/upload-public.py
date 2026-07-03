# /// script
# requires-python = ">=3.13"
# dependencies = ["boto3", "python-dotenv"]
# ///
"""Upload submissions to the public R2 bucket and print shareable URLs.

    uv run scripts/upload-public.py artifacts/<run-name>

Keys are <parent-dir-name>/<filename>. Needs R2_ACCOUNT_ID, R2_ACCESS_KEY_ID,
R2_SECRET_ACCESS_KEY, R2_PUBLIC_URL in .env.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

import boto3
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

s3 = boto3.client(
    "s3",
    endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
    aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
    region_name="auto",
)

files = [
    file
    for arg in sys.argv[1:]
    for file in (sorted(Path(arg).glob("*.mp4")) if Path(arg).is_dir() else [Path(arg)])
]

def browser_safe_args(file: Path) -> list[str]:
    """Copy streams browsers can decode; re-encode anything else (model runs emit arbitrary codecs)."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,pix_fmt", "-of", "json", file],
        capture_output=True,
        check=True,
    )
    streams = {s["codec_type"]: s for s in json.loads(probe.stdout)["streams"]}
    video, audio = streams.get("video", {}), streams.get("audio")
    video_ok = video.get("codec_name") == "h264" and video.get("pix_fmt") == "yuv420p"
    audio_ok = audio is None or audio.get("codec_name") in ("aac", "mp3")
    return (["-c:v", "copy"] if video_ok else ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18"]) + (
        ["-c:a", "copy"] if audio_ok else ["-c:a", "aac"]
    )


for file in files:
    key = f"{file.resolve().parent.name}/{file.name}"
    print(f"uploading {file} -> {key}", file=sys.stderr)
    with tempfile.TemporaryDirectory() as tmp:
        faststart = Path(tmp) / file.name
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", file, *browser_safe_args(file), "-movflags", "+faststart", faststart],
            check=True,
        )
        s3.upload_file(str(faststart), "balenciaga-bench", key, ExtraArgs={"ContentType": "video/mp4"})
    print(f"{os.environ['R2_PUBLIC_URL']}/{quote(key)}")
