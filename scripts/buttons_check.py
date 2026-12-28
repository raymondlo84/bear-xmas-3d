"""E2E: verify Play/Reset flythrough controls on the live demo.

Loads viewer.html, waits for the scene, then:
  1. buttons exist
  2. click Play -> camid shows 'fly N', button says Pause, N advances
  3. synthetic pointerdown on canvas pauses the fly (button reverts)
  4. click Reset -> camid cleared, button says Play
Screenshots before/after for vision check.
"""
import asyncio, json, base64, subprocess, time, urllib.request
import websockets

CHROME = "/home/nvidia/.cache/ms-playwright/chromium-1243/chrome-linux-arm64/chrome"
PORT = 9337
PROFILE = "/tmp/buttons_check_profile"
URL = "https://raymondlo84.github.io/bear-xmas-3d/viewer.html"
S = "/home/nvidia/.hermes/profiles/miniray/cache/scratch"


async def main():
    proc = subprocess.Popen(
        [CHROME, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
         "--headless=new", "--use-angle=vulkan", "--no-sandbox",
         "--disable-gpu-sandbox", "--window-size=1280,720",
         "--force-device-scale-factor=1", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tabs = None
    for _ in range(30):
        try:
            tabs = json.load(urllib.request.urlopen(
                f"http://127.0.0.1:{PORT}/json", timeout=2))
            if tabs:
                break
        except Exception:
            pass
        time.sleep(1)
    if not tabs:
        print("NO_TABS")
        proc.terminate()
        return
    async with websockets.connect(tabs[0]["webSocketDebuggerUrl"],
                                  max_size=64 * 1024 * 1024) as ws:
        mid = 0

        async def cmd(method, **params):
            nonlocal mid
            mid += 1
            await ws.send(json.dumps({"id": mid, "method": method,
                                      "params": params}))
            while True:
                m = json.loads(await ws.recv())
                if m.get("id") == mid:
                    return m.get("result", {})

        async def ev(expr):
            r = await cmd("Runtime.evaluate", expression=expr,
                          returnByValue=True)
            return r.get("result", {}).get("value")

        async def shot(name):
            r = await cmd("Page.captureScreenshot", format="png")
            if r.get("data"):
                with open(f"{S}/{name}", "wb") as f:
                    f.write(base64.b64decode(r["data"]))
                print("saved", name)

        await cmd("Page.enable")
        await cmd("Page.navigate", url=URL)
        # wait for scene (dl-label hidden = first splat frame drawn)
        loaded = False
        for i in range(40):
            await asyncio.sleep(3)
            disp = await ev("(document.getElementById('dl-label')||{})"
                            ".style?.display||''")
            if disp == "none":
                loaded = True
                print(f"scene loaded at t={3*(i+1)}s")
                break
        if not loaded:
            print("SCENE NEVER LOADED")
            await shot("buttons_fail.png")
            proc.terminate()
            return
        await shot("buttons_loaded.png")
        print("buttons:", await ev(
            "JSON.stringify({play: !!document.getElementById('playBtn'),"
            " reset: !!document.getElementById('resetBtn')})"))
        # 2. click Play
        await ev("document.getElementById('playBtn').click()")
        await asyncio.sleep(4)
        cam1 = await ev("(document.getElementById('camid')||{}).textContent||''")
        txt1 = await ev("document.getElementById('playBtn').innerText")
        print(f"after play 4s: camid={cam1!r} btn={txt1!r}")
        await shot("buttons_flying.png")
        await asyncio.sleep(3)
        cam2 = await ev("(document.getElementById('camid')||{}).textContent||''")
        print(f"after play 7s: camid={cam2!r} (should advance ~27)")
        # 3. manual input pauses
        await ev("document.body.dispatchEvent(new PointerEvent("
                 "'pointerdown', {bubbles: true}))")
        await asyncio.sleep(1)
        cam3 = await ev("(document.getElementById('camid')||{}).textContent||''")
        txt3 = await ev("document.getElementById('playBtn').innerText")
        await asyncio.sleep(2)
        cam4 = await ev("(document.getElementById('camid')||{}).textContent||''")
        print(f"after pointerdown: btn={txt3!r} camid frozen: "
              f"{cam3!r} -> {cam4!r} (should be equal)")
        # 4. Reset
        await ev("document.getElementById('resetBtn').click()")
        await asyncio.sleep(1)
        camr = await ev("(document.getElementById('camid')||{}).textContent||''")
        txtr = await ev("document.getElementById('playBtn').innerText")
        print(f"after reset: camid={camr!r} btn={txtr!r}")
        await shot("buttons_reset.png")
    proc.terminate()


asyncio.run(main())
