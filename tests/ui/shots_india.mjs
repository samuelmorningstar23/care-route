// All-India screenshots: Tamil, Urdu, Bengali, Santali, Telugu, Hindi, English at 360, 768, 1440.
// Needs mock_server.py and the dev server (API_PORT pointing at the mock). Run from anywhere:
//   UI_BASE=http://localhost:5181 node tests/ui/shots_india.mjs
import { createRequire } from "module";
import { fileURLToPath } from "url";
const require = createRequire(new URL("../../src/frontend/package.json", import.meta.url));
const { chromium } = require("playwright-core");
const BASE = process.env.UI_BASE || "http://localhost:5181";
const OUT = process.env.OUT_DIR || fileURLToPath(new URL("./shots/india/", import.meta.url));
const b = await chromium.launch({ channel: "chrome", headless: true });
const errs = [];
async function go(lang, w, h, fn) {
  const ctx = await b.newContext({ viewport: { width: w, height: h }, reducedMotion: "reduce" });
  await ctx.addInitScript((l) => localStorage.setItem("careroute.lang", l), lang);
  const p = await ctx.newPage(); p.on("console", (m) => m.type() === "error" && errs.push(lang + ": " + m.text())); p.on("pageerror", (e) => errs.push(lang + ": " + e.message));
  await fn(p); await ctx.close();
}
const shot = (p, n, full = false) => p.waitForTimeout(400).then(() => p.screenshot({ path: OUT + n + ".png", fullPage: full }));
await go("ta", 360, 780, async (p) => { await p.goto(BASE + "/"); await p.waitForSelector(".examples button"); await shot(p, "home-ta-360"); await p.click(".lang-btn"); await shot(p, "picker-ta-360"); await p.keyboard.press("Escape"); });
await go("ur", 768, 1024, async (p) => { await p.goto(BASE + "/"); await p.waitForSelector(".examples button"); await shot(p, "home-ur-768"); await p.fill("#q", "dialysis"); await p.click("button.btn-main"); await p.waitForSelector(".route"); await shot(p, "results-ur-768", true); });
await go("bn", 1440, 900, async (p) => { await p.goto(BASE + "/"); await p.waitForSelector(".examples button"); await p.selectOption("select", "WB"); await shot(p, "home-bn-1440"); await p.fill("#q", "dialysis"); await p.click("button.btn-main"); await p.waitForSelector(".route"); await shot(p, "results-bn-1440", true); });
await go("en", 1440, 900, async (p) => { await p.goto(BASE + "/"); await p.waitForSelector(".examples button"); await p.selectOption("select", "TN"); await shot(p, "home-en-TN-1440"); });
await go("te", 360, 780, async (p) => { await p.goto(BASE + "/record/fx-in-pmjay"); await p.waitForSelector(".record"); await shot(p, "record-te-360", true); });
await go("hi", 1440, 900, async (p) => { await p.goto(BASE + "/"); await p.waitForSelector(".examples button"); const ex = p.locator('.examples button[lang="sat"]'); if (await ex.count()) await ex.click(); else await p.locator(".examples button").last().click(); await p.waitForSelector(".route, .state-panel"); await shot(p, "results-hi-sat-1440", true); });
console.log(errs.join("\n") || "no console errors");
await b.close();
