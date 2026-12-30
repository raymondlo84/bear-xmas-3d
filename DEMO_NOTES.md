# Demo Engineering Notes

How the live demo (https://raymondlo84.github.io/bear-xmas-3d/) is built, what it
serves, and every trap hit while building it — **read this before touching `docs/`**.

## Architecture

| Piece | File | Notes |
|---|---|---|
| Landing page | `docs/index.html` | Poster hero, stats, QA evidence, YouTube slot, links |
| Viewer page | `docs/viewer.html` | stock antimatter15 viewer + `#flyctrl` Play/Reset buttons |
| Scene cameras | `docs/cameras.js` | 333 COLMAP poses (make_cameras.py), focal 834.824 @3840×2160 |
| Viewer logic | `docs/main.js?v=N` | stock + chunk-streaming loader + flythrough controls |
| Default scene | `docs/scene_web.ply.000..002` | full 3.57M-splat master (199,938,703 B) split in 3 |
| Fast fallback | `docs/scene_web_1250000.ply` | light 1.25M-splat scene (70 MB) via `?url=` |
| Second scene | `docs/scene_bellagio.ply.000..002` + `cameras_bellagio.js` | Bellagio atrium display (IMG_4814): 3,609,036 splats / 202,106,520 B in 3 chunks, md5 `b500ebecbd3eee22ae9c797d99a82f49`; via `viewer.html?scene=bellagio` — same 56B Brush layout, SCENE_CFG in main.js, scene-aware cameras via the viewer.html document.write snippet |
| Single-file master | release `scene-v1` | 200 MB PLY for curl/wget — **not** for browser fetch |

Default-scene load path: `main.js` fetches the 3 chunks **sequentially** through a
pull-based `ReadableStream` into the stock grow-on-demand `splatData` buffer — peak
memory ≈ 1× file size. With `?url=` set, it falls back to the stock single-fetch path.

## Change log (newest first)

| Commit | Change |
|---|---|
| `b9b2ac2` | Bellagio atrium scene bundled as `?scene=bellagio`: 3-chunk 56B PLY set (header-driven parser unchanged), SCENE_CFG in main.js, scene-aware cameras via viewer.html document.write snippet, landing-page link; `?v=5` |
| `0259756` | Play/Reset flythrough controls ported from video-to-3dgs (`lerpCamera` interpolation, FLY_SPEED=9 → ~37 s for 333 views, loops; any manual input pauses); `?v=4` |
| `7585d2b` | Always-terminate pull shape for the chunk stream (chunk boundaries `continue` inside the same pull call); `?v=3` |
| `1f06cb8` | Sequential streaming loader replaces Blob-concat — iOS Safari memory-kill fix; `?v=2` |
| `bc3c995` | Full master served as 3 in-repo chunks (Pages 100 MB cap; release assets lack CORS) |
| `83c8765` | First full-scene-default attempt: direct release-asset URL — fails in browsers (no CORS headers) |
| `c976dcc` | First live demo: landing + viewer, light 70 MB scene default; tailnet links dropped |
| `4060ff2` | Initial repo: pipeline scripts, QA evidence, REPLICATE/VERSIONS/JOB docs |

Release `scene-v1` (2026-12-28): single-file `scene_web.ply`,
md5 `c87154ae55628f9c1b4bd2b94c741048`.

## Traps — do not regress these

1. **Release assets are not browser-fetchable.**
   `release-assets.githubusercontent.com` sends no `Access-Control-Allow-Origin`;
   a cross-origin `fetch()` from Pages is blocked by CORS. Release assets are
   download links (curl/wget) only.
2. **GitHub Pages caps single files at 100 MB.** Bigger scenes must be chunked
   in-repo (< 100 MB per chunk) and reassembled client-side.
3. **iOS Safari kills memory-hungry fetches.** The first chunk loader buffered all
   chunks as arrayBuffers + a merged copy + a Blob re-stream (~4× file peak,
   800 MB–1 GB) → Safari aborted mid-load: `NotReadableError: load operation
   failed`, and because it died before the first progress update, **no download
   label ever appeared** — just the error. Rule: sequential streaming into one
   grow-on-demand buffer; keep peak ≈ 1× file size.
4. **`ReadableStream.pull()` must always terminate.** A pull that resolves without
   enqueue/close (e.g., returning at a chunk boundary and relying on the stream
   re-pulling) stalls the consumer forever — the chromium e2e hung 420 s+ on it.
   Rule: every pull path ends in `enqueue`+`return`, `close`, or `error`; chunk
   transitions `continue` inside the same pull call.
5. **Cache-bust `main.js` on every change** (`?v=N` in `viewer.html`). Phones cache
   scripts hard; without the bump, testers keep running the old loader. This bit us
   twice (the phone error screenshot was the pre-`?v` Blob loader; the same-URL
   content change under `?v=2` forced `?v=3`).
6. **Verify with a real-browser e2e before calling anything done.** Load the live
   Pages URL in headless chromium with `--use-angle=vulkan` (hardware GL):
   download label progresses (33% → 67% → 100%) → `Processing splats… 100%` →
   label hidden (= first splat frame drawn). Then interact: Play → `camid` shows
   `fly N` advancing ~9/s and button reads `❚❚ Pause`; synthetic pointerdown pauses;
   Reset clears `camid`. Harnesses: `scripts/pages_check_full.py` (load) and
   `scripts/buttons_check.py` (controls) — adapt the CHROME/OUT paths per machine.

## Changing the scene

1. New export → `split -b 66646235 -d -a 3 scene_web.ply docs/scene_web.ply.`
2. Verify integrity: `cat docs/scene_web.ply.00* | md5sum` == `md5sum scene_web.ply`
3. Update the `TOTAL` constant (exact byte total) and the chunk list in
   `docs/main.js`.
4. Upload the single-file copy: `gh release create <tag> scene_web.ply` (or
   `gh release upload` onto the existing tag).
5. Bump `?v=N`, commit, push, wait ~75 s for the Pages rebuild, then run both e2e
   harnesses against the live URL.
