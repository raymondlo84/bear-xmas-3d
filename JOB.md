# Job: bear-xmas
created: 2026-12-27T21:40Z
source: (source album link withheld — private) (originals via zip/prepare replay, 338MB zip -> 323MB 4K HEVC 10-bit, 83.1s, 23.976fps)
video: src/IMG_4814.MOV
intrinsics: colmap/intrinsics.json — ultra-wide 14mm equiv, f/2.2, factor 0.3889 (fx=1493 @3840, hFOV 104.3°); lens_model 2.22mm f/2.2 CONSISTENT with 14mm equiv (no conflict)
scene: indoor atrium Christmas display (Dec 24). Rich texture (fur/metal/fabric/flowers).
  Crowd + motion blur present -> expect ghost points in dense fusion; filter before presenting.
  BEAR = ground truth for drift: static nutcracker teddy bear (red jacket, tall black hat +
  red plume, behind green/red drum). Rigid, known shape: round head, straight hat, cylinder
  drum. Visible in ALL preview frames (t=2,30,45,60,75) — center/left, mid-ground.
  Drift check: (1) traj gate jump-scan around bear-visible frames; (2) dense bear-region
  integrity — single rigid cluster, no ghost/doubling; (3) 3DGS renders from multiple poses
  vs source frames — warped/elliptical/doubled bear = calibration or trajectory failure.
