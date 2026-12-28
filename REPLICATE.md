# Replicating bear-xmas-3d from a video URL

Needs the portable kit (`~/ray-slam-gs/` on the reconstruction host — general
toolkit in the
[video-to-3d-slam](https://github.com/raymondlo84/video-to-3d-slam) and
[video-to-3dgs](https://github.com/raymondlo84/video-to-3dgs) repos) and an
NVIDIA GB10-class GPU host (unified memory; the 3.57M-splat train co-tenanted
with an inference server in ~3 h).

## 1. Scaffold + fetch

```bash
bin/new_job.sh bear-xmas "<video-url>"
```

iCloud shared-album links: fetch ORIGINALS — the browser "Download Zip" button
yields a reduced-res transcode. Replay the `records/zip/prepare` POST with
`originalsOnly=1` and curl the signed URL (full workflow in the
`icloud-album-fetch` skill).

## 2. Stages

```bash
bin/stage.sh bear-xmas intrinsics   # QuickTime ilst atom tree walk (decoy-ilst safe)
bin/stage.sh bear-xmas frames       # ffmpeg fps=4 scale=1920  -> 333 frames
bin/stage.sh bear-xmas sparse       # SIFT + exhaustive match + mapper (COLMAP 3.11.1)
bin/stage.sh bear-xmas traj         # trajectory extract + validate
bin/stage.sh bear-xmas dense high   # PatchMatch + stereo fusion
bin/stage.sh bear-xmas filter       # radius filter (far_filter only if the tail is clustered)
bin/stage.sh bear-xmas train 30000  # Brush 3DGS (~3 h)
bin/stage.sh bear-xmas export       # web PLY + scene cameras + viewer
```

## 3. Trajectory gate

```bash
tools/validate_traj.py --open traj/trajectory.json
```

`--open` matters: for walkthroughs that never close the loop, the loop-gap
check is INFO, not FAIL. Watch jump ratio and min q-dot instead.

## 4. Rigid-object ground truth (the pattern that caught everything)

Pick a static, rigid, known-shape object in frame. Annotate its box in ~6 frames
spanning the video (the bear boxes are in `JOB.md`). Then:

- `scripts/bear_check.py` — project the boxes through each pose into the fused
  cloud: ONE rigid cluster, consistent world position, zero depth-bimodal
  (ghost) frames. Adjacent-frame voxel overlap is the drift signal; all-pairs
  minimum overlap is parallax-dominated and informational only.
- Render arbitration: render the 6 poses and compare source|render side-by-side
  crops — single coherent rigid figure required (no warp/doubling). Renders must
  be z-buffered (nearest surface per pixel); unbuffered scatter paints background
  over the object and reads as fake ghosting.

## 5. Flythrough v2 — headless WebGL capture (the sharp path)

Prereqs: a playwright chromium build (`~/.cache/ms-playwright/chromium-*/`),
python `websockets`, ffmpeg 6.1+.

```bash
scripts/gen_webgl_poses.py        # 1998 interpolated poses, sf=(oi+0.5)*4/24
scripts/capture_webgl.py SMOKE    # 4-frame probe: dims, sort sync, UI hidden
scripts/run_v2_chain.sh           # FULL: capture -> crf17 encode -> poster -> 720p -> verify
```

Capture-harness gotchas (all hit in practice — full story in `JOB.md`):

1. `Emulation.setDeviceMetricsOverride` is MANDATORY: headless=new honors
   `--window-size=1920,1080` with a **1920×937** layout viewport. Odd height
   kills libx264 yuv420p encoder-open, and the wider aspect drifts horizontal
   FOV from the 16:9 source.
2. Count worker sort completions with `addEventListener` — shadowing
   `onmessage` with a `defineProperty` getter/setter silently kills IDL
   handler-attribute dispatch (the viewer never becomes ready; no error).
3. The URL-hash pose must differ from frame 0's pose (zero delta = no re-sort).
4. The viewer's stock `runSort` skip-guard is rotation-only (z-row dot):
   consecutive 24 fps poses never re-sort. `viewer_capture/main.js` carries the
   one-hunk translation-aware patch (viewProj idx 12–14, thr 1e-4). Keep the
   shipped `deliver/` viewer unpatched; patch only the capture copy.
5. Identical clamped tail poses → settle-wait, not sort-wait.
6. Hide viewer UI overlays on `DOMContentLoaded` for clean frames.
7. Chromium needs `--use-angle=vulkan` for hardware WebGL on GB10 (default
   falls back to SwiftShader); `--user-data-dir` is mandatory or the launch
   forwards into an existing browser session and exits.

## 6. Verify before sharing

- ffprobe: 1920×1080, 1998 frames, duration ≈ source video (timeline sanity —
  exactly 2× would mean the SRC_FPS bug).
- Served Content-Length == on-disk size for every hosted artifact.
- Vision QA poster / mid / end frames for codec damage (banding, macroblocks,
  tint) — distinguish from data artifacts (crowd ghosts, coverage voids), which
  no re-encode can fix.
- md5 + sizes into `VERSIONS.md`; never overwrite a previous version.
