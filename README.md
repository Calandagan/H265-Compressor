<div align="center">

<img src="src/h265_compressor/web/static/icon.svg" width="96" alt="">

# H265 Compressor

**Shrink a video library without it showing.**<br>
Re-encodes the picture to 10-bit HEVC (H.265) only when it is worth it<br>
and only if the result is faithful to the original.

![Version 3.2.0](https://img.shields.io/badge/version-3.2.0-3f3f46?style=flat-square&labelColor=18181b)
![Windows](https://img.shields.io/badge/platform-Windows-3f3f46?style=flat-square&labelColor=18181b)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3f3f46?style=flat-square&labelColor=18181b)
![License GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-3f3f46?style=flat-square&labelColor=18181b)

[**Download**](https://github.com/Calandagan/H265-Compressor/releases/latest) ·
[How to use it](#how-to-use-it) ·
[How it treats each file](#how-it-treats-each-file) ·
[What was measured](#what-was-measured) ·
[Development](#development)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/library.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/library-light.png">
  <img src="docs/library.png" alt="The library: every video with its codec, its size and what the program intends to do with it">
</picture>

</div>

## The idea

Compressing a whole library with one fixed setting goes wrong in two ways: quality is lost
in the difficult films, or space is wasted in the easy ones. And compressing again something
that was already compressed only makes it worse.

H265 Compressor decides film by film:

- **It measures before touching.** It tries several settings on samples of the film and
  keeps the one that saves the most without falling below the quality score you asked for.
- **It checks afterwards.** It compares the whole encoded film with the original. If it does
  not reach the score, it is discarded and the original stays as it was.
- **Never a second pass.** What this program, or any other, already compressed is not
  touched again.
- **Only the picture changes.** Audio, subtitles, fonts, chapters, tags, dates and name stay
  identical.
- **It can be undone.** The original goes to the Recycle Bin (or wherever you choose) and
  comes back from the history.

When in doubt, the file is left as it is.

## Download

1. Get `H265Compressor.exe` from the [latest release](https://github.com/Calandagan/H265-Compressor/releases/latest).
   It is a single file; there is nothing to install.
2. Open it. If the computer has no **ffmpeg**, the window offers to download it: press
   *Download ffmpeg* (about 114 MB, once) and it is ready to use.

The executable is not signed, so the first time Windows may warn with "Windows protected
your PC": *More info* → *Run anyway*.

## How to use it

Open `H265Compressor.exe`. A window opens (Edge or Chrome in app mode; if neither is there,
the default browser). The interface is in English; Spanish can be chosen in
*Settings → Language*. Tabs and buttons are named here as they appear on screen.

- **Library** — add folders and press *Scan*. The list is remembered: later scans only read
  what has changed. Select files (click, Shift+click for a range, or the box in the header)
  and press:
  - *Measure saving*: works out how much each one would shrink, without touching anything.
    On every measured file, the *Trials* button shows all the settings that were tried (CRF
    with the CPU, CQ with the graphics card): how much margin each one leaves over the score
    asked for, how much it would save and what size the file would end up.
  - *Compress*: queues them in the order they are shown in the list.
- **Activity** — what is being done, with *Pause*, *Stop after this one* and *Stop now* (it
  discards what it has done so far; the original stays intact).
- **History** — before and after of each file, the setting used, VMAF and *Undo*.
- **Settings** — see [below](#settings).

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/trials.png" alt="The trials window of a film: every setting that was tried, with its margin, its saving and the size the file would end up"><br>
<b>Trials.</b> Every setting that was measured and why one was chosen: the one that saves the most without falling below the score.
</td>
<td width="50%" valign="top">
<img src="docs/activity.png" alt="The activity tab, with the film being encoded and the queue"><br>
<b>Activity.</b> What is being encoded and what is waiting, with pause and stop.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/history.png" alt="The history tab, with the before and after of each file"><br>
<b>History.</b> Before and after of each file, the setting used, the VMAF score and undo.
</td>
<td width="50%" valign="top">
<img src="docs/settings.png" alt="The settings tab"><br>
<b>Settings.</b> CPU or graphics card, quality level, minimum saving and what to do with the original.
</td>
</tr>
</table>

Closing the window **does not stop** the work: open the program again to see it or stop it.
With nothing running and no window, the program closes by itself after a few seconds. If the
program is killed, the ffmpeg it had running is closed with it.

Start-up options: `--no-window` (opens no window; the page is at `http://127.0.0.1:47265/`)
and `--port N` (another port).

## How it treats each file

1. **It decides whether the file may be touched.** Dolby Vision, HDR10+ (dynamic HDR),
   interlaced video, AV1/VVC, video rotated with a rotation flag, RGB picture or picture
   with transparency, files with several video tracks and those this program already
   compressed are never touched. Neither is anything that already went through a
   recompression, even if this program did not do it: an HEVC that says it came out of
   ffmpeg with x265 or NVENC, or whose picture carries inside it the x265 signature with
   CRF 20 or higher (that signature survives even if the container is remade). They show up
   as “Already recompressed”. HEVC files that came that way from the source, and HDR10/HLG,
   are skipped by default.
2. **It measures before encoding.** It cuts between 3 and 8 ten-second samples spread over
   the film, encodes them with different settings and compares them with the original using
   VMAF (matching frame by frame). It looks for the setting that saves the most and still
   meets the score asked for, both on average and in the worst 1 % of frames. If the
   expected saving does not reach the minimum, it leaves the file alone.
3. **It encodes** to a temporary file next to the original (`name.mkv.h265tmp`; it has no
   video extension, so that Jellyfin or Plex do not pick it up half-done). Only the picture
   is re-encoded; the other tracks are copied bit for bit and every frame keeps its
   timestamp. Cover art embedded in MKV files is taken out and attached again unchanged, and
   no audio or subtitle track gains or loses its "default" flag.
4. **It checks the new file**: same tracks, codecs, languages, titles, flags, attachments,
   chapters, resolution, frame rate, colors and duration; same number of frames; and VMAF of
   the whole film (one frame in five). The whole film is allowed half a point less on
   average and four less in the worst 1 %, because it always has harder moments than the
   samples. If it falls short, it tries once more with higher quality; if it still falls
   short, the new file is discarded.
5. **It replaces** only if the new file is at least 5 % smaller and the original has not
   changed in the meantime. The original is moved aside first and, if anything fails, it
   goes back to its place; if the swap is left half-done (a power cut), the next scan gives
   it its name back. The name (so Jellyfin's files with the same name remain valid) and the
   dates are kept.

Every compressed file is marked so that it is never compressed again (an `H265COMPRESSOR`
tag in MKV; the comment and the video track's name in MP4/MOV), and noted in the
**History**, from where it can be undone as long as the original is still where it was
left. When undoing, the original comes back first and only then does the compressed file go
to the Recycle Bin; if another file that the program did not make is already under that
name, it is not touched.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| How to compress | *Maximum saving · processor* (x265 `slow`) | The graphics card (NVENC `p7`) is about 5 times faster, but at the same quality its files are considerably bigger. |
| How much quality to keep | *Transparent* | VMAF score the result must meet: *Maximum* 96 (worst 1 % ≥ 91), *Transparent* 95 (≥ 89), *Saving* 93 (≥ 86). |
| Minimum saving | 20 % | Below this, nothing is re-encoded. |
| What to do with the original | *Send it to the Recycle Bin* | Also: leave it alongside (`name.original.mkv`), move it to a folder or delete it for good. With the Recycle Bin, the original is restored from Windows under that `.original` name. Leaving it alongside is not a good idea in a Jellyfin library: it would see it as another video. The folder for copies is best kept outside the library. |
| Skip those that are already HEVC | Yes | Only affects HEVC files that came that way from the source (already recompressed ones are not touched whatever the setting). If turned off, they are measured and only those that shrink enough are compressed. |
| Skip HDR10 and HLG | Yes | HDR10 keeps its metadata when re-encoded (checked with a real clip, and the program verifies it on every file), but VMAF is not designed for HDR: there the quality score is only a guide. |
| Work at low priority | Yes | The computer and Jellyfin stay responsive while encoding. |
| Language | English | English or Spanish. The page reloads in the language chosen. |

## What was measured

Three 12-second samples per file, 10-bit x265, on a Ryzen 9 5900XT with an RTX 3060.
Size relative to the original video track · mean VMAF · encoding speed:

| Original | x265 `slow` CRF 22 | NVENC `p7` CQ 26 |
| --- | --- | --- |
| H.264 film, 8.0 Mb/s, grainy | 43 % · 95.8 · 17 fps | 48 % · 94.7 · 98 fps |
| H.264 anime, 5.8 Mb/s | 18 % · 95.3 · 32 fps | 28 % · 94.7 · 93 fps |
| H.264 series, 11.2 Mb/s | 12 % · 95.3 · 18 fps | 26 % · 95.1 · 95 fps |
| 8-bit HEVC anime, 5.4 Mb/s | 43 % · 97.6 · 19 fps | 58 % · 97.4 · 96 fps |
| 10-bit HEVC anime, 3.7 Mb/s | 28 % · 95.3 · 30 fps | 46 % · 95.1 · 96 fps |

At the same VMAF score, x265 `slow` leaves files about half the size of NVENC's and 30 %
smaller than x265 `medium`. The program does not use a fixed CRF: it looks for one for each
film.

Whole episodes of 1080p H.264 anime, from start to finish with the `.exe` (*Transparent*
quality). Size · chosen setting · VMAF of the whole film (mean / worst 1 %) · time:

| Original | CPU (x265 `slow`) | Graphics card (NVENC `p7`) |
| --- | --- | --- |
| 24.6 min · 1.08 GB · 7 tracks | 276 MB (−74 %) · CRF 24 · 95.1 / 86.7 · 24 min | 460 MB (−57 %) · CQ 26 · 95.3 / 87.4 · 9 min |
| 26.5 min · 1.05 GB · 40 tracks and cover art | — | 680 MB (−35 %) · CQ 27 · 95.9 / 86.9 · 20 min (tried once more with higher quality) |

In all three cases the new file has the same frames with the same timestamps, and the audio,
subtitles, chapters, "default" flags and cover art are identical.

## ffmpeg

The program does not carry ffmpeg inside. When it finds none that works, the window says
what is wrong (not found, does not start, or lacks a library) and offers to download it.
That downloads one fixed build, the 9.1 "essentials" build from
[gyan.dev](https://www.gyan.dev/ffmpeg/builds/) (from its GitHub releases, or gyan.dev
itself as a fallback), checks its SHA-256 and keeps `ffmpeg.exe`, `ffprobe.exe` and their
licence in `%LOCALAPPDATA%\H265Compressor\ffmpeg`. Then it scans the chosen folders.

You can also bring your own: it needs a build with **libx265** and **libvmaf**;
**hevc_nvenc** is optional. The program looks for `ffmpeg.exe` and `ffprobe.exe` next to
the `.exe` (in an `ffmpeg` folder, in a folder whose name starts with `ffmpeg`, as an archive
unzips, or in its `bin`), then in the downloaded copy, then on the Windows PATH, read again
from the registry so that one installed with `winget install ffmpeg` while the program is
open is found too. The first copy that works wins, and *Scan* looks again.
*Settings → Tools* shows what it found.

## Where it keeps its things

`%LOCALAPPDATA%\H265Compressor`: `library.db` (what it knows about each file, the
measurements, the history and the settings), `work` (temporary samples, deleted when done)
and `ffmpeg`, if the program downloaded it.

The interface is a page served only to this computer (`127.0.0.1`), protected with a key
that changes on every start; it cannot be reached from the network. The program does not
connect to the internet.

## Known limits

- HDR10/HLG: skipped by default, because VMAF does not measure HDR picture well. If enabled,
  the program checks that the new file keeps the HDR10 metadata (mastering display and light
  levels) and discards it if not. Dolby Vision and HDR10+ are never touched: none of the
  encoders it uses keeps their dynamic metadata.
- An HEVC made with NVENC that has lost its ffmpeg tag (for example, remade with MKVToolNix)
  cannot be told apart from one that came that way from the source: NVENC leaves no
  signature inside the picture. With *Skip those that are already HEVC* on, it is not touched
  either.
- To look for the x265 signature, the first scan also reads the beginning of every untagged
  HEVC; after that it is stored.
- VMAF uses its standard model (designed for 1080p); in 4K the scores are only a guide.
- Containers that cannot hold HEVC (AVI, WMV, MPG…) come out as `.mkv` with the same name.
- Data tracks (not audio, subtitles or attachments) are not kept; a warning says so.
- If the power goes out midway, a `name.mkv.h265tmp` may be left behind: the next scan
  reports it and it can be deleted by hand. The original is never modified before the new
  file has been checked.
- Old AVI files (MPEG-4 ASP with MP3) may fail to measure: they stay as they were.
- If a file does not fit in the Recycle Bin, Windows asks before deleting it for good and
  the queue waits for that answer.
- Cover art of an uncommon type (not JPEG, PNG, GIF, BMP, TIFF or WebP) makes the file be
  left as it is.
- The interface is in English, or in Spanish if chosen in *Settings → Language*. Tested on
  Windows 11.

## Development

At run time only Python's standard library is used (3.11 or later): there is nothing to
install to try it.

```powershell
git clone https://github.com/Calandagan/H265-Compressor.git
cd H265-Compressor
.\test.ps1                                                         # tests
$env:PYTHONPATH = "src"; python -m h265_compressor                 # run the program
python -m pip install pyinstaller pillow; .\build.ps1              # build the .exe
```

`test.ps1` takes the names of the tests to run (`.\test.ps1 tests.test_media`). Those in
`test_real_ffmpeg` go through everything with the real ffmpeg on a generated clip, and are
skipped if there is no ffmpeg with libx265 and libvmaf. `build.ps1` runs the tests, draws
the icon and leaves `dist\H265Compressor.exe`; with `-WithFfmpeg` it also copies the ffmpeg
on the PATH to `dist\ffmpeg`.

```text
src\h265_compressor\
    core\     media (ffprobe) · plan (rules) · search and analysis (finding the setting) ·
              commands and process (ffmpeg) · quality (VMAF) · verify · swap · store (SQLite) ·
              engine (the journey of one file) · app (list, queue and settings) ·
              tools (finding ffmpeg) · fetch (downloading it)
    web\      server (http.server on 127.0.0.1) and static\ (the page)
    main.py   start-up, single instance and window
tests\        unittest
packaging\    the icon of the .exe
docs\         the screenshots on this page
```

Bug reports and improvements are welcome in
[Issues](https://github.com/Calandagan/H265-Compressor/issues).

## Credits and license

H265 Compressor is free software under the [GPL-3.0 or later](LICENSE).

The real work is done by [FFmpeg](https://ffmpeg.org/), [x265](https://www.x265.org/) and
Netflix's [VMAF](https://github.com/Netflix/vmaf), which the program uses without bundling
them. The films in the screenshots are a made-up demo library.
