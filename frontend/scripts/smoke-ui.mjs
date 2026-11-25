import { existsSync, mkdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { chromium } from "playwright";

const APP_URL = process.env.APP_URL || "http://127.0.0.1:3344";
const chromeCandidates = [
  process.env.CHROME_PATH,
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
].filter(Boolean);
const executablePath = chromeCandidates.find((candidate) => existsSync(candidate));
const screenshotDir = path.resolve(process.cwd(), "..", "screenshots");
mkdirSync(screenshotDir, { recursive: true });

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function assertNoHorizontalOverflow(page, label) {
  const sizes = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  assert(
    sizes.scroll <= sizes.viewport + 1,
    `${label} has horizontal overflow: ${sizes.scroll}px > ${sizes.viewport}px`,
  );
}

const browser = await chromium.launch({
  headless: true,
  executablePath,
  args: ["--no-sandbox"],
});
const errors = [];

try {
  const desktop = await browser.newPage({ viewport: { width: 1440, height: 1050 } });
  desktop.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  desktop.on("console", (message) => {
    if (message.type() === "error") errors.push(`console: ${message.text()}`);
  });

  await desktop.goto(APP_URL, { waitUntil: "networkidle" });
  await desktop.locator(".contract-row").first().waitFor();
  await assertNoHorizontalOverflow(desktop, "dashboard");
  await desktop.screenshot({
    path: path.join(screenshotDir, "dashboard-desktop.png"),
    fullPage: true,
  });

  await desktop.locator(".role-switcher-trigger").focus();
  await desktop.keyboard.press("ArrowDown");
  await desktop.locator(".identity-menu").waitFor();
  await desktop.keyboard.press("Escape");
  await desktop.locator(".identity-menu").waitFor({ state: "detached" });

  await desktop.locator(".role-switcher-trigger").click();
  await desktop.locator(".identity-menu").waitFor();
  await desktop.waitForTimeout(220);
  await desktop.screenshot({
    path: path.join(screenshotDir, "identity-menu-desktop.png"),
    fullPage: false,
  });
  await desktop.locator('.identity-option[data-user-id="user-legal"]').click();
  await desktop.locator(".contract-row").first().waitFor();
  await desktop
    .locator(".contract-row", { hasText: "精密传感器组件采购合同" })
    .click();
  await desktop.locator(".workspace-title h1").waitFor();
  await desktop.locator(".risk-card").first().waitFor();
  assert(
    (await desktop.locator(".workspace-title h1").innerText()).includes("采购合同"),
    "workspace did not open the selected contract",
  );
  assert(
    (await desktop.locator(".paper-body").innerText()).length > 20,
    "source document was not rendered",
  );
  await assertNoHorizontalOverflow(desktop, "contract workspace");
  await desktop.waitForTimeout(550);
  await desktop.screenshot({
    path: path.join(screenshotDir, "workspace-desktop.png"),
    fullPage: true,
  });

  await desktop.locator(".workspace-breadcrumb button").first().click();
  await desktop
    .locator(".contract-row", { hasText: "企业数据治理项目保密协议" })
    .click();
  await desktop.getByRole("button", { name: /版本对比/ }).click();
  await desktop.locator(".compare-summary").waitFor();
  assert((await desktop.locator(".delta-row").count()) > 0, "field comparison is empty");
  await desktop.waitForTimeout(550);
  await desktop.screenshot({
    path: path.join(screenshotDir, "comparison-desktop.png"),
    fullPage: true,
  });

  await desktop.locator(".role-switcher-trigger").click();
  await desktop.locator('.identity-option[data-user-id="user-admin"]').click();
  await desktop.locator(".contract-row").first().waitFor();
  await desktop.getByRole("button", { name: "规则配置" }).click();
  await desktop.locator(".rules-table").waitFor();
  await assertNoHorizontalOverflow(desktop, "rules");
  await desktop.waitForTimeout(550);
  await desktop.screenshot({
    path: path.join(screenshotDir, "rules-desktop.png"),
    fullPage: true,
  });

  await desktop.getByRole("button", { name: "离线评测" }).click();
  await desktop.getByRole("button", { name: /运行基线评测|运行首次评测/ }).first().click();
  await desktop.locator(".regression-banner").waitFor();
  await desktop.waitForTimeout(550);
  await desktop.screenshot({
    path: path.join(screenshotDir, "evaluation-desktop.png"),
    fullPage: true,
  });

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
  mobile.on("pageerror", (error) => errors.push(`mobile pageerror: ${error.message}`));
  await mobile.goto(APP_URL, { waitUntil: "networkidle" });
  await mobile.locator(".contract-row").first().waitFor();
  await assertNoHorizontalOverflow(mobile, "mobile dashboard");
  await mobile.screenshot({
    path: path.join(screenshotDir, "dashboard-mobile.png"),
    fullPage: true,
  });
  await mobile.locator(".mobile-menu-button").click();
  await mobile.locator(".sidebar-open").waitFor();
  await mobile.screenshot({
    path: path.join(screenshotDir, "navigation-mobile.png"),
    fullPage: false,
  });

  assert(errors.length === 0, `browser errors:\n${errors.join("\n")}`);
  console.log("UI smoke check passed");
  console.log(`Screenshots: ${screenshotDir}`);
} finally {
  await browser.close();
}
