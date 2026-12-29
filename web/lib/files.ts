/** Reads the published data files. Every file is asked for with the build number, so an old copy is never mixed with a new one. */
export const root = () => new URL("data/", document.baseURI).href;
let man: Promise<any> | null = null; const kept = new Map<string, Promise<any>>();
export class DataError extends Error {}
export const manifest = () => man ??= fetch(root() + "manifest.json", { cache: "no-store" }).then(r => { if (!r.ok) throw new DataError("The data files have not been published yet."); return r.json(); }).catch(e => { man = null; throw e instanceof DataError ? e : new DataError("The data files cannot be reached. Check your connection and try again."); });
export async function bytes(name: string): Promise<ArrayBuffer> { const v = (await manifest()).build; const r = await fetch(`${root()}${name}?v=${v}`).catch(() => null); if (!r?.ok) throw new DataError("A data file could not be loaded. Check your connection and try again."); return r.arrayBuffer(); }
export function file(name: string): Promise<any> { let p = kept.get(name); if (!p) { p = bytes(name).then(b => JSON.parse(new TextDecoder().decode(b))); p.catch(() => kept.delete(name)); kept.set(name, p); if (kept.size > 40) kept.delete(kept.keys().next().value!); } return p; }
export type Cols = { n: number; columns: string[]; data: any[][] };
export const col = (t: Cols, k: string) => t.data[t.columns.indexOf(k)];
export const row = (t: Cols, i: number) => Object.fromEntries(t.columns.map((k, j) => [k, t.data[j][i]]));
export async function gunzip(b: ArrayBuffer) { if (typeof DecompressionStream === "undefined") throw new DataError("This browser is too old to open the download files. Please update it."); return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text(); }
