---
name: sleepmusic-loudness
description: Measure long-form Sleep Music loudness, judge risk and create requested FFmpeg auditions using loudnorm or linear gain. For sleep-background music across styles. Use the separate SleepCast workflow for spoken narration.
---

# Sleep Music Loudness

## Core Rule

Treat VelaSleep sleepmusic as sleep-background music, not normal music, podcasts, YouTube loudness, study beats, or chill mixes. `lofi` is only one current style under `audio_generation/sleepmusic/`, not the skill boundary.

Do not default to `-16 LUFS`. Use it only when the user explicitly wants a much louder non-sleep target. For sleep-bed auditions, start with:

```text
I=-20
TP=-2.0
LRA=11
```

If the user says it still feels loud or too present, try `I=-22` or `I=-23` before changing other parameters.

## Workflow

1. Use the requested source. When a path is unclear, consult the project index and ask only about unresolved ambiguity. A title containing "Rain" does not establish that a track is an effect.
2. Measure first. Set `--kind mix` only for a known complete track, `--kind stem` for stems, effects or isolated loops, and leave it unknown otherwise. Add `--quiet-edges` for long quiet intros or outros. Report input LUFS, true peak, LRA and media details. A measurement or comparison request ends here.
3. For a processing request, apply the following rules in order. The script evaluates numeric risk and the supplied flags. The operator checks intent, content and missing tracks.
   - **High** if the goal is unclear, tracks may be missing, the input is a stem or effect, readings are incomplete or nonfinite, integrated loudness is ≤ −50 LUFS, or LRA is below 2 LU. Resolve uncertainties and get approval for the measured plan. Never treat isolated effects as full mixes by default.
   - **Low** only for a verified full mix with −50 < LUFS < −35, true peak below −10 dBTP, 6–14 LU LRA, no long quiet edges and a clear case for dynamic processing. Continue automatically only when processing was explicitly requested.
   - **Medium** otherwise, including files near target, unknown mixes, long quiet edges and uncertain processing modes. Explain the proposed treatment and wait for approval.
4. Use `loudnorm` for clearly quiet full mixes. For small changes near target, propose `--gain-db X` with the expected true peak. Linear gain preserves the dynamics and has no LRA target. Use `--confirmed` only for a measured plan the user already approved, including linear gain. No repeat confirmation for the same scope.
5. Preserve the source and prior auditions. Choose a fresh `--output` on a collision. Use `--overwrite` only for an explicitly authorized replacement at a named output path. Default to 44.1 kHz, 192 kbps CBR MP3 with source mono or stereo channels. Use `--output <name>.wav` for a requested WAV.
6. Measure the rendered file, check the actual peak and finish with the “检查信息” block below. If the encoded peak exceeds the limit, flag it for review.

## Risk Examples

`Rain on Petals.wav` around `-38.60 LUFS / -22.12 dBTP / LRA 10.60` is low risk: complete mix, clearly quiet, dynamic loudnorm to `I=-22, TP=-2, LRA=11` is acceptable.

`Forest Light.wav` around `-23.72 LUFS / -7.84 dBTP / LRA 18.00` is medium risk: already near target but with high LRA. Dynamic loudnorm can lift quiet intros and make low-level noise/electric hiss obvious. Stop after measuring and propose linear gain instead.

Rain, bird, ambience, or other effect stems are high risk. Measure them if requested, but do not normalize them to finished-track loudness unless the user explicitly confirms the goal.

## Recommended Commands

Prefer the bundled helper script:

```powershell
python C:\Users\周润泽\.codex\skills\sleepmusic-loudness\scripts\sleepmusic_loudness.py measure "E:\path\to\file.wav"
python C:\Users\周润泽\.codex\skills\sleepmusic-loudness\scripts\sleepmusic_loudness.py render "E:\path\to\file.wav" --kind mix --i -20 --tp -2 --lra 11
# After approval of a measured linear-gain plan
python C:\Users\周润泽\.codex\skills\sleepmusic-loudness\scripts\sleepmusic_loudness.py render "E:\path\to\file.wav" --gain-db 1.5 --tp -2 --confirmed
```