stages:
- [x] fetch
- [x] frames (333 @ 4fps, scale 1920)
- [x] intrinsics
- [x] sparse (333 frames, bg mapper exit 0)
- [x] traj — PASS (open mode): 333/333 registered, jump ratio 2.4x, min q-dot 0.9973; largest steps @ poses 168-171 & 286-288 (t≈42s, 71s — bear-visible moments, within healthy range); BA refined focal 746.7→834.8px (+11.8%, k1≈0.0007) — cross-validates 833px independently refined for this venue (Dec 24 train scene, same lens); bear renders = final calibration arbiter
- [x] dense — HIGH quality (window 4/samples 12/iters 5): PatchMatch 183 min + fusion 16 min → fused.ply 188MB / 6.96M verts (co-tenanted with flare @96%)
- [x] BEAR DRIFT CHECK — PASS: max shift ratio 0.18 (≤0.30), median adjacent-frame voxel overlap 0.57 (≥0.40), zero depth-bimodal (ghost) frames, union ratio 1.50. Z-buffered renders (bear_view_*.png) confirm ONE rigid figure at single depth in t=30s & t=60s views. Bear world position stable across 6 views / 73s → no trajectory drift, calibration sound. (All-pairs min overlap 0.14 is parallax-dominated, informational — frames 16u apart.)
- [x] filter — ROR (min_neighbors=5, target=12): kept 6,920,453/6,958,207 (99.5%); far_filter SKIPPED (tail >14u = 0.05% of cloud, monotonic drop-off, no ghost clusters — genuine atrium architecture)
- [x] train — DONE: 30k iters in 10,908s (~3h) co-tenanted with flare; 3,570,325 splats final (scene_v1_30000.ply, 842MB); 12 checkpoints 2.5k–30k. Healthy stats at 30k: spindle p50=1.56, opac p50=0.08 (34% <0.05 = invisible fog, correctly shed by denoise filters), scale p50≈0.019u
- [x] export (web deliverables) — scene_web.ply (3.57M splats, 200MB) + scene_web_1250000.ply (70MB phone-friendly) + cameras.js (333 cams) + patched viewer; served on a local HTTP server, links delivered
- [x] BEAR ARBITRATION (final calibration gate) — 6/6 PASS: cupy render_splats_gpu.py TEST_FRAMES at the 6 bear poses (idx 8,60,120,180,240,300 @1920), source|render crops in bear_arb/. Single coherent rigid bear in ALL 6 views — round head, straight hat, no doubling/warp/misalignment. GOTCHA: first pass via render_flythrough_gl.py (moderngl) gave 6 black frames = KNOWN GB10 EGL instance-collapse failure (skill gate 11: untrusted on good splats), NOT a scene fault — DEBUG confirmed 1.93M splats projected with healthy u/v/z percentiles and mean=1.9 black output; cupy renderer is the sanctioned path (lesson patched into skill). Calibration chain closed end-to-end: traj gate PASS + dense rigid-probe PASS (shift 0.18, overlap 0.57, 0 ghost frames) + splat-render arbitration PASS.
- [x] FLYTHROUGH — flythrough_v1.mp4: 1920×1080 @24fps, 1998 frames, 83.25s (source video 83.1s ✓ — timeline sanity, not the 2× bug), h264 27.4MB, md5 51dc86952ffe286a34d6570f3b7a161d. Render: cupy render_splats_gpu.py, S=3 temporal supersampling, SPLATS_MAX=3.6M (all 3.57M splats), ~2h20m co-tenanted with flare (proc_487479f91390, FLY_EXIT:0). Pre-render QA (fly_qa.py): fastest rotation step 196→197 = 8.48°, black=0.0000 / speckle=0.0000 at both S=1 and S=3 → no strobing, no voids. Delivery verified per skill: ffprobe metadata ✓, served Content-Length == on-disk for master/720p/poster ✓, poster vision-checked ✓ (coherent bear+atrium; softness is the cupy blend renderer's documented ceiling — interactive viewer with proper depth-sort renders sharper). Lineage: scene_v1 (30k splat train) → flythrough_v1. Files: flythrough_v1.mp4 (master), flythrough_v1_720p.mp4 (preview, faststart, 7.8MB), flythrough_poster.jpg (t=30s).
- [x] FLYTHROUGH V2 (headless WebGL capture — viewer-quality sharpness) — user verdict on v1: "looks bad"; root cause = cupy blend renderer's documented softness ceiling. Built capture_webgl.py: headless chromium (playwright build, --use-angle=vulkan → hardware ANGLE NVIDIA GB10) runs the ACTUAL viewer (depth-sorted compositing) against a capture-only patched copy (webgl_capture/), injecting the 1998 interpolated poses via CDP (same pose_at path as v1: sf=(oi+0.5)·4/24). Traps fixed: (1) viewer runSort skip-guard is ROTATION-ONLY (z-row dot) → consecutive 24fps poses never re-sort → translation-aware guard in capture copy (viewProj idx 12-14, thr 1e-4); (2) headless=new --window-size=1920,1080 yields a 1920×937 layout viewport (odd height → libx264 yuv420p encoder-open failure + horizontal FOV drift vs 16:9 source) → Emulation.setDeviceMetricsOverride pins exactly 1920×1080 (fv=417.41 → projection scale matches source exactly); (3) Worker wrapper must count depthIndex via addEventListener — shadowing onmessage with defineProperty silently kills IDL handler dispatch (viewer never became ready); (4) hash pose must differ from frame 0 (zero delta = no re-sort); (5) clamped identical tail poses (1993-1997) get settle-wait, not sort-wait; UI overlays hidden via DOMContentLoaded. QA: 3-way source|cupy-v1|webgl verdict WEBGL_BETTER (crisp bear/hat-monogram/drum vs ghosted smudges); black voids = reconstruction data gaps present in BOTH renders (source shows content the 3D capture never covered). Rate ~4 f/s vs cupy 0.14 f/s → ~8.5 min vs 2h20m. DELIVERED: proc_d086dd7f5344 chain green end-to-end — capture 1998/1998 frames, 8.7min @3.83f/s, zero timeouts (static-tail settle-wait held); flythrough_v2.mp4 1920×1080@24fps, 1998 frames, 83.25s (ffprobe ✓ — timeline sanity vs 83.1s source), h264 crf17, 193,473,757 B, md5 a6c3fe921db7aa5640e0397ff066e5d2; flythrough_v2_720p.mp4 17,032,115 B (faststart, phone); flythrough_v2_poster.jpg 365,446 B (t=30s). Gates: served Content-Length == on-disk ×3 ✓ (:8791); vision QA poster/t=45s/t=82.5s — NO codec damage in any (no banding/macroblocks/tint); residual softness = reconstruction data (moving-crowd ghosts, glass-dome void, wide-angle edge stretch), identical in v1 + interactive viewer — not fixable by re-encode. Lineage: scene_v1 → flythrough_v1 (cupy blend, soft) → flythrough_v2 (webgl headless, sharp; 3-way QA verdict WEBGL_BETTER).

## Bear ground-truth boxes (normalized x1,y1,x2,y2, from preview frames)
Frame = round(t*4)+1 at 4fps extraction (approx +/-2 frames; bbox margin absorbs):
- t=2s  -> ~00009: [0.45,0.18,0.54,0.62]
- t=15s -> ~00061: [0.54,0.08,0.72,0.72]
- t=30s -> ~00121: [0.24,0.00,0.58,0.88]
- t=45s -> ~00181: [0.00,0.00,0.40,0.90]
- t=60s -> ~00241: [0.23,0.02,0.47,0.70]
- t=75s -> ~00301: [0.33,0.18,0.45,0.75]
Check plan: after dense fusion, project these boxes through each frame's pose into
the fused cloud; bear-region points must form ONE rigid cluster at a consistent
world position across all 6 views (no ghost/doubling/shift = no drift).
