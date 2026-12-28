#!/usr/bin/env python3
"""capture_webgl.py — headless WebGL capture of the deliver/ viewer at 1998 poses.

Why: flythrough_v1 (cupy blend renderer) is documented-soft; the WebGL viewer
(depth-sorted compositing) is the quality reference. This harness runs the
ACTUAL viewer headless on hardware WebGL and screenshots every pose:

  chrome (playwright build) --headless=new --use-angle=vulkan
    -> ANGLE NVIDIA GB10 Vulkan (hardware; SwiftShader otherwise)
  viewer: deliver/index.html?url=scene_web.ply#<pose0>   (hash -> carousel=false)
  poses:  webgl_poses.json — same interpolated camera path as flythrough_v1
          (sf = (oi+0.5)*4/24, sign-corrected q-lerp + t-lerp)
  sync:   Worker-constructor wrapper (addScriptToEvaluateOnNewDocument, no page
          file edits) counts worker depthIndex arrivals -> window.__sorts;
          per frame: set viewMatrix -> poll __sorts++ -> 2x rAF -> screenshot
  FOV:    resize() preserves vertical FOV at any viewport (fv = fy*H/2160),
          so 1920x1080 capture is geometrically identical to 3840x2160 source.

Usage: capture_webgl.py SMOKE   # 4 probe frames + timing -> frames_smoke/
       capture_webgl.py FULL    # all 1998 frames (resumable) -> frames_webgl/
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

import websockets

JOB = os.path.dirname(os.path.abspath(__file__))
CHROME = os.path.expanduser(
    "~/.cache/ms-playwright/chromium-1243/chrome-linux-arm64/chrome")
PORT = 9333
PROFILE = "/tmp/webgl_capture_profile"
# Capture-only viewer copy (webgl_capture/) with a translation-aware sort
# guard — the stock guard is rotation-only, so consecutive 24fps flythrough
# poses (tiny deltas) never re-sort. deliver/ viewer stays untouched. PLY is
# resolved via the relative url= param from deliver/.
VIEWER = ("http://127.0.0.1:8791/jobs/bear-xmas/webgl_capture/index.html"
          "?url=../deliver/scene_web.ply")
PLY_CHECK = ("http://127.0.0.1:8791/jobs/bear-xmas/deliver/scene_web.ply")
W, H = 1920, 1080
N_OUT = 1998

# Runs before any page script: count every depthIndex arrival (sort completion)
# in window.__sorts. MUST use addEventListener: IDL event-handler attributes
# dispatch from an internal handler slot, so shadowing `onmessage` with a
# defineProperty getter/setter silently prevents the platform from invoking
# main.js's handler (vertexCount never set -> spinner never hides). An added
# listener coexists with the onmessage slot; both fire.
WRAPPER = """
(() => {
  const OW = window.Worker;
  window.Worker = function (...a) {
    const w = new OW(...a);
    w.addEventListener("message", (e) => {
      try {
        if (e.data && e.data.depthIndex !== undefined)
          window.__sorts = (window.__sorts || 0) + 1;
      } catch (_) {}
    });
    return w;
  };
  window.__raf = 0;
  (function l() { window.__raf++; requestAnimationFrame(l); })();
  // Hide viewer UI overlays for clean video frames (title panel, help text,
  // fps counter, camera id). Static elements; main.js never re-shows them.
  document.addEventListener("DOMContentLoaded", () => {
    for (const id of ["info", "instructions", "fps", "camid"]) {
      const el = document.getElementById(id);
      if (el) el.style.display = "none";
    }
  });
})();
"""


async def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "SMOKE"
    # SMOKE mirrors the FULL failure pattern: frame 0 (big jump from the hash
    # pose), then CONSECUTIVE frames 1-2 (the tiny deltas that killed the
    # stock-guard run), then the bear pose.
    frames = ([0, 1, 2, 722] if mode == "SMOKE" else list(range(N_OUT)))
    outdir = os.path.join(JOB, "frames_smoke" if mode == "SMOKE"
                          else "frames_webgl")
    os.makedirs(outdir, exist_ok=True)
    poses = json.load(open(os.path.join(JOB, "webgl_poses.json")))
    assert len(poses) == N_OUT, f"pose count {len(poses)} != {N_OUT}"

    # server pre-checks (fail fast, not after chrome launch)
    urllib.request.urlopen(VIEWER, timeout=5).read(64)
    rq = urllib.request.Request(PLY_CHECK, method="HEAD")
    urllib.request.urlopen(rq, timeout=5).read(1)
    print("server ok", flush=True)

    proc = subprocess.Popen([
        CHROME, "--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
        "--use-angle=vulkan", f"--remote-debugging-port={PORT}",
        f"--user-data-dir={PROFILE}", f"--window-size={W},{H}",
        "--force-device-scale-factor=1", "--hide-scrollbars", "--mute-audio",
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(
                    f"http://127.0.0.1:{PORT}/json/version", timeout=2).read()
                break
            except Exception:
                time.sleep(0.5)
        else:
            sys.exit("chrome devtools never came up")
        targets = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{PORT}/json/list", timeout=5))
        page = next(t for t in targets if t["type"] == "page")

        async with websockets.connect(page["webSocketDebuggerUrl"],
                                      max_size=None) as ws:
            mid = [0]

            async def cdp(method, params=None):
                mid[0] += 1
                i = mid[0]
                await ws.send(json.dumps(
                    {"id": i, "method": method, "params": params or {}}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == i:
                        if "error" in m:
                            raise RuntimeError(f"{method}: {m['error']}")
                        return m.get("result", {})

            async def ev(expr, await_promise=False, timeout=None):
                kw = {"expression": expr, "returnByValue": True}
                if await_promise:
                    kw["awaitPromise"] = True

                async def _go():
                    r = await cdp("Runtime.evaluate", kw)
                    return r.get("result", {}).get("value")
                return (await asyncio.wait_for(_go(), timeout)
                        if timeout else await _go())

            await cdp("Page.enable")
            # Pin the viewport to exactly WxH: headless=new honored
            # --window-size=1920,1080 with a 1920x937 layout viewport (odd
            # height -> libx264 yuv420p encoder-open failure; wider aspect ->
            # horizontal FOV drift from the 16:9 source). With the override,
            # innerHeight is exact, so resize()'s fv = fy*H/2160 reproduces
            # the source projection scale (2*fv/1920 == 2*834.82/3840).
            await cdp("Emulation.setDeviceMetricsOverride",
                      {"width": W, "height": H, "deviceScaleFactor": 1,
                       "mobile": False})
            await cdp("Page.addScriptToEvaluateOnNewDocument",
                      {"source": WRAPPER})
            # Hash pose deliberately != frame 0's pose: runSort skips identical
            # views (lastProj compare), so a zero-delta first frame would never
            # re-sort and the sync wait would hang.
            hash_pose = json.dumps(poses[995], separators=(",", ":"))
            await cdp("Page.navigate",
                      {"url": VIEWER + "#" + urllib.parse.quote(hash_pose,
                                                                safe="")})

            t0 = time.time()
            ready = False
            while time.time() - t0 < 300:
                st = await ev("(()=>{const s=document.getElementById('spinner');"
                              "return s?s.style.display:'missing'})()")
                if st == "none":
                    ready = True
                    break
                await asyncio.sleep(2)
            if not ready:
                sys.exit("viewer not ready in 300s (spinner still visible)")
            print(f"viewer ready in {time.time() - t0:.0f}s", flush=True)

            np_ = await ev("window.__poses = "
                           + json.dumps(poses, separators=(",", ":"))
                           + "; window.__poses.length")
            assert np_ == N_OUT, f"pose injection failed: {np_}"
            print("poses injected", flush=True)

            # The interpolated tail clamps to the final camera: consecutive
            # identical poses produce no view delta, so the (correctly) skipping
            # sort guard never fires -> settle-wait instead of sort-wait.
            static = {i for i in range(1, N_OUT) if poses[i] == poses[i - 1]}
            done = 0
            t_start = time.time()
            for i in frames:
                out_path = os.path.join(outdir, f"frame_{i:05d}.jpg")
                if os.path.exists(out_path) and os.path.getsize(out_path) > 1000:
                    continue
                s0 = await ev("window.__sorts || 0")
                await ev(f"viewMatrix = window.__poses[{i}]; 1")
                if i in static:
                    await asyncio.sleep(0.25)
                    sort_dt = 0.0
                else:
                    t0 = time.time()
                    ok = False
                    while time.time() - t0 < 30:
                        if await ev("window.__sorts || 0") > s0:
                            ok = True
                            break
                        await asyncio.sleep(0.08)
                    if not ok:
                        diag = await ev(
                            "JSON.stringify({sorts: window.__sorts || 0,"
                            " raf: window.__raf || 0})")
                        raise RuntimeError(
                            f"sort timeout at frame {i}: {diag}")
                    sort_dt = time.time() - t0
                try:
                    await ev("new Promise(r => requestAnimationFrame("
                             "() => requestAnimationFrame(r)))",
                             await_promise=True, timeout=10)
                except Exception:
                    print(f"  warn: rAF wait failed at {i}; capturing anyway",
                          flush=True)
                shot = await cdp("Page.captureScreenshot",
                                 {"format": "jpeg", "quality": 92})
                with open(out_path, "wb") as fh:
                    fh.write(base64.b64decode(shot["data"]))
                done += 1
                if done % 48 == 0 or mode == "SMOKE":
                    el = time.time() - t_start
                    rate = done / el if el else 0.0
                    eta = (len(frames) - done) / rate if rate else 0.0
                    print(f"frame {i} done={done}/{len(frames)} "
                          f"sort={sort_dt:.2f}s rate={rate:.2f}f/s "
                          f"eta={eta / 60:.1f}min", flush=True)
            print(f"CAPTURE_DONE mode={mode} frames={done} "
                  f"elapsed={(time.time() - t_start) / 60:.1f}min", flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    asyncio.run(main())
