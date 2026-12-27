// Clicks through every feature in a real browser, against a temporary vault.
// Needs Node and Playwright (npm install playwright && npx playwright install chromium), then: node tests/browser/check.js
// Set SHOTS=folder to keep screenshots.
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), assert = require("assert");

const ROOT = path.resolve(__dirname, "..", ".."), PORT = 8791, URL = `http://127.0.0.1:${PORT}/`;
const HOME = fs.mkdtempSync(path.join(os.tmpdir(), "jstmyrb-"));
const JOB = fs.readFileSync(path.join(ROOT, "skill/jstmyrb/examples/sample-job.txt"), "utf8");
const env = { ...process.env, JSTMYRB_HOME: HOME };
for (const key of ["GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"]) delete env[key];
const server = spawn(process.env.PYTHON || "python", ["-m", "uvicorn", "server:app", "--port", PORT, "--log-level", "warning"], { cwd: ROOT, env, stdio: "inherit" });

const steps = [], problems = [];
const step = (name, task) => steps.push([name, task]);
let page, browser;
const $ = (selector) => page.locator(selector).filter({ visible: true }).first();
const text = (selector) => $(selector).innerText();
const frame = (view = "resume") => page.frameLocator(`#view-${view} iframe`);
const shot = async (name) => { if (process.env.SHOTS) { fs.mkdirSync(process.env.SHOTS, { recursive: true }); await page.screenshot({ path: path.join(process.env.SHOTS, `${name}.png`) }); } };
const settled = async () => { await page.waitForTimeout(80); await page.waitForFunction(() => !document.querySelector(".preview.loading")); await page.waitForTimeout(150); };
const until = async (check, message) => { for (let i = 0; i < 50; i++) { if (await check()) return; await page.waitForTimeout(100); } assert.fail(message); };
const profile = async () => (await page.request.get(`${URL}api/profile`)).json();
const go = async (hash) => { await page.click(`.topbar nav a[href="#${hash}"]`); await page.waitForTimeout(250); };
const names = () => page.locator("#content section:nth-child(2) .entry b").allInnerTexts();

