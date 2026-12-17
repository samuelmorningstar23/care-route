// Screenshots of every page and state, three languages, three sizes.
// Needs: mock_server.py on 8012 and the dev server on 5181 started with API_PORT=8012.
// UI_BASE, SIZES, LANGS and OUT_DIR (folder ending in /) can be set from the environment.
import { createRequire } from "module";
import { fileURLToPath } from "url";
const require = createRequire(new URL("../../src/frontend/package.json", import.meta.url));
const { chromium } = require("playwright-core");

const BASE = process.env.UI_BASE || "http://localhost:5181";
const OUT = (process.env.OUT_DIR || fileURLToPath(new URL("./shots/", import.meta.url)));
const SIZES = (process.env.SIZES || "360x780,768x1024,1440x900").split(",").map((s) => s.split("x").map(Number));
// Languages whose interface file is not in the build yet fall back to English text with that
// language's records and board line, which is still worth a look.
const LANGS = (process.env.LANGS || "en,hi,te,ta,bn,ur,sat,mni").split(",");

async function ask(page, text) {
  await page.goto(BASE + "/");
  await page.fill("#q", text);
  await page.click("button.btn-main");
}

const browser = await chromium.launch({ channel: "chrome", headless: true });
for (const lang of LANGS) {
  for (const [w, h] of SIZES) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, reducedMotion: "reduce" });
    await ctx.addInitScript((l) => localStorage.setItem("careroute.lang", l), lang);
    const page = await ctx.newPage();
    const shot = async (name, full = true) => {
      await page.waitForTimeout(250);
      await page.screenshot({ path: `${OUT}${name}-${lang}-${w}.png`, fullPage: full });
    };
    await page.goto(BASE + "/"); await page.waitForSelector(".examples button"); await shot("home", false);
    await ask(page, "My mother needs dialysis and we live in a small town"); await page.waitForSelector(".route"); await shot("results");
    await ask(page, "pizza near me"); await page.waitForSelector(".state-panel.none"); await shot("nomatch");
    await ask(page, "offline dialysis"); await page.waitForSelector(".state-panel.off"); await shot("offline");
    await ask(page, "recorded dialysis 9876543210"); await page.waitForSelector(".tag-recorded"); await shot("recorded");
    await page.route("**/api/search", () => {});
    await ask(page, "dialysis"); await page.waitForSelector(".waiting"); await shot("waiting", false);
    await page.unroute("**/api/search");
    await page.goto(BASE + "/record/fx-ap-dialysis-pension"); await page.waitForSelector(".record"); await shot("record");
    await page.goto(BASE + "/record/fx-in-cancer-fund"); await page.waitForSelector(".record"); await shot("record-untranslated");
    await page.goto(BASE + "/records"); await page.waitForSelector(".rec-list"); await shot("records");
    await page.goto(BASE + "/about"); await page.waitForSelector(".about section"); await page.waitForTimeout(300); await shot("about");
    await ctx.close();
    console.log("done", lang, w);
  }
}
await browser.close();
