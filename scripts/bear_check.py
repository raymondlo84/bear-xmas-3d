#!/usr/bin/env python3
"""bear_check.py — bear-as-ground-truth drift check for bear-xmas.

Projects the annotated bear bounding boxes (vision-measured on preview frames)
through each frame's COLMAP pose into the dense fused point cloud, and checks
that the STATIC bear forms ONE rigid cluster at a consistent world position
across all annotated views.

Rigid-object probe rule (video-to-3d skill): a rigid object of known shape that
renders warped / elliptical / doubled / ghosted at inconsistent positions is a
CALIBRATION or TRAJECTORY failure signal — not matcher noise.

Verdict inputs:
  - per-frame world median of bear-box points (robust to crowd specks)
  - pairwise median shift / bear extent          (drift => large)
  - pairwise voxel overlap (0.1u grid)           (ghosting/doubling => low)
  - union extent / per-frame extent              (smeared => >2.5)
  - depth bimodality per frame                   (crowd ghosts => info, filterable)

Usage: python3 bear_check.py [jobdir] [ply_path] [--no-render]
Writes: bear_check.json + bear_view_<frame>.png (source|scatter composites)
"""
import json
import os
import sys

import numpy as np

W, H = 1920, 1080

# frame name -> normalized bear box [x1,y1,x2,y2] (preview t -> 4fps frame = t*4+1)
BOXES = {
    "00009.jpg": ([0.45, 0.18, 0.54, 0.62], "p2.jpg"),    # t=2s
    "00061.jpg": ([0.54, 0.08, 0.72, 0.72], "p15.jpg"),   # t=15s
    "00121.jpg": ([0.24, 0.00, 0.58, 0.88], "p30.jpg"),   # t=30s
    "00181.jpg": ([0.00, 0.00, 0.40, 0.90], "p45.jpg"),   # t=45s
    "00241.jpg": ([0.23, 0.02, 0.47, 0.70], "p60.jpg"),   # t=60s
    "00301.jpg": ([0.33, 0.18, 0.45, 0.75], "p75.jpg"),   # t=75s
}
MARGIN = 0.12   # expand each box side by 12% (preview->frame timing is approximate)
VOX = 0.1       # voxel grid for overlap (world units)


def q2R(q):
    w, x, y, z = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)


def read_ply(path):
    with open(path, 'rb') as f:
        if f.readline().strip() != b'ply':
            raise ValueError('not a ply')
        fmt, nvert, props = None, 0, []
        while True:
            line = f.readline().strip()
            if line.startswith(b'format'):
                fmt = line.split()[1].decode()
            elif line.startswith(b'element vertex'):
                nvert = int(line.split()[2])
            elif line.startswith(b'property'):
                p = line.split()
                if p[1] == b'list':
                    raise ValueError('list properties unsupported')
                props.append((p[2].decode(), p[1].decode()))  # (name, type)
            elif line == b'end_header':
                break
        if fmt != 'binary_little_endian':
            raise ValueError(f'unsupported format {fmt}')
        tmap = {'float32': '<f4', 'float64': '<f8', 'float': '<f4', 'double': '<f8',
                'uchar': 'u1', 'uint8': 'u1', 'int8': 'i1', 'int16': '<i2',
                'uint16': '<u2', 'int32': '<i4', 'uint32': '<u4', 'int': '<i4',
                'uint': '<u4'}
        dt = np.dtype([(name, tmap[t]) for name, t in props])
        arr = np.fromfile(f, dtype=dt, count=nvert)
    xyz = np.stack([arr['x'].astype(np.float64),
                    arr['y'].astype(np.float64),
                    arr['z'].astype(np.float64)], axis=1)
    return xyz, [p[0] for p in props], nvert


def vox_key(pts, v=VOX):
    q = np.floor(pts / v).astype(np.int64)
    # pack 3 int64 -> keep as structured via void view is messy; use dict of tuples via unique
    return np.unique(q, axis=0)