step("first visit shows a one-page sample resume", async () => {
  await page.goto(URL);
  await until(async () => (await text(".fit span")).includes("Fits one page"), "no fit result");
  assert.match(await frame().locator(".page h1").innerText(), /Maya Fernandes/);
  assert(await $("#sample-banner").isVisible());
});
step("tailoring to a job changes the resume and scores keywords", async () => {
  await page.fill("#job-role", "Backend Engineer");
  await page.fill("#job-company", "Contoso");
  await page.fill("#job-text", JOB);
  await page.click("[data-do=tailor]");
  await settled();
  await $(".toast").waitFor();
  await page.click("[data-do=score]");
  assert.match(await text("dialog .bars"), /Job keywords\s+\d+ of 35/);
  await shot("score");
  await page.click("dialog footer button");
  await page.click("[data-do=check]");
  await $("#match .miss").waitFor();
  assert.match(await text("#match"), /Your vault covers \d+ of \d+/);
  await shot("resume");
});
step("bullets, order, removing and adding", async () => {
  const before = await names();
  await $("[data-do=move][data-kind=projects][data-by='1']").click();
  await settled();
  assert.deepEqual((await names()).slice(0, 2), [before[1], before[0]]);
  await page.locator("[data-do=tier][data-tier='1']").first().click();
  await settled();
  assert.equal(await page.locator("[data-do=tier][data-tier='1']").first().getAttribute("aria-pressed"), "true");
  await page.click(`[data-do=drop][aria-label="Remove ${before[1]}"]`);
  await settled();
  assert(!(await names()).includes(before[1]));
  await page.click("[data-do=add][data-kind=projects]");
  await page.locator("dialog .picker input").first().check();
  await page.click("dialog .main");
  await settled();
  assert((await names()).includes(before[1]));
  for (const kind of ["skill_groups", "coursework_groups"]) {
    const rows = page.locator(`[data-do=dropGroup][data-kind=${kind}]`), count = await rows.count();
    await rows.first().click(); await settled();
    assert.equal(await rows.count(), count - 1);
    await page.click(`[data-do=add][data-kind=${kind}]`);
    await page.locator("dialog .picker input").first().check();
    await page.click("dialog .main"); await settled();
    assert.equal(await rows.count(), count);
  }
});
step("choices survive a reload", async () => {
  const before = await names();
  await page.reload(); await settled();
  await until(async () => (await page.locator("#content .entry").count()) > 0, "no content");
  assert.deepEqual(await names(), before);
  assert.equal(await page.inputValue("#job-company"), "Contoso");
});
step("edit wording for this resume, then in the vault", async () => {
  const open = () => $("[data-do=wording][data-kind=projects]").click();
  await open();
  await $("dialog output").waitFor();
  await until(async () => /\d+\/100/.test(await text("dialog output")), "no critique");
  await shot("wording");
  await page.locator("dialog textarea").first().fill("Rebuilt **everything** by hand.");
  await page.uncheck("dialog [name=to_vault]");
  await page.click("dialog .main"); await settled();
  assert.equal(await frame().locator("li b", { hasText: /^everything$/ }).count(), 1);
  assert(!JSON.stringify(await profile()).includes("everything"));
  await open();
  await page.click("dialog .main"); await settled();
  await until(async () => JSON.stringify(await profile()).includes("Rebuilt <b>everything</b>"), "not saved to the vault");
  await page.waitForTimeout(400); await settled();
  assert.equal(await frame().locator("li b", { hasText: /^everything$/ }).count(), 1);
});
step("too much content is shown, and Fit to page fixes it", async () => {
  await page.selectOption("#sizing", "own"); await settled();
  await page.locator("#font-size").fill("11.5");
  await page.locator("#line-height").fill("1.4");
  await until(async () => (await text(".fit span")).includes("past one page"), "no overflow reported");
  await settled();
  assert(await $(".cut").isVisible());
  assert(await page.locator("[data-do=pdf]").isDisabled());
  await shot("overflow");
  await page.click("[data-do=fit]"); await settled();
  await until(async () => (await text(".fit span")).includes("Fits one page"), "still too long");
  assert(!(await page.locator(".cut").isVisible()));
});
step("downloads", async () => {
  const save = async (click) => { const [file] = await Promise.all([page.waitForEvent("download"), click()]); return { name: file.suggestedFilename(), body: fs.readFileSync(await file.path()) }; };
  const pdf = await save(() => page.click("[data-do=pdf]"));
  assert.equal(pdf.name, "Maya_Fernandes_Contoso_Backend_Engineer.pdf");
  assert.equal(pdf.body.toString("latin1").match(/\/Type \/Page\b/g).length, 1);
  for (const kind of ["html", "tex"]) {
    await $("#view-resume details.menu summary").click();
    assert((await save(() => page.click(`[data-kind=${kind}]`))).body.length > 2000);
  }
});
step("vault: details, entries, groups, search and undo", async () => {
  await go("vault");
  await page.click("[data-do=editInfo]");
  await page.fill("dialog [name=name]", "Ana <b>Silva</b> & Co");
  await page.click("dialog .main");
  await until(async () => (await profile()).personal_info.name === "Ana Silva & Co", "name not saved");
  await page.waitForTimeout(200);
  assert(!(await page.locator("#sample-banner").isVisible()));
  await page.click("#part-projects [data-do=edit]:has-text('Add')");
  await page.click("dialog .main");
  assert.match(await text("dialog .problem"), /title/);
  await page.fill("dialog [name=title]", "<img src=x onerror=alert(1)> Tool");
  await page.fill("dialog [name=bullets]", "- Built it\nShipped **it**\n\nThird\nFourth");
  await page.fill("dialog [name=tags]", "web, cli");
  await shot("entry");
  await page.click("dialog .main");
  await page.waitForTimeout(400);
  const project = (await profile()).projects[0];
  assert.deepEqual([project.bullets, project.tags], [["Built it", "Shipped <b>it</b>", "Third", "Fourth"], ["web", "cli"]]);
  assert.equal(await page.locator("#vault-body img").count(), 0);
  await page.click(`[data-do=remove][data-id="${project.id}"]`);
  await page.waitForTimeout(300);
  assert.notEqual((await profile()).projects[0].id, project.id);
  await page.locator(".toast button", { hasText: "Undo" }).last().click();
  await until(async () => (await profile()).projects[0].id === project.id, "undo did not work");
  await page.click("#part-skills [data-do=editGroup]:has-text('Add')");
  await page.fill("dialog [name=name]", "Tools");
  await page.fill("dialog [name=entries]", "Python (NumPy, Pandas), Git");
  await page.click("dialog .main");
  await until(async () => (await profile()).skills.Tools?.length === 2, "skills split wrongly");
  await until(async () => !(await page.locator("dialog").count()), "the dialog did not close");
  await page.fill("#vault-search", "kafka");
  await page.waitForTimeout(100);
  assert.match(await text("#part-experiences"), /Kafka/);
  assert.match(await text("#part-education"), /Nothing matches/);
  await page.fill("#vault-search", "");
  await shot("vault");
  for (const key of ["education", "patents_certifications", "pors_achievements", "awards_medals"]) {
    await page.locator(`#part-${key} [data-do=edit]`).first().click();
    await page.locator("dialog [required]").first().fill("New entry");
    await page.click("dialog .main");
    await until(async () => JSON.stringify((await profile())[key]).includes("New entry"), `${key} not saved`);
  }
});
step("vault: versions, export and import", async () => {
  await $("#view-vault summary:has-text('More')").click();
  await page.click("[data-do=history]");
  await until(async () => (await page.locator("dialog .record").count()) > 3, "history is not listed");
  await page.click("dialog footer button");
  await $("#view-vault summary:has-text('Import')").click();
  let [picker] = await Promise.all([page.waitForEvent("filechooser"), page.click("[data-do=importFile]")]);
  await picker.setFiles({ name: "x.json", mimeType: "application/json", buffer: Buffer.from('{"nothing": 1}') });
  await $(".toast.bad").waitFor();
  assert.equal((await profile()).personal_info.name, "Ana Silva & Co");
  await $("#view-vault summary:has-text('Import')").click();
  [picker] = await Promise.all([page.waitForEvent("filechooser"), page.click("[data-do=importFile]")]);
  await picker.setFiles(path.join(ROOT, "skill/jstmyrb/examples/sample-vault.json"));
  await until(async () => (await profile()).personal_info.name === "Maya Fernandes", "import did not work");
});
step("GitHub and portfolio dialogs", async () => {
  await page.route("**/api/github/repos*", (route) => route.fulfill({ json: { repos: [{ name: "bus", url: "u", description: "<i>x</i>", language: "Go", stars: 2, topics: [], fork: false, updated_at: "2026-01-01", imported: false }] } }));
  await page.route("**/api/github/import", (route) => route.fulfill({ json: { title: "Bus", bullets: [] } }));
  await $("#view-vault summary:has-text('Import')").click();
  await page.click("[data-do=importGitHub]");
  await page.click("dialog [data-do=find]");
  await page.click("dialog [data-do=take]");
  await until(async () => (await text("dialog #repos button")) === "In your vault", "not marked as imported");
  await page.keyboard.press("Escape");
  await $("#view-vault summary:has-text('More')").click();
  await page.click("[data-do=publishPortfolio]");
  await page.fill("dialog [name=repo]", "me/site");
  await page.click("dialog [data-do=keep]");
  await until(async () => (await (await page.request.get(`${URL}api/portfolio/settings`)).json()).repo === "me/site", "settings not saved");
  await page.click("dialog footer .main");
  await $("dialog .problem").waitFor();
  assert.match(await text("dialog .problem"), /token/);
  await shot("publish");
  await page.keyboard.press("Escape");
});
step("cover letter is written, edited and kept", async () => {
  await go("letter");
  assert.equal(await page.inputValue("#letter-company"), "Contoso");
  await page.click("[data-do=write]");
  await frame("letter").locator(".page").waitFor();
  await page.waitForTimeout(200);
  assert.match(await frame("letter").locator(".page").innerText(), /Contoso/);
  await frame("letter").locator(".page p").nth(4).click();
  await page.keyboard.type("Hello there. ");
  await shot("letter");
  await page.click("[data-do=keep]");
  await $(".toast").waitFor();
  await go("resume"); await settled();
  await page.click("[data-do=track]");
  await page.waitForTimeout(300);
});
step("applications: one card, both documents, moving and editing", async () => {
  await go("applications");
  assert.equal(await page.locator(".card").count(), 1);
  const links = await page.locator(".card a").evaluateAll((all) => all.map((a) => a.href));
  assert.equal(links.length, 2);
  assert.match(await (await page.request.get(links[0])).text(), /Maya Fernandes/);
  const letter = await (await page.request.get(links[1])).text();
  assert(letter.includes("Hello there.") && !letter.includes("contenteditable"));
  await page.locator(".card").dragTo(page.locator(".column[data-stage=Interview]"));
  await until(async () => (await page.locator(".column[data-stage=Interview] .card").count()) === 1, "drag did not move the card");
  await page.locator(".card select").selectOption("Offer");
  await until(async () => (await page.locator(".column[data-stage=Offer] .card").count()) === 1, "stage list did not move the card");
  await page.click("#view-applications .page-head [data-do=edit]");
  await page.fill("dialog [name=role]", "Analyst"); await page.fill("dialog [name=company]", "Fabrikam");
  await page.fill("dialog [name=next_action_date]", "2027-02-03"); await page.fill("dialog [name=notes]", "Ask about <b>team</b>");
  await page.click("dialog .main");
  await until(async () => (await page.locator(".card").count()) === 2, "not added");
  await shot("applications");
  await page.click(".card:has-text('Analyst') [data-do=edit]");
  await page.click("dialog [data-do=remove]"); await page.click("dialog [data-do=remove]");
  await until(async () => (await page.locator(".card").count()) === 1, "not deleted");
});
step("settings save a key without showing it", async () => {
  await page.click("#settings-button");
  await page.fill("dialog [name=openai_api_key]", "sk-test");
  await page.click("dialog .main");
  await until(async () => (await (await page.request.get(`${URL}api/status`)).json()).ai_provider === "openai", "provider not active");
  await go("resume"); await settled();
  assert(await $("#use-ai").isVisible());
  await page.click("#settings-button");
  await shot("settings");
  assert(!(await page.content()).includes("sk-test"));
  await page.check("dialog [name=clear_openai]");
  await page.click("dialog .main");
  await until(async () => (await (await page.request.get(`${URL}api/status`)).json()).ai_provider === null, "key not removed");
});
step("a blank vault works", async () => {
  await go("vault");
  await $("#view-vault summary:has-text('More')").click();
  await page.click("[data-do=blank]");
  await page.waitForTimeout(400);
  await go("resume"); await settled();
  await until(async () => (await text(".fit span")).includes("Fits"), "no preview for an empty vault");
  await go("vault");
  await page.locator(".toast button", { hasText: "Undo" }).last().click();
  await until(async () => (await profile()).personal_info.name === "Maya Fernandes", "undo did not work");
  await go("resume"); await settled();
  await until(async () => (await page.locator("#content .entry").count()) > 4, "the resume stayed empty after undo");
});
step("phone and tablet: nothing is wider than the screen", async () => {
  for (const [width, height] of [[360, 740], [390, 844], [768, 1024], [1024, 768]]) {
    await page.setViewportSize({ width, height });
    for (const view of ["resume", "vault", "applications", "letter"]) {
      await go(view);
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      assert(wide <= 0, `${view} is ${wide}px too wide at ${width}`);
      if (width === 390) await shot(`phone-${view}`);
    }
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await go("resume");
  await page.click(".switch [data-pane=preview]");
  await page.waitForTimeout(200);
  const box = await page.locator("#view-resume .paper").boundingBox();
  assert(box.width > 330 && box.x >= 0 && box.x + box.width <= 390, `preview is ${JSON.stringify(box)}`);
  await shot("phone-preview");
});
step("dark mode", async () => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ colorScheme: "dark" });
  await go("resume"); await settled();
  await shot("dark");
});

