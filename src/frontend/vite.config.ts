import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "vite";

// No React plugin: esbuild compiles TSX directly, which keeps dependencies short.
declare const process: { env: Record<string, string | undefined> };
const apiPort = process.env.API_PORT || "8010";

// The home board shows one line of every interface file. Collect those lines at build time.
const headlines = () => ({
  name: "careroute-headlines",
  resolveId: (id: string) => (id === "virtual:headlines" ? "\0headlines" : undefined),
  load(id: string) {
    if (id !== "\0headlines") return;
    const dir = path.resolve(import.meta.dirname, "src/i18n");
    const out: Record<string, string> = {};
    for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(".json")).sort()) {
      const t = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
      if (t["q.label"]) out[f.replace(".json", "")] = t["q.label"];
    }
    return "export default " + JSON.stringify(out);
  },
});

export default defineConfig({
  plugins: [headlines()],
  esbuild: { jsx: "automatic", jsxImportSource: "react" },
  server: {
    port: 5181,
    proxy: { "/api": { target: `http://127.0.0.1:${apiPort}`, changeOrigin: false } },
  },
  preview: {
    proxy: { "/api": { target: `http://127.0.0.1:${apiPort}`, changeOrigin: false } },
  },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 900 },
});
