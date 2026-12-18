// Published to GitHub Pages at https://phila-urban-future.github.io/council/ (data.cpuf.org/council/).
// SITE_URL and BASE_PATH override that for local previews or a custom domain.
// Same setup as the Pennsylvania site in phila-urban-future/pa-legislature-data.
import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";

const base = process.env.BASE_PATH ?? "/council";

export default defineConfig({
  site: process.env.SITE_URL ?? "https://phila-urban-future.github.io",
  base,
  trailingSlash: "always",
  outDir: process.env.OUT_DIR ?? "./dist",
  // Shared CSS goes in one cached file instead of inline in each of ~27k pages.
  build: { format: "directory", inlineStylesheets: "never" },
  // sitemap-index.xml lists every page, so search engines find all ~27k bill pages.
  integrations: [sitemap()],
  // Who votes together and the member comparison moved under Stats. Astro doesn't add the base to a
  // redirect's destination, so it's spelled out.
  redirects: { "/votes/": `${base}/stats/votes/`, "/coming-up/": `${base}/agendas/`, "/members/compare/": `${base}/stats/members/` },
});
