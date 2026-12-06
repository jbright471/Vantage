#!/usr/bin/env node
// Regenerate the public screenshots in docs/screenshots/ from demo mode.
//
// SCREENSHOTS.md used to describe this as a manual ritual, which is why the
// committed images drifted out of date. Run this instead:
//
//   cd frontend && VANTAGE_CONTROL_PLANE_TOKEN=<token> npm run screenshots
//
// It expects a Vantage instance already running with VANTAGE_DEMO_MODE=1 --
// background polling can stay on, since demo mode now supplies its own
// telemetry. Override the target with VANTAGE_SCREENSHOT_URL.
//
// Node, not PowerShell, so it runs on Linux and macOS too.

import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const OUT_DIR = path.join(ROOT, "docs", "screenshots");

const BASE_URL = process.env.VANTAGE_SCREENSHOT_URL ?? "http://localhost:5173/";
const TOKEN = process.env.VANTAGE_CONTROL_PLANE_TOKEN;

// Matches the committed images, so a regenerated set drops in cleanly.
const VIEWPORT = { width: 1264, height: 720 };

if (!TOKEN) {
  console.error("VANTAGE_CONTROL_PLANE_TOKEN is required. Use the demo instance's token, never a real one.");
  process.exit(2);
}

/** Refuse to publish anything carrying a private address or a local path. */
const WINDOWS_USER_PATH = `C:\\Users\\`;

const FORBIDDEN = [
  { label: "private 10.x address", test: (t) => /\b10(?:\.\d{1,3}){3}\b/.test(t) },
  { label: "private 192.168.x address", test: (t) => /\b192\.168(?:\.\d{1,3}){2}\b/.test(t) },
  { label: "private 172.16-31.x address", test: (t) => /\b172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}\b/.test(t) },
  { label: "Windows user path", test: (t) => t.includes(WINDOWS_USER_PATH) },
  { label: "raw OS error", test: (t) => /WinError|Errno \d+|Traceback \(most recent/.test(t) },
];

async function assertPublishable(page, name) {
  const text = await page.evaluate(() => document.body.innerText);
  const found = FORBIDDEN.filter((rule) => rule.test(text)).map((rule) => rule.label);
  if (found.length > 0) {
    throw new Error(`refusing to write ${name}: page shows ${found.join(", ")}`);
  }
}

async function capture(page, name) {
  await assertPublishable(page, name);
  const file = path.join(OUT_DIR, `${name}.png`);
  await page.screenshot({ path: file });
  console.log(`wrote docs/screenshots/${name}.png`);
}

const browser = await chromium.launch();
try {
  const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 1 });
  const page = await context.newPage();

  await page.goto(BASE_URL, { waitUntil: "networkidle" });
  // The identity input is readOnly and hidden -- it only exists as an
  // autocomplete hint, so the token is the single field to fill.
  await page.getByLabel("Operator token").fill(TOKEN);
  await page.getByRole("button", { name: "Unlock Vantage" }).click();

  await page.getByText("Local AI Command Center").waitFor({ timeout: 15_000 });
  // Let one poll cycle land so the attention ribbon shows settled state.
  await page.waitForTimeout(2_000);

  await mkdir(OUT_DIR, { recursive: true });
  await capture(page, "dashboard-overview");

  await page.getByRole("button", { name: "Docs" }).click();
  await page.waitForTimeout(1_000);
  await capture(page, "operator-guide-drawer");
} finally {
  await browser.close();
}
