#!/usr/bin/env python3
"""compare_webgl_cupy.py — 3-way bear-pose comparison: source | cupy v1 | webgl.

Extracts the cupy flythrough frame at t=30s (sf≈120.08) and compares against
source frame 00121 and the WebGL smoke capture frame 722 (sf≈120.42 — same
static bear, 0.34 source-frame camera offset ≈ negligible). Bear-region crops
side by side at equal scale.
"""
import subprocess

from PIL import Image

JOB = "/home/nvidia/ray-slam-gs/jobs/bear-xmas"

# cupy v1 flythrough frame at t=30s
subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "30", "-i",
                f"{JOB}/deliver/flythrough_v1.mp4", "-frames:v", "1",
                "-q:v", "2", "/tmp/cupy_t30.jpg"], check=True)

BOX = (0.24, 0.00, 0.58, 0.88)  # bear box on source 00121 (normalized)
MARGIN = 0.15


def crop(im):
    W, H = im.size
    x1, y1, x2, y2 = BOX
    bw, bh = x2 - x1, y2 - y1
    cx1 = max(0, int((x1 - MARGIN * bw) * W))
    cx2 = min(W, int((x2 + MARGIN * bw) * W))
    cy1 = max(0, int((y1 - MARGIN * bh) * H))
    cy2 = min(H, int((y2 + MARGIN * bh) * H))
    return im.crop((cx1, cy1, cx2, cy2))


src = Image.open(f"{JOB}/frames/00121.jpg").convert("RGB")
cupy = Image.open("/tmp/cupy_t30.jpg").convert("RGB")
webgl = Image.open(f"{JOB}/frames_smoke/frame_00722.jpg").convert("RGB")

panels = []
for im in (src, cupy, webgl):
    c = crop(im)
    c = c.resize((420, max(1, int(c.height * 420 / c.width))))
    panels.append(c)

H = max(p.height for p in panels)
total = sum(p.width for p in panels) + 16
out = Image.new("RGB", (total, H), (255, 255, 255))
x = 0
for p in panels:
    out.paste(p, (x, 0))
    x += p.width + 8
out.save(f"{JOB}/bear_arb/webgl_vs_cupy_00121.png")
print(f"saved {out.size}: LEFT=source | MIDDLE=cupy_v1 | RIGHT=webgl_smoke")
