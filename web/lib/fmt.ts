export type TZ = "IST" | "UTC";
const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const norm = (s: string) => /Z|[+-]\d\d:\d\d$/.test(s) ? s : s.length > 10 ? s.replace(" ", "T") + "Z" : s + "T00:00:00Z";
export function fd(s?: string | null) { if (!s) return "—"; const d = new Date(norm(s.slice(0, 10))); return `${d.getUTCDate()} ${M[d.getUTCMonth()]} ${d.getUTCFullYear()}`; }
export function fm(s?: string | null) { if (!s) return "—"; const d = new Date(norm(s.slice(0, 10))); return `${M[d.getUTCMonth()]} ${d.getUTCFullYear()}`; }
export function ft(s: string | null | undefined, tz: TZ, time = true) { if (!s) return "—"; const d = new Date(Date.parse(norm(s)) + (tz === "IST" ? 198e5 : 0)); const p = (n: number) => String(n).padStart(2, "0"); return `${d.getUTCDate()} ${M[d.getUTCMonth()]} ${d.getUTCFullYear()}` + (time ? `, ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}` : ""); }
export function n(x: number | null | undefined, d = 1) { if (x === null || x === undefined || Number.isNaN(x)) return "—"; const v = Object.is(Math.round(x * 10 ** d), -0) ? 0 : x; return v.toLocaleString("en-IN", { minimumFractionDigits: Number.isInteger(x) ? 0 : d, maximumFractionDigits: d }).replace("-", "−"); }
export const p = (x: number | null | undefined) => x === null || x === undefined ? "—" : x < 0.001 ? "< 0.001" : x.toFixed(3);
export const sig = (x: number | null | undefined) => x === null || x === undefined ? "—" : Math.abs(x) >= 100 ? n(x, 0) : Math.abs(x) >= 10 ? n(x, 1) : Math.abs(x) >= 0.095 ? n(x, 2) : n(x, 3);
export const dms = (x: number) => { let m = Math.floor(x * 60 + 1e-6); return `${String(Math.floor(m / 60)).padStart(2, "0")}° ${String(m % 60).padStart(2, "0")}′`; };
export function cls(flux?: number | null) { if (!flux) return "—"; const t: [string, number][] = [["X", 1e-4], ["M", 1e-5], ["C", 1e-6], ["B", 1e-7], ["A", 1e-8]]; const k = t.find(x => flux >= x[1]) ?? t[4]; return k[0] + (flux / k[1]).toFixed(1); }
