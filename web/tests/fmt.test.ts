import { describe, expect, it } from "vitest"; import { cls, dms, fd, ft, n, p } from "../lib/fmt"; import { MODULES } from "../lib/modules";
describe("formatting", () => {
  it("never shows a missing value as zero", () => { expect(n(null)).toBe("—"); expect(n(undefined)).toBe("—"); expect(n(0)).toBe("0"); expect(p(null)).toBe("—"); });
  it("converts UTC to IST across midnight", () => { expect(ft("2026-12-29T18:30:00Z", "IST")).toBe("30 Dec 2026, 00:00"); expect(ft("2026-12-29T18:30:00", "UTC")).toBe("29 Dec 2026, 18:30"); });
  it("formats degrees without rounding up to 60 minutes", () => { expect(dms(13.99999)).toBe("13° 59′"); expect(dms(14)).toBe("14° 00′"); });
  it("names GOES classes", () => { expect(cls(1.4e-5)).toBe("M1.4"); expect(cls(4.27e-7)).toBe("B4.3"); expect(cls(2.8e-3)).toBe("X28.0"); });
  it("formats dates and signs", () => { expect(fd("2019-12-01")).toBe("1 Dec 2019"); expect(n(-38, 0)).toBe("−38"); });
});
it("has the 20 modules of the brief with unique addresses", () => { expect(MODULES.length).toBe(20); expect(new Set(MODULES.map(m => m.id)).size).toBe(20); });