(async () => {
  for (let i = 0; i < 60; i++) { try { await fetch(`${URL}api/status`); break; } catch { await new Promise((r) => setTimeout(r, 250)); } }
  browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: Number(process.env.SCALE || 1), acceptDownloads: true });
  page = await context.newPage();
  page.setDefaultTimeout(8000);
  page.on("pageerror", (error) => problems.push(`page error: ${error.message}`));
  // 4xx answers the test asks for on purpose are logged by the browser as console errors.
  page.on("console", (message) => { if (message.type() === "error" && !/status of 4\d\d/.test(message.text())) problems.push(`console: ${message.text()}`); });
  page.on("request", (request) => { if (!/^(data:|blob:|about:|http:\/\/127\.0\.0\.1)/.test(request.url())) problems.push(`outside request: ${request.url()}`); });
  let failed = 0;
  for (const [name, task] of steps) {
    try { await task(); console.log(`ok    ${name}`); } catch (error) {
      failed++; console.log(`FAIL  ${name}\n      ${error.message.split("\n").slice(0, 6).join("\n      ")}`);
      await shot(`fail-${failed}`);
      await page.evaluate(() => document.querySelectorAll("dialog").forEach((d) => d.close()));
    }
  }
  problems.forEach((p) => console.log(`PROBLEM  ${p}`));
  await browser.close();
  console.log(failed || problems.length ? `${failed} failed, ${problems.length} problems` : `All ${steps.length} checks passed`);
  process.exitCode = failed || problems.length ? 1 : 0;
})().finally(() => { server.kill(); fs.rmSync(HOME, { recursive: true, force: true }); });
