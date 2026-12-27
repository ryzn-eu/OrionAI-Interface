import { cpSync, mkdirSync } from "node:fs";
cpSync("dist/app.js", "dist/orion.js");
mkdirSync("public", { recursive: true });
mkdirSync("public/dist", { recursive: true });
for (const file of [
  "dist/orion.js",
  "dist/host.js",
  "dist/runtime.js",
  "studio.css",
  "aurora.webp",
  "orion.png",
  "mark.svg",
  "manrope.woff2",
  "manrope-LICENSE.txt",
  "santatracker",
  "horizon-holidays.js",
  "horizon-holidays.css",
])
  cpSync(file, "public/" + file, { recursive: true });
cpSync("index.html", "public/index.html");
