#!/usr/bin/env python
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


COMMON_BINS = [
    Path(r"D:\ffmpeg-8.1.1-essentials_build\bin"),
    Path(r"C:\ffmpeg\ffmpeg-8.1.1-essentials_build\bin"),
]


def find_exe(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for folder in COMMON_BINS:
        candidate = folder / name
        if candidate.exists():
            return str(candidate)
    raise SystemExit(f"{name} not found. Install FFmpeg or add its bin directory to PATH.")


def run(cmd):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print(proc.stdout)
        raise SystemExit(proc.returncode)
    return proc.stdout


def parse_loudnorm(output: str):
    match = re.search(r"\{\s*\"input_i\".*?\}", output, re.S)
    if not match:
        raise SystemExit("Could not find loudnorm JSON in FFmpeg output.")
    return json.loads(match.group(0))


def probe(path: Path):
    ffprobe = find_exe("ffprobe.exe")
    output = run([
        ffprobe,
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "format=duration,size,bit_rate:stream=codec_name,sample_rate,channels,bits_per_sample,bit_rate",
        "-of", "json",
        str(path),
    ])
    return json.loads(output)


def measure(path: Path, i: float, tp: float, lra: float):
    ffmpeg = find_exe("ffmpeg.exe")
    output = run([
        ffmpeg,
        "-hide_banner",
        "-i", str(path),
        "-af", f"loudnorm=I={i}:TP={tp}:LRA={lra}:print_format=json",
        "-f", "null",
        "-",
    ])
    return parse_loudnorm(output)


def assess_risk(loud, kind="unknown", *, quiet_edges=False):
    """Only a known, clearly quiet full mix qualifies for unattended processing."""
    try:
        i, tp, lra = (float(loud[k]) for k in ("input_i", "input_tp", "input_lra"))
    except (KeyError, ValueError, TypeError):
        return "high"
    if not all(math.isfinite(x) for x in (i, tp, lra)):
        return "high"
    if kind == "stem" or i <= -50 or lra < 2:
        return "high"
    if kind == "mix" and not quiet_edges and i < -35 and tp < -10 and 6 <= lra <= 14:
        return "low"
    return "medium"


def output_name(path: Path, timestamp: str | None = None):
    parts = path.parent.parts
    if len(parts) >= 4 and tuple(p.lower() for p in parts[-4:-2]) == ("audio_generation", "sleepmusic"):
        title = path.parent.name
    else:
        title = strip_timestamp(path.stem)
    stamp = timestamp or datetime.now().strftime("%Y%m%d%H%M")
    return path.with_name(f"{title}-{stamp}.mp3")


def strip_timestamp(stem: str):
    return re.sub(r"-\d{8}(\d{4})?$", "", stem)


def format_duration(seconds: float):
    total = int(round(seconds))
    minutes = total // 60
    secs = total % 60
    return f"{minutes}:{secs:02d}"


def render(path: Path, i: float, tp: float, lra: float, sample_rate: int,
           output: Path | None, timestamp: str | None, overwrite: bool, *,
           kind="unknown", confirmed=False, gain_db=None, quiet_edges=False):
    out = output or output_name(path, timestamp)
    if out.resolve() == path.resolve() or (out.exists() and out.samefile(path)):
        raise SystemExit("Choose a different output path to preserve the source.")
    if out.is_symlink() or (overwrite and output is None):
        raise SystemExit("Overwrite requires an explicit, non-linked --output path.")
    if out.exists() and not overwrite:
        raise SystemExit(f"Output already exists: {out}. Choose a new --output.")
    if gain_db is not None and not math.isfinite(gain_db):
        raise SystemExit("--gain-db must be finite.")
    if not math.isfinite(tp) or not -9 <= tp <= 0:
        raise SystemExit("--tp must be between -9 and 0 dBTP.")
    if gain_db is not None or not confirmed:
        source = measure(path, i, tp, lra)
        risk = assess_risk(source, kind, quiet_edges=quiet_edges)
        if not confirmed and (risk != "low" or gain_db is not None):
            print_report(path, probe(path), source, "仅测量")
            raise SystemExit(f"Risk: {risk}. No output written. Confirm the measured plan before --confirmed.")
    if gain_db is None:
        audio_filter = f"loudnorm=I={i}:TP={tp}:LRA={lra}:print_format=summary"
    else:
        peak = float(source["input_tp"]) + gain_db
        if not math.isfinite(peak) or peak > tp:
            raise SystemExit(f"Predicted peak {peak:.2f} dBTP exceeds the limit or is unavailable. Check gain.")
        audio_filter = f"volume={gain_db}dB"
    ffmpeg = find_exe("ffmpeg.exe")
    encoder_args = []
    if out.suffix.lower() == ".mp3":
        if probe(path)["streams"][0]["channels"] > 2:
            raise SystemExit("MP3 supports mono or stereo. Use a WAV output to preserve these channels.")
        encoder_args = ["-c:a", "libmp3lame", "-b:a", "192k"]
    run([
        ffmpeg,
        "-hide_banner",
        "-y" if overwrite else "-n",
        "-i", str(path),
        "-map", "0:a:0",
        "-af", audio_filter,
        "-ar", str(sample_rate),
        *encoder_args,
        str(out),
    ])
    return out


def print_report(path: Path, info, loud, target: str, *, predictions=True):
    fmt = info.get("format", {})
    stream = (info.get("streams") or [{}])[0]
    duration = float(fmt.get("duration", 0) or 0)
    channels = stream.get("channels")
    channel_text = "Stereo" if str(channels) == "2" else str(channels)
    bits = stream.get("bits_per_sample")
    codec = stream.get("codec_name", "unknown")
    bitrate = int(stream.get("bit_rate") or 0)
    bitrate_text = f"{bitrate / 1000:g} kbps" if bitrate else "未知"
    print(f"file: {path}")
    print(f"duration: {duration / 60:.2f} min")
    print(f"codec: {stream.get('codec_name')}")
    print(f"sample_rate: {stream.get('sample_rate')}")
    print(f"channels: {stream.get('channels')}")
    if codec.startswith("pcm_"):
        print(f"bits_per_sample: {bits}")
    print(f"bit_rate: {bitrate_text}")
    print(f"input_i: {loud['input_i']} LUFS")
    print(f"input_tp: {loud['input_tp']} dBTP")
    print(f"input_lra: {loud['input_lra']} LU")
    print(f"input_thresh: {loud['input_thresh']} LUFS")
    if predictions:
        print(f"predicted_output_i: {loud.get('output_i')} LUFS")
        print(f"predicted_output_tp: {loud.get('output_tp')} dBTP")
        print(f"predicted_output_lra: {loud.get('output_lra')} LU")
        print(f"target_offset: {loud.get('target_offset')} LU")
    print()
    print("检查信息")
    print("```text")
    print(f"实测文件：{path.name}")
    print(f"响度优化目标：{target}")
    print(f"综合响度：{loud['input_i']} LUFS")
    print(f"True Peak：{loud['input_tp']} dBTP")
    print(f"LRA：{loud['input_lra']} LU")
    print(f"响度门限：{loud['input_thresh']} LUFS")
    print(f"采样率：{stream.get('sample_rate')} Hz")
    print(f"声道：{channel_text}")
    print(f"编码：{codec}")
    print(f"码率：{bitrate_text}")
    if codec.startswith("pcm_") and bits:
        print(f"位深：{bits}-bit PCM")
    print(f"时长：{format_duration(duration)}")
    print("```")


def main():
    parser = argparse.ArgumentParser(description="Measure and render VelaSleep sleepmusic loudness auditions.")
    sub = parser.add_subparsers(dest="command", required=True)

    measure_p = sub.add_parser("measure")
    measure_p.add_argument("file")
    measure_p.add_argument("--i", type=float, default=-20)
    measure_p.add_argument("--tp", type=float, default=-2)
    measure_p.add_argument("--lra", type=float, default=11)

    render_p = sub.add_parser("render")
    render_p.add_argument("file")
    render_p.add_argument("--i", type=float)
    render_p.add_argument("--tp", type=float, default=-2)
    render_p.add_argument("--lra", type=float)
    render_p.add_argument("--sample-rate", type=int, default=44100)
    render_p.add_argument("--output")
    render_p.add_argument("--timestamp", help="Override output timestamp in YYYYMMDDHHMM format.")
    render_p.add_argument("--overwrite", action="store_true", help="Replace a specifically approved --output.")
    render_p.add_argument("--gain-db", type=float, help="Linear gain instead of dynamic loudnorm.")
    render_p.add_argument("--confirmed", action="store_true", help="User approved this measured processing plan.")
    for cmd in (measure_p, render_p):
        cmd.add_argument("--kind", choices=("mix", "stem", "unknown"), default="unknown",
                         help="Use mix only for a verified complete music track.")
        cmd.add_argument("--quiet-edges", action="store_true", help="Known long quiet intro or outro.")

    args = parser.parse_args()
    path = Path(args.file).absolute()
    if not path.is_file():
        raise SystemExit(f"File not found: {path}")

    if args.command == "measure":
        target = f"I={args.i:g}, TP={args.tp:g}, LRA={args.lra:g}"
        loud = measure(path, args.i, args.tp, args.lra)
        print("risk:", assess_risk(loud, args.kind, quiet_edges=args.quiet_edges))
        print_report(path, probe(path), loud, target)
        return

    if args.timestamp and not re.fullmatch(r"\d{12}", args.timestamp):
        parser.error("--timestamp must use YYYYMMDDHHMM format.")
    if args.gain_db is not None and (args.i is not None or args.lra is not None):
        parser.error("Use --gain-db alone or with a --tp ceiling. --i and --lra apply to loudnorm.")
    i = args.i if args.i is not None else -20
    lra = args.lra if args.lra is not None else 11
    out = render(path, i, args.tp, lra, args.sample_rate, Path(args.output).absolute() if args.output else None,
                 args.timestamp, args.overwrite, kind=args.kind, confirmed=args.confirmed,
                 gain_db=args.gain_db, quiet_edges=args.quiet_edges)
    print(f"created: {out}")
    loud = measure(out, i, args.tp, lra)
    if args.gain_db is None:
        target = f"I={i:g}, TP={args.tp:g}, LRA={lra:g}, -ar {args.sample_rate}"
    else:
        target = f"线性增益 {args.gain_db:+g} dB, TP ≤ {args.tp:g} dBTP, -ar {args.sample_rate}"
    print_report(out, probe(out), loud, target, predictions=False)
    if float(loud["input_tp"]) > args.tp:
        print("Warning: measured output exceeds the requested true peak. Review before delivery.", file=sys.stderr)


if __name__ == "__main__":
    main()
