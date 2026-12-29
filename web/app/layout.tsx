import "@fontsource-variable/source-sans-3";
import "@fontsource-variable/cormorant-garamond";
import "@fontsource/noto-serif-devanagari/400.css";
import "./globals.css";
import type { Metadata, Viewport } from "next";
export const metadata: Metadata = { title: "Solar Cycle & Geomagnetic Research | VedicSiddhanta", description: "Research observatory for Solar Cycles 20–25: observed solar and geomagnetic data, planetary calculations and statistical tests. Project VS-PR-2026-002." };
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#071A33" };
export default function L({ children }: { children: React.ReactNode }) { return <html lang="en"><body>{children}</body></html>; }
