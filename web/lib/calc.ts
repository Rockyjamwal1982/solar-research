/** Runs the platform's own Python tests inside the browser, in a separate worker so the page stays responsive. */
import { manifest, root } from "./files";
let w: Worker | null = null, id = 0; const wait = new Map<number, { ok: (v: any) => void; no: (e: Error) => void }>(); const ears = new Set<(s: string) => void>(); let note = "";
const say = (s: string) => { note = s; ears.forEach(f => f(s)); };
export const onCalc = (f: (s: string) => void) => { ears.add(f); f(note); return () => { ears.delete(f); }; };
function stop(m: string) { w?.terminate(); w = null; say(""); wait.forEach(x => x.no(new Error(m))); wait.clear(); }
export async function calculate(path: string, body: any): Promise<any> {
  const m = await manifest();
  if (!w) { w = new Worker(new URL("calc-worker.js?v=" + m.build, document.baseURI), { type: "module" }); w.onmessage = e => { const d = e.data; if (d.note !== undefined) return say(d.note); if (d.fatal) return stop("The calculator could not start. It needs an internet connection the first time and a current browser."); const x = wait.get(d.id); wait.delete(d.id); if (!wait.size) say(""); d.reply.error ? x?.no(new Error(d.reply.error)) : x?.ok(d.reply.ok); }; w.onerror = () => stop("The calculator could not start in this browser."); w.postMessage({ start: { data: root(), build: m.build, python: m.python, swe: new URL("swe/src/swisseph.js", document.baseURI).href } }); }
  const k = ++id; return new Promise((ok, no) => { wait.set(k, { ok, no }); w!.postMessage({ id: k, path, body: JSON.stringify(body) }); });
}
