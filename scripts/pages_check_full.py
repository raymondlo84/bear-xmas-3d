"""E2E: verify the Pages demo default-loads the FULL 3.57M-splat scene from
the scene-v1 release asset (cross-origin fetch), hardware GL.

Success = download label appears, progresses, and is hidden after the first
splat frame draws. If no label by t=90s, probes CORS directly.
"""
import asyncio, json, base64, subprocess, time, urllib.request
import websockets

CHROME = "/home/nvidia/.cache/ms-playwright/chromium-1243/chrome-linux-arm64/chrome"
PORT = 9335
PROFILE = "/tmp/pages_check_full_profile"
URL = "https://raymondlo84.github.io/bear-xmas-3d/viewer.html"
OUT = "/home/nvidia/.hermes/profiles/miniray/cache/scratch/pages_full_check.png"
ASSET = ("https://raymondlo84.github.io/bear-xmas-3d/"
         "scene_web.ply.000")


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

        await cmd("Page.enable")
        await cmd("Page.navigate", url=URL)
        seen_label = False
        ok = False
        for i in range(150):
            await asyncio.sleep(3)
            label = await ev("(document.getElementById('dl-label')||{})"
                             ".textContent||''")
            disp = await ev("(document.getElementById('dl-label')||{})"
                            ".style?.display||''")
            msg = await ev("(document.getElementById('message')||{})"
                           ".textContent||''")
            if label.strip():
                seen_label = True
            print(f"t={3*(i+1)}s disp={disp!r} label={label!r} msg={msg!r}",
                  flush=True)
            if seen_label and disp == "none":
                ok = True
                print("LABEL HIDDEN -> first splat frame drawn")
                break
            if i == 30 and not seen_label:
                probe = await ev(
                    "fetch(" + json.dumps(ASSET) + ", {mode:'cors',"
                    " credentials:'omit'}).then(r=>{r.body.cancel();"
                    " return 'CORS_OK '+r.status})"
                    ".catch(e=>'FETCH_ERR '+e.message)")
                print("CORS_PROBE:", probe, flush=True)
        rs = await ev("(()=>{const c=document.createElement('canvas');"
                      "const g=c.getContext('webgl');"
                      "const e=g&&g.getExtension('WEBGL_debug_renderer_info');"
                      "return e?g.getParameter(e.UNMASKED_RENDERER_WEBGL)"
                      ":'n/a';})()")
        print("renderer:", rs, "| ok:", ok, flush=True)
        shot = await cmd("Page.captureScreenshot", format="png")
        if shot.get("data"):
            with open(OUT, "wb") as f:
                f.write(base64.b64decode(shot["data"]))
            print("saved", OUT)
    proc.terminate()


asyncio.run(main())
