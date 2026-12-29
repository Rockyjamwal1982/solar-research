// Loads Python (Pyodide) and the platform's own test code, then answers one calculation at a time.
const V = "314.0.8", CDN = self.VSO_PYODIDE || `https://cdn.jsdelivr.net/pyodide/v${V}/full/`; let py, ready;
const say = note => postMessage({ note });
async function boot(s) {
  const get = async (n, k = "arrayBuffer") => { const r = await fetch(`${s.data}${n}?v=${s.build}`); if (!r.ok) throw new Error(n); return r[k](); };
  say("Loading the calculator. The first time it downloads about 40 MB, and later visits use the saved copy.");
  const files = Promise.all([get("calc/table.bin"), get("calc/positions.bin"), get("calc/meta.json", "text"), get("py/swisseph.py.txt", "text"), ...[...s.python, "config"].map(n => get(`py/app/${n}.py.txt`, "text"))]);
  const [{ loadPyodide }, { default: SwissEph }] = await Promise.all([import(CDN + "pyodide.mjs"), import(s.swe)]); const swe = new SwissEph(); await swe.initSwissEph();
  py = await loadPyodide({ indexURL: CDN }); await py.loadPackage(["numpy", "pandas", "scipy", "statsmodels"], { messageCallback: () => {} }); py.registerJsModule("vso_swe", { swe });
  const [table, positions, meta, sw, ...mods] = await files; py.FS.mkdirTree("/vso/app"); py.FS.writeFile("/vso/swisseph.py", sw); [...s.python, "config"].forEach((n, i) => py.FS.writeFile(`/vso/app/${n}.py`, mods[i]));
  say("Reading 60 years of daily data."); py.runPython("import sys; sys.path.insert(0, '/vso')"); py.globals.set("_t", new Uint8Array(table)); py.globals.set("_p", new Uint8Array(positions)); py.globals.set("_m", meta);
  py.runPython("from app import browser as _b; _b.setup(_t.to_py(), _p.to_py(), _m); del _t, _p, _m");
}
onmessage = async e => {
  const d = e.data; if (d.start) { ready = boot(d.start); ready.catch(x => { console.error(x); postMessage({ fatal: String(x) }); }); return; }
  try { await ready; } catch { return; }
  say("Calculating."); let reply; try { const f = py.globals.get("_b").reply, t = f(d.path, d.body); reply = JSON.parse(t); } catch (x) { console.error(x); reply = { error: "The calculation stopped with an error.", detail: String(x) }; } postMessage({ id: d.id, reply });
};
