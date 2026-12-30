# 🐻 Bear Xmas 3D — iPhone video → Gaussian splat scene + sharp flythrough

An 83-second handheld 4K walkthrough of an indoor Christmas display (a nutcracker
teddy bear in a glass-domed atrium, Dec 24) reconstructed end-to-end as a 3D
Gaussian Splatting scene: camera trajectory, dense point cloud, trained splats,
an interactive web viewer — and a viewer-quality flythrough video captured
headlessly from that same viewer.

![poster](poster.jpg)

## Results

| Artifact | Link |
|---|---|
| 🕹️ **Live 3D demo** — GitHub Pages (full 3.57M-splat scene by default, runs in-browser) | https://raymondlo84.github.io/bear-xmas-3d/ |
| 🎄 **Second scene** — Bellagio atrium Christmas display (3.61M splats, 4K-native, ultra-wide FOV) | https://raymondlo84.github.io/bear-xmas-3d/viewer.html?scene=bellagio |
| ▶ Flythrough video (1080p) | [youtu.be/glmSM51H6oc](https://youtu.be/glmSM51H6oc) — unlisted |

*The demo page runs the same depth-sorted viewer used for the flythrough
capture, loading the full 3.57M-splat master (200 MB, served as 3 in-repo
chunks — GitHub Pages caps single files at 100MB; first load takes a few
minutes) by default; a single-file copy lives on the `scene-v1` release, and
the 1.25M-splat light scene (70 MB) stays in-repo as a fast fallback via
`?url=scene_web_1250000.ply`.*

## What's in the box

- `scripts/` — the v2 flythrough toolchain: headless WebGL capture of the
  interactive viewer (the sharp path), interpolated-pose generation, and the
  chained capture→encode→poster→720p→verify runner. Plus the rigid-object
  drift-QA and 3-way comparison scripts.
- `viewer_capture/` — the viewer copy used for capture: stock antimatter15
  viewer + 333 scene cameras + a one-hunk patch making the worker's sort-skip
  guard translation-aware (the stock guard is rotation-only — see
  REPLICATE.md §5).
- `docs/` — the live demo page (GitHub Pages): stock viewer + light 1.25M-splat scene as fast fallback (default scene = full 3.57M master, 3 in-repo chunks; single-file copy on the `scene-v1` release).
- `qa/` — evidence images: 3-way source|cupy|webgl comparison at the bear pose
  and z-buffered bear renders from the drift check.
- `JOB.md` — the full job manifest: every stage, every gate, every number.
- `REPLICATE.md` — step-by-step reproduction from a video URL.
- `VERSIONS.md` — artifact lineage and toolchain versions.
- `DEMO_NOTES.md` — demo-site architecture, change log, and do-not-regress traps (read before touching `docs/`).

## Pipeline at a glance

1. **Source**: 83.1 s iPhone 4K HEVC (3840×2160, 23.976 fps), originals fetched
   from an iCloud shared album.
2. **Intrinsics from metadata**: ultra-wide 14 mm equiv, f/2.2 → fx = 1493 px
   @3840 (hFOV 104.3°); atom-tree walk confirmed no decoy-ilst conflict.
3. **SfM**: 333 frames @ 4 fps → SIFT + exhaustive matching → COLMAP 3.11.1
   mapper: **333/333 registered**; BA refined focal 746.7 → 834.8 px (+11.8%),
   k1 ≈ 0.0007 — independently cross-validates the same-lens venue calibration.
4. **Dense**: PatchMatch (window 4 / samples 12 / iters 5) + stereo fusion →
   6.96M-point cloud (188 MB); radius filter keeps 99.5%.
5. **Train**: Brush 3DGS, 30k iterations → **3,570,325 splats** (`scene_v1`).
6. **Export**: stripped web PLY (200 MB) + 1.25M phone version (70 MB) +
   scene cameras + patched viewer.
7. **Flythrough v2**: headless chromium (hardware ANGLE/Vulkan) runs the actual
   depth-sorted viewer and captures all 1998 interpolated poses over CDP —
   **8.7 min at 3.83 f/s**. The cupy blend-renderer fallback took 2 h 20 m and
   is visibly softer (its documented ceiling).

## Quality gates (all passed)

- **Trajectory**: jump ratio 2.4×, min q-dot 0.9973, no flips; open-path loop
  gap validated with `--open` (walkthrough never closes).
- **Bear = ground truth**: the display bear is static, rigid, and known-shape —
  its world position is stable across 6 views / 73 s (max shift ratio 0.18,
  median adjacent-frame voxel overlap 0.57, **zero ghost frames**), and 6/6
  render-arbitration checks pass (single coherent rigid bear, no warp/doubling).
- **Flythrough QA**: 3-way comparison (source | cupy v1 | webgl v2) →
  `WEBGL_BETTER` — crisp fur, hat monogram, drum studs vs ghosted smudges.
  h264 crf 17 verified free of codec damage at poster / mid / end frames.

![3-way comparison: source | cupy v1 | webgl v2](qa/three_way_bear_pose.png)

## Known caveats (data, not renderer)

- Black voids (glass dome, some ceiling regions) = the walkthrough never covered
  those surfaces; identical in the interactive viewer.
- Ghosted foreground = people who moved during recording — moving crowds cannot
  be splatted sharply.
- The final ~0.2 s freezes (the interpolated path clamps to the last camera).

## Lineage & toolchain

`scene_v1` (30k splat train) → `flythrough_v1` (cupy blend, soft) →
`flythrough_v2` (headless WebGL, sharp). Details and md5s in `VERSIONS.md`.

Toolchain: COLMAP 3.11.1 · Brush (Rust/wgpu-Vulkan) · ffmpeg 6.1.1 ·
Playwright Chromium 153 + ANGLE (NVIDIA GB10, Vulkan 1.4.312).

General toolkit repos:
[video-to-3d-slam](https://github.com/raymondlo84/video-to-3d-slam) ·
[video-to-3dgs](https://github.com/raymondlo84/video-to-3dgs)
