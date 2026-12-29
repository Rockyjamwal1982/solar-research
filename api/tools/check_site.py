"""Opens the built site in Chrome: every page on a phone and a computer screen, then the server's calculations repeated in the browser.
python -m tools.check_site <site folder> <cases.json> [screenshot folder]"""
import asyncio, functools, http.server, json, math, os, sys, threading, time
from playwright.async_api import async_playwright
SITE, CASES, SHOTS = sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None; BASE = os.environ.get("BASE", "http://127.0.0.1:8097/any/folder/")
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(*a): pass
    def translate_path(s, p): return super().translate_path(p.replace("/any/folder/", "/", 1))
M = "overview cycle-monitor sunspots flares cmes solar-wind geomagnetic planets solar-system configurations classical matrix lab hypotheses history timeline repository reports sources admin".split()
def diff(a, b, at=""):
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str):
        if isinstance(a, str) and isinstance(b, str) and len(a) > 18 and a[4] == "-" and a[10] == "T":
            import datetime as d
            return None if abs((d.datetime.fromisoformat(a) - d.datetime.fromisoformat(b)).total_seconds()) < 90 else f"{at}: {a} / {b}"
        return None if a == b else f"{at}: {a} / {b}"
    if "null_histogram" in at and isinstance(a, int): return None if abs(a - b) <= 3 else f"{at}: {a} / {b}"
    if isinstance(a, (int, float)): return None if math.isclose(a, b, rel_tol=2e-4, abs_tol=1e-9) or (abs(a - b) < 1e-5 and "separation" in at) or (abs(a - b) < 1e-3 and at.endswith((".p", ".p_adjusted"))) else f"{at}: {a} / {b}"
    if isinstance(a, list): return f"{at}: {len(a)} / {len(b)} items" if len(a) != len(b) else next((x for i, (p, q) in enumerate(zip(a, b)) if (x := diff(p, q, f"{at}[{i}]"))), None)
    return next((x for k in a if (x := (diff(a[k], b[k], f"{at}.{k}") if k in b else f"{at}.{k} is missing"))), None)
RUN = """async cases => { const m = await (await fetch('data/manifest.json')).json(), w = new Worker('calc-worker.js', {type:'module'}), out = [], t0 = performance.now(); let first = 0;
 w.postMessage({start:{data:new URL('data/', location.href).href, build:m.build, python:m.python, swe:new URL('swe/src/swisseph.js', location.href).href}});
 for (let i = 0; i < cases.length; i++) { const t = performance.now(); w.postMessage({id:i, path:cases[i][0], body:JSON.stringify(cases[i][1])}); const r = await new Promise((ok, no) => { w.onmessage = e => { if (e.data.fatal) no(e.data.fatal); if (e.data.id === i) ok(e.data.reply); }; w.onerror = e => no(e.message); }); if (!i) first = t - t0; out.push([r, Math.round(performance.now() - t)]); } return out; }"""
async def main():
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8097), functools.partial(H, directory=SITE)).serve_forever, daemon=True).start(); bad = 0
    async with async_playwright() as p:
        px = os.environ.get("HTTPS_PROXY"); ex = os.environ.get("CHROME", "/usr/bin/google-chrome"); b = await p.chromium.launch(executable_path=ex if os.path.exists(ex) else None, args=["--no-sandbox"], **({"proxy": dict(server=px, bypass="127.0.0.1")} if px else {}))
        for name, o in {} .items() if os.environ.get("ONLY_CALC") else dict(phone=dict(viewport=dict(width=390, height=844), is_mobile=True, has_touch=True), desk=dict(viewport=dict(width=1440, height=900))).items():
            c = await b.new_context(**o); pg = await c.new_page(); er = []; pg.on("pageerror", lambda e: er.append(str(e)[:200])); pg.on("response", lambda r: er.append(f"{r.status} {r.url}") if r.status >= 400 and r.url.startswith(BASE) else None)
            await pg.goto(BASE)
            for m in M:
                await pg.evaluate(f"location.hash='{m}'"); await pg.wait_for_timeout(500)
                try: await pg.wait_for_function("!/Loading data|Loading the calc|Calculating|Comparing…|Searching…/.test(document.body.innerText)", timeout=60000)
                except Exception: er.append("still loading: " + (await pg.evaluate("document.body.innerText.match(/.*(Loading|Calculating|Comparing|Searching).*/)?.[0]") or ""))
                await pg.wait_for_timeout(500); w = await pg.evaluate("document.documentElement.scrollWidth"); al = await pg.evaluate("[...document.querySelectorAll('[role=alert]')].map(x=>x.innerText).join(' | ')")
                if w > o["viewport"]["width"] or er or al: bad += 1; print("PROBLEM", name, m, w, er[:3], al)
                er.clear()
                if SHOTS: await pg.screenshot(path=f"{SHOTS}/{name}-{m}.png", full_page=True)
            print(name, "pages checked"); await c.close()
        C = json.load(open(CASES))["post"]; pg = await (await b.new_context()).new_page(); await pg.goto(BASE); t = time.time(); R = await pg.evaluate(RUN, [[x[0], x[1]] for x in C]); print(f"calculator: first answer after {R[0][1] / 1000:.0f} s, then {sum(r[1] for r in R[1:]) / len(R[1:]) / 1000:.1f} s on average, longest {max(r[1] for r in R[1:]) / 1000:.1f} s")
        for (path, body, want), (got, ms) in zip(C, R):
            if "error" in want or "error" in got: d = None if want.get("error") == got.get("error") else f"{want.get('error')} / {got.get('error')} {got.get('detail', '')[-600:]}"
            else: g = got["ok"]; a, z = (want["result"], g["result"]) if path == "/lab" else (want, g); d = diff(a, z)
            if d: bad += 1
            print("same" if not d else "DIFFERENT", path, body.get("method", ""), body.get("variable", body.get("config", {}).get("kind")), f"{ms} ms", d or "")
        await b.close()
    print("problems:", bad); sys.exit(bool(bad))
asyncio.run(main())
