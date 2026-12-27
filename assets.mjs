import { cpSync, mkdirSync } from "node:fs";
mkdirSync("public", { recursive: true });
for (const file of [
  "index.html",
  "studio.css",
  "aurora.webp",
  "orion.png",
  "mark.svg",
  "manrope.woff2",
  "manrope-LICENSE.txt",
  "dist",
  "santatracker",
  "horizon-holidays.js",
  "horizon-holidays.css",
])
  cpSync(file, "public/" + file, { recursive: true });
