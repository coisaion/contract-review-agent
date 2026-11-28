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

async function searchForContract(page, title) {
  await page.locator(".search-field input").first().fill(title);
  await page.locator(".contract-row", { hasText: title }).first().waitFor({
    timeout: 10000,
  });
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
  await desktop.locator(".pagination-control").waitFor();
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
  const queueHighRequest = desktop.waitForRequest(
    (request) =>
      request.url().includes("/api/contracts/search")
      && request.url().includes("status=CHANGES_REQUESTED")
      && request.url().includes("risk_level=HIGH"),
  );
  await desktop.getByRole("tab", { name: "高风险" }).click();
  await queueHighRequest;
  await desktop.getByRole("button", { name: "合同总览", exact: true }).click();
  await desktop.locator(".contract-row").first().waitFor();
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="dark"]').waitFor();
  await desktop.waitForTimeout(300);
  await desktop.screenshot({
    path: path.join(screenshotDir, "dashboard-dark.png"),
    fullPage: true,
  });
  await desktop.reload({ waitUntil: "domcontentloaded" });
  await desktop.locator('html[data-theme="dark"]').waitFor();
  await desktop.locator(".contract-row").first().waitFor();
  assert(
    (await desktop.evaluate(() => localStorage.getItem("contract-review-theme"))) === "dark",
    "dark theme was not persisted",
  );
  await desktop.locator(".mineru-theme-toggle").click();
  await desktop.locator('html[data-theme="light"]').waitFor();

  await searchForContract(desktop, "企业数据平台运维服务合同");
  await desktop
    .locator(".contract-row", { hasText: "企业数据平台运维服务合同" })
    .click();
  await desktop.locator(".workspace-title h1").waitFor();
  const contractUrl = desktop.url();
  assert(
    contractUrl.includes("view=contract") && contractUrl.includes("contract="),
    "contract route was not written to the URL",
  );
  await desktop.reload({ waitUntil: "domcontentloaded" });
  await desktop.locator(".workspace-title h1").waitFor();
  assert(
    desktop.url() === contractUrl,
    "contract route did not survive a page reload",
  );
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

  await searchForContract(desktop, "企业数据治理项目保密协议");
  await desktop
    .locator(".contract-row", { hasText: "企业数据治理项目保密协议" })
    .click();
  await desktop.locator(".workspace-title h1").waitFor();
  await desktop.getByRole("button", { name: /版本对比/ }).click();
  await desktop.locator(".compare-view").waitFor();
  assert(
    (await desktop.locator(".workspace-content .empty-state").count()) === 0,
    "version comparison failed to load",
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

  await searchForContract(desktop, "精密传感器组件采购合同");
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
  await searchForContract(desktop, "精密传感器组件采购合同");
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
  await desktop.locator(".mineru-account-trigger").click();
  await desktop.getByRole("button", { name: "登录设备" }).click();
  await desktop.locator(".session-manager").waitFor();
  await desktop.waitForTimeout(350);
  const revokeOthers = desktop.getByRole("button", { name: "撤销其他设备" });
  if (await revokeOthers.isEnabled()) {
    await revokeOthers.click();
    await desktop.waitForTimeout(300);
    assert(
      (await desktop.locator(".session-row").count()) === 1,
      "other sessions were not revoked",
    );
  }
  await desktop.screenshot({
    path: path.join(screenshotDir, "sessions-desktop.png"),
    fullPage: false,
  });
  await desktop.getByRole("button", { name: "完成", exact: true }).click();
  await desktop.getByRole("button", { name: "审批流程", exact: true }).click();
  await desktop.locator(".approval-template-grid").waitFor();
  await desktop.waitForTimeout(550);
  await assertNoHorizontalOverflow(desktop, "approval templates");
  await desktop.screenshot({
    path: path.join(screenshotDir, "approval-templates-desktop.png"),
    fullPage: true,
  });
  await desktop.getByRole("button", { name: "新建模板", exact: true }).click();
  await desktop.locator(".modal").waitFor();
  const templateDialogText = await desktop.locator(".modal").innerText();
  assert(templateDialogText.includes("新建审批模板"), "new approval template dialog did not open");
  assert(!templateDialogText.includes("JSON"), "approval template dialog still exposes JSON");
  assert(templateDialogText.includes("适用条件"), "approval condition builder is missing");
  assert(templateDialogText.includes("审批步骤"), "approval step builder is missing");
  const nameBox = await desktop.locator(".template-meta-grid input").boundingBox();
  const priorityBox = await desktop.locator(".template-meta-grid .template-select-trigger").boundingBox();
  assert(
    nameBox && priorityBox && Math.abs(nameBox.height - priorityBox.height) <= 1,
    "template name and matching priority controls are not equal height",
  );
  const timeoutBox = await desktop.locator(".template-step-card .template-unit-input").first().boundingBox();
  const escalationBox = await desktop.locator(".template-step-card .template-select-trigger").nth(2).boundingBox();
  assert(
    timeoutBox && escalationBox && Math.abs(timeoutBox.height - escalationBox.height) <= 1,
    "timeout input and escalation selector are not equal height",
  );
  assert(
    (await desktop.locator(".template-step-card .template-unit-input input").first().evaluate(
      (node) => parseFloat(getComputedStyle(node).paddingRight),
    )) >= 40,
    "timeout unit reserves too little space for the hour label",
  );
  assert(
    (await desktop.locator(".template-modal-actions").evaluate((node) => getComputedStyle(node).position)) === "static",
    "template action bar should not overlay preview content",
  );
  const activeSwitch = desktop.locator('.template-switch[role="switch"]');
  assert((await activeSwitch.getAttribute("aria-checked")) === "true", "new template should start enabled");
  await activeSwitch.click();
  assert((await activeSwitch.getAttribute("aria-checked")) === "false", "template switch did not disable");
  assert((await activeSwitch.innerText()).includes("已停用"), "disabled state label is incorrect");
  await activeSwitch.click();
  assert((await activeSwitch.getAttribute("aria-checked")) === "true", "template switch did not re-enable");
  await desktop.locator(".approval-template-form input").first().fill("Playwright 业务审批模板");
  assert(
    (await desktop.locator(".approval-template-form select").count()) === 0,
    "approval template form still uses native select controls",
  );
  await desktop.locator(".template-preview-test .template-select-trigger").click();
  await desktop.locator(".template-preview-test .template-select-menu button").first().click();
  await desktop.getByRole("button", { name: "测试匹配", exact: true }).click();
  await desktop.locator(".template-test-result").waitFor();
  await desktop.locator(".modal .icon-button").click();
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
  await desktop.getByRole("button", { name: /运行 200\+ 例评测|运行首次评测/ }).first().click();
  await desktop.locator(".regression-banner").waitFor({ timeout: 30000 });
  assert(
    (await desktop.locator(".regression-banner").innerText()).includes("回归门槛通过"),
    "200+ case regression did not pass",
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

  const expired = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  expired.on("pageerror", (error) => errors.push(`expired session pageerror: ${error.message}`));
  await login(expired, "admin@example.local");
  await expired.evaluate(async () => {
    const sessions = await (await fetch("/api/auth/sessions")).json();
    const current = sessions.find((session) => session.current);
    const csrf = document.cookie
      .split("; ")
      .find((item) => item.startsWith("contract_review_csrf="))
      ?.split("=")[1];
    await fetch(`/api/auth/sessions/${current.id}/revoke`, {
      method: "POST",
      headers: { "X-CSRF-Token": csrf },
    });
  });
  await expired.getByRole("button", { name: "合同总览", exact: true }).click();
  await expired.locator(".login-screen").waitFor();
  assert(
    (await expired.locator(".login-screen").innerText()).includes("登录会话已失效"),
    "expired session did not return to the login screen",
  );

  const resetLink = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  await resetLink.goto(`${APP_URL}/?reset_token=smoke-test-reset-token`, {
    waitUntil: "domcontentloaded",
  });
  await resetLink.locator(".modal").waitFor();
  assert(
    (await resetLink.locator(".modal").innerText()).includes("设置新密码"),
    "reset token URL did not open the reset form",
  );
  assert(
    !resetLink.url().includes("reset_token="),
    "reset token was not removed from the browser URL",
  );

  assert(errors.length === 0, `browser errors:\n${errors.join("\n")}`);
  console.log("UI smoke check passed");
  console.log(`Screenshots: ${screenshotDir}`);
} finally {
  await browser.close();
}
