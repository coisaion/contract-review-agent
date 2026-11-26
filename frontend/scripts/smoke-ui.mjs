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

async function login(page, email) {
  await page.goto(APP_URL, { waitUntil: "networkidle" });
  if (await page.locator(".login-screen").isVisible()) {
    await page.locator('.login-field input[type="email"]').fill(email);
    await page.locator('.login-field input[type="password"]').fill("Demo123!");
    await page.locator(".login-submit").click();
  }
  await page.locator(".contract-row").first().waitFor();
}

async function logout(page) {
  await page.locator(".mineru-account-trigger").click();
  await page.locator(".mineru-account-menu button.danger").click();
  await page.locator(".login-screen").waitFor();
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
    if (
      message.type() === "error" &&
      !message.text().includes("401") &&
      !message.text().includes("Unauthorized")
    ) {
      errors.push(`console: ${message.text()}`);
    }
  });

  await desktop.goto(APP_URL, { waitUntil: "networkidle" });
  await desktop.locator(".login-screen").waitFor();
  await desktop.waitForTimeout(350);
  assert(
    (await desktop.locator(".mineru-github-link").getAttribute("href")) ===
      "https://github.com/coisaion/contract-review-agent",
    "GitHub link is incorrect",
  );
  await desktop.screenshot({
    path: path.join(screenshotDir, "login-desktop.png"),
    fullPage: true,
  });
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="dark"]').waitFor();
  await desktop.waitForTimeout(250);
  await desktop.screenshot({
    path: path.join(screenshotDir, "login-dark.png"),
    fullPage: true,
  });
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="light"]').waitFor();
  await desktop.locator('.login-field input[type="email"]').fill("submitter@example.local");
  await desktop.locator('.login-field input[type="password"]').fill("Demo123!");
  await desktop.locator(".login-submit").click();
  await desktop.locator(".contract-row").first().waitFor();
  await desktop.waitForTimeout(500);
  assert(
    (await desktop.locator(".mineru-github-link").getAttribute("href")) ===
      "https://github.com/coisaion/contract-review-agent",
    "Workspace GitHub link is incorrect",
  );
  await assertNoHorizontalOverflow(desktop, "dashboard");
  await desktop.screenshot({
    path: path.join(screenshotDir, "dashboard-desktop.png"),
    fullPage: true,
  });
  const queueButton = desktop.locator(".mineru-desktop-nav button", { hasText: "审阅队列" });
  assert(
    (await queueButton.innerText()).includes("1"),
    "submitter queue badge does not match the returned queue",
  );
  await queueButton.click();
  await desktop.locator(".contract-row").first().waitFor();
  assert(
    (await desktop.locator(".contract-row").count()) === 1,
    "queue content count differs from the queue badge",
  );
  await desktop.getByRole("button", { name: "合同总览", exact: true }).click();
  await desktop.locator(".contract-row").first().waitFor();
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="dark"]').waitFor();
  await desktop.waitForTimeout(300);
  await desktop.screenshot({
    path: path.join(screenshotDir, "dashboard-dark.png"),
    fullPage: true,
  });
  await desktop.reload({ waitUntil: "networkidle" });
  await desktop.locator('html[data-theme="dark"]').waitFor();
  await desktop.locator(".contract-row").first().waitFor();
  assert(
    (await desktop.evaluate(() => localStorage.getItem("contract-review-theme"))) === "dark",
    "dark theme was not persisted",
  );
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="light"]').waitFor();

  await desktop
    .locator(".contract-row", { hasText: "企业数据平台运维服务合同" })
    .click();
  await desktop.locator(".workspace-title h1").waitFor();
  const fixtureDownload = desktop.waitForEvent("download");
  await desktop.getByRole("button", { name: "原始文件" }).click();
  const fixture = await fixtureDownload;
  const fixturePath = path.join(screenshotDir, "async-upload-fixture.docx");
  await fixture.saveAs(fixturePath);
  await desktop.locator(".workspace-breadcrumb button").first().click();
  await desktop.locator(".contract-row").first().waitFor();
  await desktop.getByRole("button", { name: "上传合同", exact: true }).click();
  await desktop.locator('.modal .form-field input[type="text"]').fill("异步轮询自动更新测试");
  await desktop.locator('.modal input[type="file"]').setInputFiles(fixturePath);
  await desktop.locator('.modal button[type="submit"]').click();
  await desktop.locator(".workspace-title h1").waitFor();
  if (process.env.EXPECT_ASYNC === "1") {
    await desktop.locator(".processing-banner").waitFor({ timeout: 5000 });
  }
  await desktop
    .locator(".workspace-kicker .status-badge", { hasText: "待提交" })
    .waitFor({ timeout: 20000 });
  assert(
    (await desktop.locator(".processing-banner").count()) === 0,
    "processing banner did not clear automatically",
  );
  await desktop.locator(".workspace-breadcrumb button").first().click();
  await desktop.locator(".contract-row").first().waitFor();

  await desktop.locator(".mineru-notification-trigger").click();
  await desktop.locator(".mineru-notification-panel").waitFor();
  await desktop.waitForTimeout(220);
  await desktop.screenshot({
    path: path.join(screenshotDir, "notifications-desktop.png"),
    fullPage: false,
  });
  await desktop.locator(".mineru-notification-trigger").click();

  await desktop
    .locator(".contract-row", { hasText: "精密传感器组件采购合同" })
    .click();
  await desktop.locator(".workspace-title h1").waitFor();
  await desktop.locator(".risk-card").first().waitFor();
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
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="dark"]').waitFor();
  await desktop.waitForTimeout(300);
  await desktop.screenshot({
    path: path.join(screenshotDir, "workspace-dark.png"),
    fullPage: true,
  });
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="light"]').waitFor();

  await desktop.getByRole("button", { name: "导出" }).click();
  await desktop.locator(".report-export-card").first().waitFor();
  await desktop.waitForTimeout(220);
  const modalBox = await desktop.locator(".modal").boundingBox();
  const viewport = await desktop.evaluate(() => ({
    width: window.innerWidth,
    height: window.innerHeight,
  }));
  assert(modalBox, "report modal has no layout box");
  const modalCenterX = modalBox.x + modalBox.width / 2;
  const modalCenterY = modalBox.y + modalBox.height / 2;
  assert(
    Math.abs(modalCenterX - viewport.width / 2) <= 3,
    `report modal is not horizontally centered: ${modalCenterX} vs ${viewport.width / 2}`,
  );
  assert(
    Math.abs(modalCenterY - viewport.height / 2) <= 3,
    `report modal is not vertically centered: ${modalCenterY} vs ${viewport.height / 2}`,
  );
  await desktop.screenshot({
    path: path.join(screenshotDir, "report-export-centered.png"),
    fullPage: false,
  });
  const downloadPromise = desktop.waitForEvent("download");
  await desktop.locator(".report-export-card").first().click();
  const download = await downloadPromise;
  assert((await download.suggestedFilename()).length > 4, "report export did not start");
  await desktop.locator(".modal .icon-button").click();

  await logout(desktop);
  await login(desktop, "legal@example.local");
  await desktop
    .locator(".contract-row", { hasText: "精密传感器组件采购合同" })
    .click();
  await desktop.locator(".workspace-title h1").waitFor();
  await desktop.locator(".decision-deck").waitFor();
  await desktop.getByRole("button", { name: /审批记录/ }).click();
  await desktop.locator(".approval-progress").waitFor();
  await desktop.waitForTimeout(500);
  await desktop.screenshot({
    path: path.join(screenshotDir, "approval-route-desktop.png"),
    fullPage: true,
  });

  await logout(desktop);
  await login(desktop, "admin@example.local");
  await desktop.getByRole("button", { name: "规则配置" }).click();
  await desktop.locator(".rule-version-layout").waitFor();
  await desktop.waitForTimeout(500);
  await assertNoHorizontalOverflow(desktop, "rule governance");
  await desktop.screenshot({
    path: path.join(screenshotDir, "rules-desktop.png"),
    fullPage: true,
  });
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="dark"]').waitFor();
  await desktop.waitForTimeout(300);
  await desktop.screenshot({
    path: path.join(screenshotDir, "rules-dark.png"),
    fullPage: true,
  });
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="light"]').waitFor();
  await desktop.getByRole("button", { name: "创建草稿" }).click();
  await desktop.locator(".modal .form-field input").first().fill("Playwright 规则回归草稿");
  await desktop.locator('.modal button[type="submit"]').click();
  await desktop.locator(".rule-detail-head").waitFor();
  await desktop.locator(".rule-json-placeholder button").click();
  await desktop.getByRole("button", { name: "模拟历史合同" }).click();
  await desktop.locator(".simulation-result").waitFor();
  await desktop.getByRole("button", { name: "发布版本" }).click();
  await desktop.locator(".rule-version-layout").waitFor();
  await desktop.getByRole("button", { name: "离线评测" }).click();
  await desktop.getByRole("button", { name: /运行 60 例评测|运行首次评测/ }).first().click();
  await desktop.locator(".regression-banner").waitFor({ timeout: 30000 });
  assert(
    (await desktop.locator(".regression-banner").innerText()).includes("回归门槛通过"),
    "60-case regression did not pass",
  );
  await desktop.screenshot({
    path: path.join(screenshotDir, "evaluation-desktop.png"),
    fullPage: true,
  });

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
  mobile.on("pageerror", (error) => errors.push(`mobile pageerror: ${error.message}`));
  await login(mobile, "submitter@example.local");
  await mobile.waitForTimeout(550);
  await assertNoHorizontalOverflow(mobile, "mobile dashboard");
  await mobile.screenshot({
    path: path.join(screenshotDir, "dashboard-mobile.png"),
    fullPage: true,
  });
  await mobile.locator(".mineru-mobile-menu").click();
  await mobile.locator(".mineru-mobile-nav").waitFor();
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
