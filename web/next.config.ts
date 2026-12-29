import type { NextConfig } from "next";
const stat = process.env.NEXT_PUBLIC_STATIC === "1";      // the version without a server: plain files that work at any address or in any folder
const c: NextConfig = stat
  ? { output: "export", assetPrefix: "./", images: { unoptimized: true }, distDir: ".next-static" }
  : { output: "standalone", async rewrites() { const t = process.env.API_INTERNAL_URL || "http://localhost:8000"; return [{ source: "/api/:p*", destination: `${t}/api/:p*` }]; } };
export default { ...c, poweredByHeader: false, reactStrictMode: true } as NextConfig;