The script looks for `ffmpeg.exe` / `ffprobe.exe` in `PATH` and common local install paths, including `D:\ffmpeg-8.1.1-essentials_build\bin`.

Manual measure:

```powershell
ffmpeg -hide_banner -i "input.wav" -af loudnorm=I=-20:TP=-2:LRA=11:print_format=json -f null -
```

Manual audition render:

```powershell
ffmpeg -hide_banner -n -i "input.wav" -af loudnorm=I=-20:TP=-2:LRA=11:print_format=summary -ar 44100 -c:a libmp3lame -b:a 192k "Music Title-YYYYMMDDHHMM.mp3"
```

## Completion Output

Always provide the user a concise code-block after completing measurement or rendering. Do not use a Markdown table for this project. Include these exact fields when available:

```text
实测文件：
响度优化目标：
综合响度：
True Peak：
LRA：
响度门限：
采样率：
声道：
编码：
码率：
位深（仅 PCM）：
时长：
```

For render tasks, use the newly generated file as `实测文件` and report its measured values, not only FFmpeg's predicted output. If the source and output differ, mention the source file separately before the block.

## Naming

Use the music directory name as the title when the file lives under `audio_generation/sleepmusic/<style>/<Music Title>/`.

Examples:

```text
audio_generation/sleepmusic/lofi/Valley in Silver/Valley in Silver-202606031452.mp3
audio_generation/sleepmusic/ambient/Example Title/Example Title-YYYYMMDDHHMM.mp3
```

Everywhere else derive the title from the filename, including arbitrary task directories. Update the timestamp instead of appending processing details:

```text
Spring Before Sunrise-202606031722.mp3
Valley in Silver-202606031720.mp3
```

When the source file lives in a generic staging folder such as `待处理音频/`, do not use the folder name as the music title. Derive the title from the source filename by stripping a trailing date or timestamp such as `-20260618` or `-202606181824`, then append the new `YYYYMMDDHHMM` timestamp:

```text
待处理音频/Spring Before Sunrise-20260618.wav
-> 待处理音频/Spring Before Sunrise-YYYYMMDDHHMM.mp3
```

Do not generate names like:

```text
*_production.mp3
*_loudnorm_I-20_TP-2_LRA-11_44k.mp3
```

## Current VelaSleep Calibration

Known 2026-06-03 reference measurements from the current `lofi` style:

```text
Valley in Silver-202606031452.wav
Input:  -47.40 LUFS / -26.84 dBTP / LRA 15.90
Render with I=-20, TP=-2, LRA=11: about -21.7 LUFS / -2.0 dBTP / LRA 11.7
User feedback: good direction, still slightly loud.
Render with I=-22, TP=-2, LRA=11 as Valley in Silver-202606031720.wav: about -23.67 LUFS / -2.91 dBTP / LRA 11.70

Spring Before Sunrise-202606031446.wav
Input:  -38.16 LUFS / -17.32 dBTP / LRA 19.70
Render with I=-22, TP=-2, LRA=11, -ar 44100 as Spring Before Sunrise-202606031722.wav: about -23.07 LUFS / -2.00 dBTP / LRA 15.70

Spring Before Sunrise-20260618.wav in 待处理音频/
Input:  -38.13 LUFS / -17.32 dBTP / LRA 19.70
Render with I=-22, TP=-2, LRA=11, -ar 44100 as Spring Before Sunrise-202606181824.wav: about -23.06 LUFS / -2.00 dBTP / LRA 15.00
```

Use `I=-20, TP=-2, LRA=11` as an initial audition baseline when there is no feedback. If it feels too present, use the more conservative `I=-22, TP=-2, LRA=11` baseline.
