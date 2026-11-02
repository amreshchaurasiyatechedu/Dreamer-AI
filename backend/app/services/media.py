import json
import math
import os
import re
import subprocess
import uuid
from pathlib import Path

ALLOWED = {".mp4", ".mov", ".mkv", ".webm", ".avi"}

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "FFmpeg failed")[-2500:])
    return p

def validate_video(filename):
    if Path(filename).suffix.lower() not in ALLOWED:
        raise ValueError("Use MP4, MOV, MKV, WebM or AVI.")


def video_duration(video_path):
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if probe.returncode:
        raise ValueError((probe.stderr or "Could not inspect video duration.")[-1000:])
    try:
        duration = float(probe.stdout.strip())
    except ValueError as error:
        raise ValueError("Could not read the video duration.") from error
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Video duration must be greater than zero.")
    return duration


def prepare_audio(video_path, output_dir, denoise):
    os.makedirs(output_dir, exist_ok=True)
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type", "-of", "json", str(video_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if probe.returncode:
        raise RuntimeError((probe.stderr or "Could not inspect video audio streams")[-2500:])
    stream_types = {
        stream.get("codec_type")
        for stream in json.loads(probe.stdout).get("streams", [])
    }
    if "video" not in stream_types:
        raise ValueError("The uploaded file does not contain a video track.")
    if "audio" not in stream_types:
        raise ValueError("This video has no audio track to transcribe.")

    output = Path(output_dir) / (uuid.uuid4().hex + ".wav")
    try:
        cmd = ["ffmpeg", "-y", "-i", str(video_path), "-vn"]
        if denoise:
            cmd += ["-af", "afftdn=nf=-25"]
        cmd += ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(output)]
        run(cmd)
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError("FFmpeg did not produce a readable audio track.")
        return str(output)
    except Exception:
        output.unlink(missing_ok=True)
        raise


def detect_silence(audio_path, noise_db=-35, minimum_seconds=0.35):
    process = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(audio_path),
            "-af", f"silencedetect=noise={noise_db}dB:d={minimum_seconds}",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=3600,
    )
    if process.returncode:
        raise RuntimeError((process.stderr or "Silence detection failed")[-2500:])
    starts = []
    intervals = []
    for line in process.stderr.splitlines():
        start = re.search(r"silence_start:\s*(-?\d+(?:\.\d+)?)", line)
        if start:
            starts.append(max(0.0, float(start.group(1))))
        end = re.search(r"silence_end:\s*(-?\d+(?:\.\d+)?)", line)
        if end:
            end_time = max(0.0, float(end.group(1)))
            if starts and end_time > starts[0]:
                intervals.append({"start": starts.pop(0), "end": end_time})
    if starts:
        start_time = starts[-1]
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        try:
            end_time = float(probe.stdout.strip())
        except ValueError:
            end_time = start_time
        if end_time > start_time:
            intervals.append({"start": start_time, "end": end_time})
    return intervals
