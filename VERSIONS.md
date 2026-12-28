# Versions

Artifact lineage per the standing rule: never overwrite previous versions —
increment names, keep old versions available, state the version when delivering.

## scene family

| Version | What | Key numbers | Date |
|---|---|---|---|
| scene_v1 | Brush 3DGS train, 30k iters (~3 h, co-tenanted with flare) | 3,570,325 splats; scene_v1_30000.ply 842 MB; 12 checkpoints (2.5k–30k); spindle p50=1.56, opac p50=0.08, scale p50≈0.019u | 2026-12-27 |

## flythrough family

| Version | Renderer | Numbers | md5 |
|---|---|---|---|
| flythrough_v1 | cupy `render_splats_gpu.py` (Gaussian blend, S=3) | 1998 frames, 83.25 s, 1080p24, 27.4 MB; ~2 h 20 m render | 51dc86952ffe286a34d6570f3b7a161d |
| flythrough_v2 | headless WebGL capture of the depth-sorted viewer | 1998 frames, 83.25 s, 1080p24, h264 crf 17, 193,473,757 B; 8.7 min capture @3.83 f/s | a6c3fe921db7aa5640e0397ff066e5d2 |

v1 verdict: "looks bad" — the blend renderer's documented softness ceiling.
v2: 3-way QA (source | v1 | v2) at the bear pose → `WEBGL_BETTER`; poster/mid/end
frames verified free of codec damage. Both versions kept (v1 untouched).

## viewer family

| Version | What |
|---|---|
| viewer (deliver/) | stock antimatter15 viewer + scene cameras (make_cameras.py, 333 cams, focal 834.824 @3840×2160) |
| viewer_capture/ | stock + cameras + translation-aware `runSort` skip-guard (capture-only; deliver/ untouched) |

## demo-site family (raymondlo84.github.io/bear-xmas-3d)

| Version | What | Commit |
|---|---|---|
| demo-v1 | First live demo: landing + viewer, light 70 MB scene default | c976dcc |
| demo-v2 | Full master default via release asset (browser fetch fails — no CORS) | 83c8765 |
| demo-v3 | Full master as 3 in-repo chunks, Blob-concat loader (iOS Safari memory kill) | bc3c995 |
| demo-v4 | Sequential streaming loader (iOS fix); latent pull-shape stall | 1f06cb8 |
| demo-v5 | Always-terminate pull shape; chromium e2e green | 7585d2b |
| demo-v6 | + Play/Reset flythrough controls (ported from video-to-3dgs) | 0259756 |

Architecture, change log, and do-not-regress traps: `DEMO_NOTES.md`.
Release `scene-v1` = single-file 200 MB master (curl/wget download).

## Toolchain

- COLMAP **3.11.1** (never 4.x — the 4.2.1 conda build's incremental pipeline
  collapses after ~10 registered frames)
- Brush (ArthurBrussee/brush — Rust/wgpu-Vulkan 3DGS trainer)
- ffmpeg 6.1.1 (system) · x264 crf 17 medium / crf 23 veryfast (720p)
- Playwright Chromium 153.0.8010.12 · `--use-angle=vulkan` → ANGLE
  (NVIDIA GB10, Vulkan 1.4.312) — hardware WebGL headless
- cupy-cuda13x 14.3.0 (v1 render path only)
- moderngl on GB10: **do not use** — instanced-draw collapse to black frames
  above ~150K instances on this EGL stack (verified twice, incl. chunked draws)

## Repo history

This repo's git history is the lineage record; tag releases per artifact family
(`scene-*`, `flythrough-*`) as versions are added.
