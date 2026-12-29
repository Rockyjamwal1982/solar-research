"use client";
import { useCallback, useEffect, useRef, useState } from "react"; import { staticCall } from "./static"; import { live } from "./feeds";
/** True in the version that runs from published files without a server. */
export const STATIC = process.env.NEXT_PUBLIC_STATIC === "1";
export const today = () => new Date().toISOString().slice(0, 10);
export const addDays = (d: string, n: number) => new Date(Date.parse(d + "T00:00:00Z") + n * 864e5).toISOString().slice(0, 10);
export class ApiError extends Error { constructor(m: string, public status: number) { super(m); } }
export async function call(method: string, path: string, body?: unknown): Promise<any> {
  if (STATIC) { try { return await staticCall(method, path, body); } catch (e: any) { throw new ApiError(e.message, 0); } }
  const b = body === undefined ? undefined : JSON.stringify(body);
  let r: Response;
  try { r = await fetch("/api" + path, { method, body: b, credentials: "same-origin", headers: { ...(b ? { "Content-Type": "application/json" } : {}), "X-VSO": "1" } }); }
  catch { throw new ApiError("The observatory server cannot be reached. Check your connection and try again.", 0); }
  const j = await r.json().catch(() => null);
  if (!r.ok) { const d = j?.detail; throw new ApiError(typeof d === "string" ? d : Array.isArray(d) ? d.map((x: any) => `${x.loc?.at(-1)}: ${x.msg}`).join(". ") : `Request failed (${r.status})`, r.status); }
  return j;
}
export function useGet<T = any>(path: string | null) {
  const [s, set] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: !!path }); const [n, bump] = useState(0); const last = useRef("");
  useEffect(() => { if (!path) return; let on = true; last.current = path; set(p => ({ ...p, loading: true, error: undefined })); (STATIC && path === "/live" ? live(d => on && set({ data: Object.keys(d).length ? d : undefined, loading: true })) : call("GET", path)).then(d => on && set({ data: d, loading: false }), e => on && set({ error: e.message, loading: false })); return () => { on = false; }; }, [path, n]);
  return { ...s, reload: useCallback(() => bump(x => x + 1), []) };
}
export function usePost<T = any>() {
  const [s, set] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: false }); const id = useRef(0);
  const run = useCallback(async (path: string, body?: unknown, method = "POST") => { const k = ++id.current; set(p => ({ data: p.data, loading: true })); try { const d = await call(method, path, body ?? {}); if (k === id.current) set({ data: d, loading: false }); return d as T; } catch (e: any) { if (k === id.current) set({ error: e.message, loading: false }); return undefined; } }, []);
  return { ...s, run };
}
