#!/usr/bin/env python3
"""gen_webgl_poses.py — 1998 interpolated camera poses for headless WebGL capture.

Mirrors render_splats_gpu.py's pose_at (sign-corrected quaternion lerp +
normalize, translation lerp) at cell-center sub-poses sf = (oi + 0.5) * step
with step = SRC_FPS/FPS_OUT = 4/24 — the same camera path as flythrough_v1.
Emits flat column-major w2c view matrices in the viewer's hash/getViewMatrix
format (identical to make_cameras.py's view_flat: rows of R_w2c are the
right/down/fwd camera axes; last column = w2c translation).

Sanity: the pose nearest source camera 166 must match cameras.js
SCENE_DEFAULT_VIEW (built by make_cameras.py from that exact camera).
"""
import json
import os
import re

import numpy as np

JOB = os.path.dirname(os.path.abspath(__file__))
FPS_OUT, SRC_FPS = 24, 4
N_OUT = 1998  # int(333 / (4/24))


def qvec_to_R(q):
    w, x, y, z = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def main():
    d = json.load(open(os.path.join(JOB, "traj", "trajectory.json")))
    imgs = d["images"]
    n = len(imgs)
    step = SRC_FPS / FPS_OUT

    poses = []
    for oi in range(N_OUT):
        sf = min((oi + 0.5) * step, n - 1.001)
        i0 = int(np.floor(sf))
        i1 = min(i0 + 1, n - 1)
        f = sf - i0
        q0 = np.array(imgs[i0]["q"])
        q1 = np.array(imgs[i1]["q"])
        if np.dot(q0, q1) < 0:
            q1 = -q1
        q = q0 * (1 - f) + q1 * f
        q /= np.linalg.norm(q) + 1e-12
        t = np.array(imgs[i0]["t"]) * (1 - f) + np.array(imgs[i1]["t"]) * f
        R = qvec_to_R(q)
        poses.append([
            R[0][0], R[1][0], R[2][0], 0.0,
            R[0][1], R[1][1], R[2][1], 0.0,
            R[0][2], R[1][2], R[2][2], 0.0,
            t[0], t[1], t[2], 1.0,
        ])

    # sanity: pose nearest source camera 166 vs cameras.js SCENE_DEFAULT_VIEW
    cams_js = open(os.path.join(JOB, "deliver", "cameras.js")).read()
    m = re.search(r"window\.SCENE_DEFAULT_VIEW = \[([^\]]+)\]", cams_js)
    ref = np.array([float(x) for x in m.group(1).split(",")])
    oi_ref = int(round(166 / step - 0.5))
    got = np.array(poses[oi_ref])
    diff = float(np.abs(got - ref).max())
    print(f"poses: {len(poses)}  oi_ref={oi_ref} sf={(oi_ref + 0.5) * step:.3f}")
    print(f"default-view sanity: max|diff| = {diff:.6f} "
          f"({'OK' if diff < 0.02 else 'MISMATCH'})")

    out = os.path.join(JOB, "webgl_poses.json")
    with open(out, "w") as fh:
        json.dump([[round(v, 6) for v in p] for p in poses], fh,
                  separators=(",", ":"))
    print(f"wrote {out} ({os.path.getsize(out) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
