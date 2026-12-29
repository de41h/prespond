import { fileURLToPath } from "node:url";
import svelte from "@astrojs/svelte";
import { defineConfig, fontProviders } from "astro/config";

const SCRIPTS = {
  Latin: "latin",
  Devanagari: "devanagari",
  Bangla: "bengali",
  Gujarati: "gujarati",
  Gurmukhi: "gurmukhi",
  Kannada: "kannada",
  Malayalam: "malayalam",
  Odia: "oriya",
  Tamil: "tamil",
  Telugu: "telugu",
};

export default defineConfig({
  site: "https://prespond.dxxxh.duckdns.org",
  integrations: [svelte()],
  devToolbar: { enabled: false },
  fonts: Object.entries(SCRIPTS).map(([script, subset]) => ({
    provider: fontProviders.google(),
    name: `Anek ${script}`,
    cssVariable: `--anek-${script.toLowerCase()}`,
    weights: ["400 800"],
    styles: ["normal"],
    subsets: [subset],
    fallbacks: [],
  })),
  vite: {
    // Pipecat bundles Daily's 275 KB video SDK, which our own media manager never uses.
    resolve: { alias: { "@daily-co/daily-js": fileURLToPath(new URL("./src/no-daily.js", import.meta.url)) } },
    server: { proxy: { "/api": { target: "http://localhost:8000", ws: true } } },
    optimizeDeps: { include: ["@pipecat-ai/client-js", "@pipecat-ai/websocket-transport"] },
  },
});
