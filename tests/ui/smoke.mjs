// Smoke test of the interface against the fixture mock API.
// Start: .venv/bin/python tests/ui/mock_server.py 8012  and  (cd src/frontend && API_PORT=8012 npx vite --port 5181)
// Run:   node tests/ui/smoke.mjs
import { createRequire } from "module";
const require = createRequire(new URL("../../src/frontend/package.json", import.meta.url));
const { chromium } = require("playwright-core");

const BASE = process.env.UI_BASE || "http://localhost:5181";
let failures = 0;
const ok = (name, cond, extra = "") => { console.log((cond ? "PASS " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) failures++; };

const browser = await chromium.launch({ channel: "chrome", headless: true });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const page = await ctx.newPage();
const consoleErrors = [];
page.on("console", (m) => { if (m.type() === "error" && !/503|Service Unavailable|404/.test(m.text())) consoleErrors.push(m.text()); });
page.on("pageerror", (e) => consoleErrors.push(String(e)));

// 1. Search from a departure-board example
await page.goto(BASE + "/");
await page.click('.strip button[lang="en"]'); await page.waitForTimeout(150);
await page.locator(".departures button").first().click();
await page.waitForSelector(".route", { timeout: 8000 });
ok("example search shows the four stops", (await page.locator(".route > li").count()) === 4);
ok("four-stop bar shown", (await page.locator(".stopnav li").count()) === 4);
ok("question text is not in the URL", !/dialysis|mother/i.test(page.url()), page.url());
ok("scores shown in matches", /\d\.\d\d/.test(await page.locator(".matches").innerText()));
ok("notice shown with results", (await page.locator(".notice").first().innerText()).includes("information retrieval prototype"));
ok("emergency line shown", (await page.locator(".sos").innerText()).includes("108"));

// 2. Reload keeps the results
await page.reload();
await page.waitForSelector(".route", { timeout: 8000 });
ok("results survive reload", (await page.locator(".route > li").count()) === 4);

// 3. Language strip: switching on the results page keeps the results, band keeps several scripts
await page.click('.strip button[lang="te"]'); await page.waitForTimeout(250);
ok("html lang becomes te", (await page.getAttribute("html", "lang")) === "te");
ok("results kept after switching language", (await page.locator(".route > li").count()) === 4);
ok("stop name in Telugu", (await page.locator(".stop-pay h2").innerText()).includes("ఎవరు చెల్లిస్తారు"));
ok("record text in Telugu", /[\u0C00-\u0C7F]/.test(await page.locator(".hit-title").first().innerText()));
const bandText = await page.locator(".band").innerText();
ok("band shows several scripts", /[\u0C00-\u0C7F]/.test(bandText) && /[A-Z]/.test(bandText), bandText.slice(0, 80));
await page.click('.strip button[lang="hi"]'); await page.waitForTimeout(250);
ok("stop name in Hindi", (await page.locator(".stop-pay h2").innerText()).includes("खर्च कौन उठाएगा"));
ok("strip names languages in their own scripts", (await page.locator(".strip button[lang]").count()) >= 3 && (await page.locator('.strip button[lang="hi"]').innerText()).trim() === "हिन्दी");
ok("strip marks the chosen language", (await page.locator('.strip button[lang="hi"]').getAttribute("aria-current")) === "true");
if (await page.locator('.strip button[lang="ur"]').count()) {
  await page.click('.strip button[lang="ur"]'); await page.waitForTimeout(250);
  ok("Urdu sets dir=rtl on the page", (await page.getAttribute("html", "dir")) === "rtl");
}
await page.click('.strip button[lang="en"]'); await page.waitForTimeout(250);
ok("English sets dir=ltr again", (await page.getAttribute("html", "dir")) === "ltr");

// 3b. Four-stop bar jumps to a stop and marks it
await page.click(".stopnav li:nth-child(4) a"); await page.waitForTimeout(900);
ok("stop bar marks the stop it jumped to", (await page.locator(".stopnav li:nth-child(4)").getAttribute("class")).includes("is-at"));
await page.evaluate(() => window.scrollTo(0, 0)); await page.waitForTimeout(200);

// 4. Filters (inside the folding panel)
await page.click(".filters summary");
await page.selectOption(".filters select >> nth=0", "call");
await page.waitForFunction(() => document.querySelectorAll(".stop-pay .hit").length === 0, null, { timeout: 8000 });
ok("stop filter narrows the route", (await page.locator(".stop-call .hit").count()) > 0 && (await page.locator(".stop-pay .hit").count()) === 0);
await page.click("text=Clear filters");
await page.waitForSelector(".stop-pay .hit", { timeout: 8000 });
ok("clear filters restores", (await page.locator(".stop-pay .hit").count()) > 0);

// 5. Feedback
await page.locator(".hit .feedback button").first().click();
await page.waitForSelector(".fb-status.ok", { timeout: 5000 });
ok("feedback saved", (await page.locator(".fb-status.ok").first().innerText()).length > 0);

// 6. Open a record, then go back
await page.locator(".hit-title a").first().click();
await page.waitForSelector(".record", { timeout: 8000 });
ok("record page shows source link and checked date", /Checked/.test(await page.locator("main").innerText()));
ok("record page has confirm checklist", (await page.locator(".confirm input[type=checkbox]").count()) === 4);
await page.goBack();
await page.waitForSelector(".route", { timeout: 8000 });
ok("back returns to the route", page.url().includes("r="));

// 7. No close match
await page.goto(BASE + "/");
await page.fill("#q", "pizza near me");
await page.click("button.btn-main");
await page.waitForSelector(".state-panel.none", { timeout: 8000 });
ok("no-match state with 108 and 104", (await page.locator('.state-panel.none a[href="tel:108"]').count()) === 1 && (await page.locator('.state-panel.none a[href="tel:104"]').count()) === 1);
ok("no-match band text", (await page.locator(".band").innerText()).toLowerCase().includes("no close match"));

// 8. Not connected
await page.goto(BASE + "/");
await page.fill("#q", "offline dialysis");
await page.click("button.btn-main");
await page.waitForSelector(".state-panel.off", { timeout: 8000 });
ok("not-connected state links to the record list", (await page.locator('.state-panel.off a[href="/records"]').count()) === 1);

// 9. Records page filters
await page.goto(BASE + "/records");
await page.waitForSelector(".rec-list");
const before = await page.locator(".rec-list > li").count();
await page.goto(BASE + "/records?stop=call"); // the records page is styled separately; filter through its URL
await page.waitForSelector(".rec-list");
await page.waitForFunction((n) => document.querySelectorAll(".rec-list > li").length < n, before, { timeout: 5000 });
ok("records list filters by stop", (await page.locator(".rec-list > li").count()) < before);

// 10. Keyboard only: tab to the box, type, submit with Enter on the button
await page.goto(BASE + "/");
await page.waitForSelector(".departures button");
// The page follows the language typed, and stays put for Roman letters.
await page.fill("#q", "என் அம்மாவுக்கு டயாலிசிஸ் வேண்டும்"); await page.waitForTimeout(900);
ok("typing Tamil turns the page to Tamil", (await page.getAttribute("html", "lang")) === "ta");
await page.fill("#q", ""); await page.click('.strip button[lang="en"]'); await page.waitForTimeout(250);
await page.fill("#q", "meri maa ko dialysis chahiye"); await page.waitForTimeout(900);
ok("Roman letters do not switch the page", (await page.getAttribute("html", "lang")) === "en");
await page.fill("#q", "");
await page.goto(BASE + "/"); await page.waitForSelector(".departures button");
let reached = false;
await page.keyboard.press("Tab");
ok("first Tab reaches the skip link", await page.evaluate(() => document.activeElement?.classList.contains("skip")));
for (let i = 0; i < 60; i++) { await page.keyboard.press("Tab"); if (await page.evaluate(() => document.activeElement?.id === "q")) { reached = true; break; } }
ok("keyboard reaches the question box", reached);
await page.keyboard.type("dialysis support for my mother");
let onButton = false;
for (let i = 0; i < 6; i++) { await page.keyboard.press("Tab"); if (await page.evaluate(() => document.activeElement?.classList.contains("btn-main"))) { onButton = true; break; } }
ok("keyboard reaches Find the route", onButton);
const ring = await page.evaluate(() => { const c = getComputedStyle(document.activeElement); return c.outlineStyle + " " + c.outlineWidth + " " + c.boxShadow; });
ok("focus ring visible", !/^none/.test(ring) || !ring.endsWith("none"), ring);
await page.keyboard.press("Enter");
await page.waitForSelector(".route", { timeout: 8000 });
ok("keyboard search works", true);

// 11. No horizontal scroll at 360px on every page
const small = await browser.newContext({ viewport: { width: 360, height: 740 } });
const sp = await small.newPage();
sp.on("pageerror", (e) => consoleErrors.push(String(e)));
for (const path of ["/", "/records", "/about", "/record/fx-ap-dialysis-pension"]) {
  await sp.goto(BASE + path); await sp.waitForTimeout(600);
  const over = await sp.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  ok("no horizontal scroll at 360px on " + path, over <= 0, "overflow " + over);
}
await sp.goto(BASE + "/"); await sp.fill("#q", "dialysis"); await sp.click("button.btn-main"); await sp.waitForSelector(".route");
await sp.waitForTimeout(800);
const over2 = await sp.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
ok("no horizontal scroll at 360px on results", over2 <= 0, "overflow " + over2);

ok("no console errors", consoleErrors.length === 0, consoleErrors.join(" | "));
await browser.close();
console.log(failures ? `${failures} check(s) failed` : "all checks passed");
process.exit(failures ? 1 : 0);
