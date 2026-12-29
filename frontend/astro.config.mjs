import { globSync, readFileSync, writeFileSync } from "node:fs";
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

// Lists every script a page needs in its head, so they load together instead of one after another.
const preload = {
  name: "preload",
  hooks: {
    "astro:build:done": ({ dir }) => {
      for (const page of globSync("**/*.html", { cwd: dir })) {
        const file = new URL(page, dir);
        const html = readFileSync(file, "utf8");
        const scripts = new Set(html.match(/\/_astro\/[\w.-]+\.js/g));
        // The set grows as it is read, so this follows imports all the way down.
        for (const script of scripts) {
          for (const [, name] of readFileSync(new URL(`.${script}`, dir), "utf8").matchAll(/from"\.\/([\w.-]+)"/g)) scripts.add(`/_astro/${name}`);
        }
        writeFileSync(file, html.replace("</head>", `${[...scripts].map((script) => `<link rel="modulepreload" href="${script}">`).join("")}</head>`));
      }
    },
  },
};

export default defineConfig({
  site: "https://prespond.dxxxh.duckdns.org",
  integrations: [svelte(), preload],
  devToolbar: { enabled: false },
  build: { inlineStylesheets: "always" },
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
