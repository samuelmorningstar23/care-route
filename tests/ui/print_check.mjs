// Renders the route and a record with print styles, for a visual check.
import { createRequire } from "module";
import { fileURLToPath } from "url";
const require = createRequire(new URL("../../src/frontend/package.json", import.meta.url));
const { chromium } = require("playwright-core");
const BASE = process.env.UI_BASE || "http://localhost:5181";
const OUT = fileURLToPath(new URL("./shots/", import.meta.url));
const b = await chromium.launch({ channel: "chrome", headless: true });
const p = await b.newPage({ viewport: { width: 794, height: 1123 } });
await p.goto(BASE + "/"); await p.fill("#q", "dialysis for my mother"); await p.click("button.btn-main"); await p.waitForSelector(".route");
await p.emulateMedia({ media: "print", reducedMotion: "reduce" });
await p.screenshot({ path: OUT + "print-route-en.png", fullPage: true });
await p.goto(BASE + "/record/fx-ap-dialysis-pension"); await p.waitForSelector(".record");
await p.screenshot({ path: OUT + "print-record-en.png", fullPage: true });
await b.close();
console.log("print shots saved");
