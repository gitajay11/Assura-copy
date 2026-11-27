// Spot-check the recording: write a PNG of the video at given seconds -> out/frames/t<seconds>.png
//   node frames.mjs 30 80 130 ...
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const out = path.resolve("out");
const dir = path.join(out, "frames");
fs.mkdirSync(dir, { recursive: true });
const video = path.join(out, "assura_demo.webm");
fs.writeFileSync(path.join(out, "_player.html"),
  `<body style="margin:0;background:#000"><video id="v" src="file:///${video.replace(/\\/g, "/")}" muted width="1280" height="720"></video></body>`);
const browser = await chromium.launch({ channel: "msedge", headless: true });
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
await page.goto("file:///" + path.join(out, "_player.html").replace(/\\/g, "/"));
await page.waitForFunction(() => document.getElementById("v").readyState >= 1);
const dur = await page.evaluate(() => document.getElementById("v").duration);
console.log("duration reported:", dur);
for (const t of process.argv.slice(2).map(Number)) {
  await page.evaluate((t) => new Promise((res) => { const v = document.getElementById("v"); v.onseeked = res; v.currentTime = t; }), t);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(dir, `t${String(t).padStart(3, "0")}.png`) });
}
await browser.close();