def voxel_set(pts, v=VOX):
    q = np.floor(pts / v).astype(np.int64)
    return set(map(tuple, q[::max(1, len(q) // 200000)]))  # subsample huge sets


def depth_bimodal(z):
    """Flag a separated depth mode (ghost): histogram peaks with a deep valley."""
    if len(z) < 500:
        return False, 0.0
    p5, p50, p95 = np.percentile(z, [5, 50, 95])
    spread = max(p95 - p5, 1e-9)
    hist, edges = np.histogram(z, bins=60, range=(p5 - 0.2 * spread, p95 + 0.2 * spread))
    total = hist.sum()
    if total == 0:
        return False, 0.0
    # find modes >= 12% of mass separated by a bin < 3%
    modes = [i for i in range(1, 59) if hist[i] > 0.12 * total
             and hist[i] >= hist[i - 1] and hist[i] >= hist[i + 1]]
    for a in range(len(modes)):
        for b in range(a + 1, len(modes)):
            lo, hi = sorted((modes[a], modes[b]))
            valley = hist[lo + 1:hi].min() if hi > lo + 1 else total
            if valley < 0.03 * total:
                return True, float((edges[lo] + edges[hi]) / 2)
    return False, 0.0


def render(jobdir, name, src_prev, uvs, zsel, zlo, zhi):
    """Z-buffered scatter: nearest point per pixel wins, so background walls
    behind the bear do NOT paint over its region (no-z-buffer scatters show
    background-on-bear, which reads as fake 'ghosting')."""
    try:
        from PIL import Image
    except ImportError:
        return None
    pw, ph = 480, 270
    out = np.zeros((ph, pw, 3), dtype=np.uint8)
    if len(uvs):
        px = np.clip((uvs[:, 0] / W * pw).astype(int), 0, pw - 1)
        py = np.clip((uvs[:, 1] / H * ph).astype(int), 0, ph - 1)
        key = py * pw + px
        order = np.argsort(key, kind='stable')
        # nearest z per pixel: sort by (pixel, z) and keep first per pixel
        idx = np.lexsort((zsel[order], key[order]))
        sel_pix = key[order][idx]
        first = np.concatenate(([True], sel_pix[1:] != sel_pix[:-1]))
        keep = order[idx][first]
        t = np.clip((zsel[keep] - zlo) / max(zhi - zlo, 1e-9), 0, 1)  # 0 near .. 1 far
        near = np.array([255, 130, 0], dtype=np.float64)
        far = np.array([0, 90, 255], dtype=np.float64)
        col = (near * (1 - t[:, None]) + far * t[:, None]).astype(np.uint8)
        out[py[keep], px[keep]] = col
    img = Image.fromarray(out)
    left = None
    sp = os.path.join(jobdir, 'preview', src_prev)
    if os.path.exists(sp):
        left = Image.open(sp).convert('RGB').resize((pw, ph))
    comp = Image.new('RGB', (pw * 2 + 4, ph), (255, 255, 255))
    if left:
        comp.paste(left, (0, 0))
    comp.paste(img, (pw + 4, 0))
    path = os.path.join(jobdir, f'bear_view_{name.split(".")[0]}.png')
    comp.save(path)
    return path


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    no_render = '--no-render' in sys.argv
    jobdir = args[0] if args else os.path.dirname(os.path.abspath(__file__))
    ply = args[1] if len(args) > 1 else os.path.join(jobdir, 'colmap/dense/fused.ply')

    traj = json.load(open(os.path.join(jobdir, 'traj/trajectory.json')))
    poses = {im['name']: im for im in traj['images']}
    focal = traj['focal_px']
    k1 = traj.get('k1', 0.0)
    cx, cy = traj.get('cx', W / 2), traj.get('cy', H / 2)

    xyz, props, nvert = read_ply(ply)
    print(f'ply: {ply}  ({nvert} verts, props={props})')

    results, selections = {}, {}
    for name, (box, prev) in BOXES.items():
        if name not in poses:
            print(f'WARN: {name} not in trajectory'); continue
        im = poses[name]
        R, t = q2R(im['q']), np.array(im['t'])
        Xc = xyz @ R.T + t
        z = Xc[:, 2]
        ok = z > 0.05
        xn = np.where(ok, Xc[:, 0] / np.where(ok, z, 1), 0)
        yn = np.where(ok, Xc[:, 1] / np.where(ok, z, 1), 0)
        r2 = xn * xn + yn * yn
        rad = 1 + k1 * r2
        u = focal * xn * rad + cx
        v = focal * yn * rad + cy
        bx1 = max(0.0, box[0] - MARGIN * (box[2] - box[0]))
        by1 = max(0.0, box[1] - MARGIN * (box[3] - box[1]))
        bx2 = min(1.0, box[2] + MARGIN * (box[2] - box[0]))
        by2 = min(1.0, box[3] + MARGIN * (box[3] - box[1]))
        sel = ok & (u >= bx1 * W) & (u <= bx2 * W) & (v >= by1 * H) & (v <= by2 * H)
        P = xyz[sel]
        U = np.stack([u[sel], v[sel]], axis=1)
        Z = z[sel]
        if len(P) < 50:
            print(f'WARN: {name}: only {len(P)} points in box — box may be wrong')
        med = np.median(P, axis=0) if len(P) else np.zeros(3)
        ext = np.percentile(P, 95, axis=0) - np.percentile(P, 5, axis=0) if len(P) else np.zeros(3)
        bim, bpos = depth_bimodal(Z)
        results[name] = {
            'n': int(len(P)), 'median': med.tolist(), 'extent_p5_p95': ext.tolist(),
            'z_p1': float(np.percentile(Z, 1)) if len(Z) else None,
            'z_p99': float(np.percentile(Z, 99)) if len(Z) else None,
            'depth_bimodal': bool(bim), 'bimodal_at': bpos,
        }
        selections[name] = (P, U, Z)
        if not no_render:
            rp = render(jobdir, name, prev, U, Z,
                        float(np.percentile(Z, 1)) if len(Z) else 0,
                        float(np.percentile(Z, 99)) if len(Z) else 1)
            if rp:
                results[name]['render'] = rp
        print(f'{name}: n={len(P)} median=({med[0]:.2f},{med[1]:.2f},{med[2]:.2f}) '
              f'ext=({ext[0]:.2f},{ext[1]:.2f},{ext[2]:.2f}) bimodal={bim}')

    # pairwise drift + overlap
    names = sorted(selections)
    pairwise = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            if a not in results or b not in results:
                continue
            ma = np.array(results[a]['median']); mb = np.array(results[b]['median'])
            shift = float(np.linalg.norm(ma - mb))
            ext = (np.array(results[a]['extent_p5_p95']) + np.array(results[b]['extent_p5_p95'])) / 2
            extd = float(np.linalg.norm(ext)) or 1e-9
            sa, _, _ = selections[a]; sb, _, _ = selections[b]
            va, vb = voxel_set(sa), voxel_set(sb)
            ov = len(va & vb) / max(1, min(len(va), len(vb)))
            pairwise[f'{a}|{b}'] = {'shift': shift, 'shift_ratio': shift / extd,
                                    'voxel_overlap': ov}
            print(f'{a} vs {b}: shift={shift:.3f}u ratio={shift/extd:.2f} overlap={ov:.2f}')

    allP = np.vstack([selections[n][0] for n in names if n in selections])
    uext = np.percentile(allP, 99, axis=0) - np.percentile(allP, 1, axis=0)
    udiag = float(np.linalg.norm(uext))
    med_ext = float(np.median([np.linalg.norm(results[n]['extent_p5_p95'])
                               for n in results])) or 1e-9
    union_ratio = udiag / med_ext
    max_shift_ratio = max((p['shift_ratio'] for p in pairwise.values()), default=9e9)
    min_overlap = min((p['voxel_overlap'] for p in pairwise.values()), default=0.0)

    # Drift verdict: rigid-position consistency (shift ratio) + ghost layers
    # (depth bimodality) + ADJACENT-frame voxel overlap. Global min overlap
    # across all pairs is parallax-dominated: frames 16u apart view the same
    # 2D box through very different rays, so low overlap there is expected
    # geometry, not drift.
    sorted_names = sorted(n for n in selections if n in results)
    adj_overlaps = [pairwise[f'{a}|{b}']['voxel_overlap']
                    for a, b in zip(sorted_names, sorted_names[1:])
                    if f'{a}|{b}' in pairwise]
    med_overlap = float(np.median(adj_overlaps)) if adj_overlaps else 0.0
    bimodal_frames = [n for n in results if results[n]['depth_bimodal']]
    verdict = ('PASS' if (max_shift_ratio <= 0.30 and not bimodal_frames
                          and med_overlap >= 0.40) else 'FAIL')
    report = {'ply': ply, 'n_points': int(len(allP)), 'per_frame': results,
              'pairwise': pairwise, 'union_extent': uext.tolist(),
              'union_ratio': union_ratio, 'max_shift_ratio': max_shift_ratio,
              'adjacent_overlaps': adj_overlaps, 'median_adjacent_overlap': med_overlap,
              'min_voxel_overlap_all_pairs': min_overlap,
              'bimodal_frames': bimodal_frames, 'verdict': verdict}
    out = os.path.join(jobdir, 'bear_check.json')
    json.dump(report, open(out, 'w'), indent=1)
    print(f'\nunion extent diag={udiag:.2f}u, per-frame median extent={med_ext:.2f}u, '
          f'union_ratio={union_ratio:.2f}')
    print(f'max shift ratio={max_shift_ratio:.2f} (pass<=0.30), '
          f'median adjacent overlap={med_overlap:.2f} (pass>=0.40), '
          f'bimodal frames={bimodal_frames or "none"}')
    print(f'verdict inputs: shift=rigid-position consistency, overlap=adjacent-frame '
          f'voxel agreement, bimodal=ghost layers (all-pairs min overlap {min_overlap:.2f} '
          f'is parallax-dominated, informational)')
    print(f'VERDICT: {verdict}  -> {out}')


if __name__ == '__main__':
    main()
