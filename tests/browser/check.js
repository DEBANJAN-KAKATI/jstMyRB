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
const names = async () => page.locator("[data-block=projects] .top b").allInnerTexts();
const row = (name) => page.locator("[data-block=projects] .entry", { hasText: name });
const save = async (click) => { const [file] = await Promise.all([page.waitForEvent("download"), click()]); return { name: file.suggestedFilename(), body: fs.readFileSync(await file.path()) }; };
const more = (view, label) => page.click(`#view-${view} .menu summary:has-text("${label}")`);
const noDialog = () => until(async () => !(await page.locator("dialog[open]").count()), "the dialog did not close");
const fits = async () => (await text("#fit-badge")).includes("Fits");

step("Home shows the current resume, applications, vault and saved resumes", async () => {
  await page.goto(URL);
  await $(".current").waitFor();
  assert.match(await text("h1"), /Maya Fernandes/);
  assert.match(await text("#view-home"), /17 records/);
  assert.equal(await page.locator(".stages li").count(), 6);
  assert.equal(await page.locator(".bring button").count(), 4);
  assert.match(await frame("home").locator(".page h1").innerText(), /Maya Fernandes/);
  assert(await $("#sample-banner").isVisible());
  await shot("home");
  await save(() => page.click(".current [data-do=pdf]"));
  await page.click(".current .main"); await settled();
  await until(fits, "no fit result");
  assert.match(await frame().locator(".page h1").innerText(), /Maya Fernandes/);
});
step("tailoring to a job, the job match and the score", async () => {
  await page.fill("#job-role", "Backend Engineer");
  await page.fill("#job-company", "Contoso");
  await page.fill("#job-text", JOB);
  await page.click("[data-do=tailor]"); await settled();
  await $(".tinted").waitFor();
  await page.click("[data-do=parse]");
  await $("#match .miss").waitFor();
  assert.match(await text("#match"), /\d+% match[\s\S]*Domain/);
  await page.click("#score-badge");
  assert.match(await text("dialog .bars"), /Job keywords\s+\d+ of 35/);
  await shot("score");
  await page.click("dialog[open] footer button");
  await shot("builder");
});
step("offline roles: a button and any role by hand", async () => {
  await page.click("[data-tab=offline]");
  await page.click("[data-do=quick][data-key=ds]"); await settled();
  assert.equal(await page.getAttribute("[data-do=quick][data-key=ds]", "aria-pressed"), "true");
  await page.fill("#role-type", "Head Gardener"); await page.press("#role-type", "Enter"); await settled();
  await shot("offline");
  await page.click("[data-tab=ai]");
  assert.equal(await page.inputValue("#job-role"), "Head Gardener");
  await page.fill("#job-role", "Backend Engineer");
  await page.click("[data-do=tailor]"); await settled();
});
step("points, order, removing, and adding from the drawer", async () => {
  const before = await names();
  await row(before[0]).locator("[data-by='1']").click(); await settled();
  assert.deepEqual((await names()).slice(0, 2), [before[1], before[0]]);
  await row(before[1]).locator("[data-tier='1']").click(); await settled();
  assert.match(await row(before[1]).innerText(), /1 bullet showing/);
  await row(before[1]).locator("[data-do=drop]").click(); await settled();
  assert(!(await names()).includes(before[1]));
  await page.click("[data-block=projects] [data-do=fromVault]");
  const pick = page.locator(".pick", { hasText: before[1] });
  assert.match(await pick.innerText(), /Available/);
  await pick.locator("[data-tier='2']").click(); await settled();
  await until(async () => /In resume/.test(await pick.innerText()), "the drawer did not mark it");
  await page.fill("#drawer-search", "zzz");
  assert.match(await text(".picks"), /Nothing matches/);
  await page.fill("#drawer-search", "");
  await shot("drawer");
  await page.click(".drawer footer button");
  assert.match(await row(before[1]).innerText(), /2 bullets showing/);
  for (const [kind, tab] of [["skills", "skills"], ["coursework", "more"], ["awards_medals", "more"]]) {
    const rows = page.locator(`[data-block=${kind}] .entry`), count = await rows.count();
    await rows.first().locator("[data-do=drop]").click(); await settled();
    assert.equal(await rows.count(), count - 1);
    await page.click(`[data-block=${kind}] [data-do=fromVault]`);
    assert.equal(await page.getAttribute(`.drawer [data-tab=${tab}]`, "aria-selected"), "true");
    await page.locator(`.pick [data-do=on][data-kind=${kind}]`).first().click(); await settled();
    await page.click(".drawer footer button");
    assert.equal(await rows.count(), count);
  }
});
step("skills edited for one resume leave the vault alone", async () => {
  await page.locator("[data-do=editSkills]").first().click();
  await page.fill("dialog[open] [name=entries]", "Python (NumPy, Pandas), Elixir");
  await page.click("dialog[open] .main"); await settled();
  assert.match(await text("[data-block=skills] .entry"), /Elixir/);
  assert(!JSON.stringify(await profile()).includes("Elixir"));
});
step("templates, colors, two pages, headline and sections", async () => {
  await page.click("[data-tab=design]");
  await page.click("[data-do=template][data-key=banner]"); await settled();
  await page.click("[data-do=accent][data-color='#7a1f3d']"); await settled();
  await page.fill("#headline", "Backend Engineer"); await page.press("#headline", "Tab"); await settled();
  await page.click("[data-do=writeSummary]"); await settled();
  await until(async () => /Backend Engineer/.test(await frame().locator(".page").innerText()), "no headline on the page");
  assert((await page.inputValue("#summary")).length > 20);
  await page.fill("[data-title=projects]", "Selected Work"); await page.press("[data-title=projects]", "Tab"); await settled();
  await page.click("[data-section=coursework]"); await settled();
  const heads = async () => (await frame().locator(".page h2").allInnerTexts()).map((h) => h.toUpperCase());
  const shown = await heads();
  assert(shown.includes("SELECTED WORK") && !shown.some((h) => h.includes("COURSEWORK")), shown.join());
  await page.locator(".arrange li:not(.off) [data-by='1']").nth(2).click(); await settled();
  assert.notDeepEqual(await heads(), shown);
  await shot("design");
  await page.selectOption("#pages", "2"); await settled();
  await until(async () => /Fits 2 pages/.test(await text("#fit-badge")), "two pages not used");
  await page.selectOption("#pages", "1"); await settled();
  await page.click("[data-do=resetSections]"); await settled();
  await page.click("[data-do=template][data-key=classic]"); await settled();
});
step("own section from Create new", async () => {
  await page.click("#tab-body [data-do=create]");
  await page.fill(".drawer [name=section]", "Languages");
  await page.fill(".drawer [name=title]", "Portuguese"); await page.fill(".drawer [name=details]", "Native");
  await shot("create");
  await page.click(".drawer form .main"); await noDialog(); await settled();
  await until(async () => /LANGUAGES[\s\S]*Portuguese/i.test(await frame().locator(".page").innerText()), "section not on the page");
  await page.click("[data-tab=ai]");
});
step("saved resumes: save, change, open, duplicate, rename, delete", async () => {
  await page.click("[data-do=save]");
  await page.fill("dialog[open] [name=name]", "Contoso version");
  await page.click("dialog[open] .main"); await noDialog();
  assert.equal(await text("#version-name"), "Contoso version");
  const kept = await names();
  await row(kept[0]).locator("[data-do=drop]").click(); await settled();
  await go("home");
  await page.click("[data-do=copySaved]");
  await until(async () => (await page.locator(".saved:not(.head)").count()) === 2, "not duplicated");
  await shot("home-saved");
  await page.click(".saved.on [data-do=openSaved]"); await settled();
  await until(async () => (await names()).length === kept.length, "the saved resume did not come back");
  assert.deepEqual(await names(), kept);
  await page.click("[data-do=list]");
  await page.locator("dialog[open] .saved:not(.on, .head) [data-do=renameSaved]").click();
  await page.locator("dialog[open]").last().locator("[name=name]").fill("Spare");
  await page.locator("dialog[open]").last().locator(".main").click();
  const spare = page.locator("dialog[open] .saved", { hasText: "Spare" });
  await spare.waitFor();
  await spare.locator("[data-do=deleteSaved]").click(); await spare.locator("[data-do=deleteSaved]").click();
  await until(async () => (await page.locator("dialog[open] .saved:not(.head)").count()) === 1, "not deleted");
  await page.keyboard.press("Escape");
});
step("choices survive a reload", async () => {
  const before = await names();
  await page.reload();
  await until(async () => (await page.locator("#content .entry").count()) > 0, "no content");
  assert.deepEqual(await names(), before);
  assert.equal(await page.inputValue("#job-company"), "Contoso");
});
step("XYZ Critic: for this resume, then in the vault", async () => {
  const open = () => $("[data-do=critic][data-kind=projects]").click();
  await open();
  await until(async () => /\d+\/100/.test(await text("dialog[open] [data-score]")) && /XYZ/.test(await text("dialog[open] [data-xyz]")), "no critique");
  await shot("critic");
  await page.locator("dialog[open] textarea").first().fill("Rebuilt **everything** by hand.");
  await page.uncheck("dialog[open] [name=to_vault]");
  await page.click("dialog[open] .main"); await settled();
  assert.equal(await frame().locator("li b", { hasText: /^everything$/ }).count(), 1);
  assert(!JSON.stringify(await profile()).includes("everything"));
  await open();
  await page.click("dialog[open] .main");
  await until(async () => JSON.stringify(await profile()).includes("Rebuilt <b>everything</b>"), "not saved to the vault");
  await noDialog(); await settled();
  assert.equal(await frame().locator("li b", { hasText: /^everything$/ }).count(), 1);
});
step("sliders, the page line, Fit to page and zoom", async () => {
  await page.locator("#font-size").fill("11.8");
  await page.locator("#line-height").fill("1.45");
  await until(async () => (await text("#fit-badge")).includes("too long"), "no overflow reported");
  await settled();
  assert(await $(".cut").isVisible());
  assert(await page.locator("[data-do=pdf]").isDisabled());
  await shot("overflow");
  await page.click("#fit-button"); await settled();
  await until(fits, "still too long");
  const percent = () => page.locator("#zoom-out").innerText().then(parseFloat), start = await percent();
  await page.click(".zoom [data-by='1.25']");
  assert(await percent() > start);
  await page.click("[data-do=zoomFit]");
  assert.equal(await percent(), start);
});
step("downloads in every format", async () => {
  const pdf = await save(() => page.click("[data-do=pdf]"));
  assert.equal(pdf.name, "Maya_Fernandes_Contoso_Backend_Engineer.pdf");
  assert.equal(pdf.body.toString("latin1").match(/\/Type \/Page\b/g).length, 1);
  for (const kind of ["html", "tex", "docx"]) assert((await save(() => page.click(`[data-do=file][data-kind=${kind}]`))).body.length > 2000, kind);
  for (const kind of ["txt", "md", "json"]) {
    await more("resume", "More");
    assert((await save(() => page.click(`[data-do=file][data-kind=${kind}]`))).body.toString().includes("Maya Fernandes"), kind);
  }
});
step("vault: details, entries, groups, search and undo", async () => {
  await go("vault");
  await page.click("[data-do=editDetails]");
  await page.fill("dialog[open] [name=name]", "Ana <b>Silva</b> & Co");
  await page.click("dialog[open] .main"); await noDialog();
  assert.equal((await profile()).personal_info.name, "Ana Silva & Co");
  assert(!(await page.locator("#sample-banner").isVisible()));
  await more("vault", "Add record"); await page.click(".tools [data-kind=projects]");
  await page.click("dialog[open] .main");
  assert.match(await text("dialog[open] .problem"), /title/);
  await page.fill("dialog[open] [name=title]", "<img src=x onerror=alert(1)> Tool");
  await page.fill("dialog[open] [name=bullets]", "- Built it\nShipped **it**\n\nThird\nFourth");
  await page.fill("dialog[open] [name=tags]", "web, cli");
  await shot("entry");
  await page.click("dialog[open] .main"); await noDialog();
  const project = (await profile()).projects[0];
  assert.deepEqual([project.bullets, project.tags], [["Built it", "Shipped <b>it</b>", "Third", "Fourth"], ["web", "cli"]]);
  assert.equal(await page.locator("#vault-cards img").count(), 0);
  assert.match(await text(`.record:has([data-id="${project.id}"])`), /In resume/);
  await page.click(`[data-do=off][data-id="${project.id}"]`);
  await until(async () => /In vault/.test(await text(`.record:has([data-id="${project.id}"])`)), "badge did not change");
  const bin = page.locator(`[data-do=remove][data-id="${project.id}"]`);
  await bin.click(); await bin.click();
  await until(async () => (await profile()).projects[0].id !== project.id, "not deleted");
  await page.locator(".toast button", { hasText: "Undo" }).last().click();
  await until(async () => (await profile()).projects[0].id === project.id, "undo did not work");
  await more("vault", "Add record"); await page.click(".tools [data-kind=skills]");
  await page.fill("dialog[open] [name=name]", "Tools");
  await page.fill("dialog[open] [name=entries]", "Python (NumPy, Pandas), Git");
  await page.click("dialog[open] .main"); await noDialog();
  assert.equal((await profile()).skills.Tools.length, 2);
  await page.fill("#vault-search", "kafka");
  await until(async () => (await page.locator(".record").count()) < 6, "search did not filter");
  assert.match(await text("#vault-cards"), /Kafka/);
  await page.fill("#vault-search", "");
  await page.click("[data-do=filter][data-key=experiences]");
  assert.equal(await page.locator(".record").count(), (await profile()).experiences.length);
  await page.click("[data-do=filter][data-key=all]");
  await shot("vault");
  for (const key of ["education", "patents_certifications", "pors_achievements", "awards_medals"]) {
    await page.locator(`[data-do=edit][data-kind=${key}]`).first().click();
    await page.locator("dialog[open] [required]").first().fill("New entry");
    await page.click("dialog[open] .main"); await noDialog();
    assert(JSON.stringify((await profile())[key]).includes("New entry"), `${key} not saved`);
  }
});
step("Add Record in the top bar", async () => {
  await page.click("#add-record");
  await page.selectOption("#new-kind", "awards_medals");
  await page.fill(".drawer [name=title]", "Regional Prize");
  await page.uncheck(".drawer [name=on_resume]");
  await page.click(".drawer form .main"); await noDialog();
  assert(JSON.stringify(await profile()).includes("Regional Prize"));
});
step("importing a resume and a LinkedIn paste", async () => {
  await more("vault", "Import"); await page.click(".tools [data-do=importResume]");
  await page.fill("#resume-text", "Sam Lee\nsam@example.com\n\nExperience\nBackend Engineer, Fabrikam   Jan 2021 – Mar 2023\n• Built a billing service used by 40 teams\n\nSkills\nLanguages: Python, Rust");
  await page.click("dialog[open] [data-do=read]");
  await $("#found-items input").waitFor();
  assert.match(await text("#found-items"), /Backend Engineer/);
  await shot("import");
  await page.click("dialog[open] .main"); await noDialog();
  assert(JSON.stringify((await profile()).experiences).includes("billing service"));
});
step("backup, restore and the copy in this browser", async () => {
  await page.click(".tools > [data-do=openBackup]");
  const backup = await save(() => page.click("dialog[open] a[download]"));
  const data = JSON.parse(backup.body);
  assert(data.vault.projects.length && data.resumes.length === 1);
  await page.fill("#backup-text", '{"nothing": 1}'); await page.click("dialog[open] [data-do=paste]");
  await $(".toast.bad").waitFor();
  await page.setInputFiles("#backup-file", path.join(ROOT, "skill/jstmyrb/examples/sample-vault.json"));
  await noDialog();
  await until(async () => (await profile()).personal_info.name === "Maya Fernandes", "import did not work");
  await page.waitForTimeout(1600);
  assert((await page.evaluate(() => localStorage.getItem("jstmyrb-copy"))).includes("Maya Fernandes"));
  await page.click(".tools > [data-do=openBackup]"); await shot("backup");
  await page.click("dialog[open] [data-do=fromBrowser]"); await noDialog();
  await more("vault", "More"); await page.click("[data-do=history]");
  await until(async () => (await page.locator("dialog[open] .record").count()) > 3, "history is not listed");
  await page.keyboard.press("Escape");
});
step("GitHub and portfolio dialogs", async () => {
  await page.route("**/api/github/repos*", (route) => route.fulfill({ json: { repos: [{ name: "bus", url: "u", description: "<i>x</i>", language: "Go", stars: 2, topics: [], fork: false, updated_at: "2026-01-01", imported: false }] } }));
  await page.route("**/api/github/import", (route) => route.fulfill({ json: { title: "Bus", bullets: [] } }));
  await more("vault", "Import"); await page.click(".tools [data-do=importGitHub]");
  await page.click("dialog[open] [data-do=find]");
  await page.click("dialog[open] [data-do=take]");
  await until(async () => (await text("dialog #repos button")) === "In your vault", "not marked as imported");
  await page.keyboard.press("Escape");
  await page.click("[data-do=publishPortfolio]");
  await page.fill("dialog[open] [name=repo]", "me/site");
  await page.click("dialog[open] [data-do=keep]");
  await until(async () => (await (await page.request.get(`${URL}api/portfolio/settings`)).json()).repo === "me/site", "settings not saved");
  await page.click("dialog[open] footer .main");
  await $("dialog[open] .problem").waitFor();
  assert.match(await text("dialog[open] .problem"), /token/);
  await page.keyboard.press("Escape");
});
step("cover letter drafts itself, is edited, copied, downloaded and kept", async () => {
  await go("letter");
  await frame("letter").locator(".page").waitFor();
  assert.equal(await page.inputValue("#letter-company"), "Contoso");
  assert.match(await frame("letter").locator(".page").innerText(), /Contoso/);
  await frame("letter").locator(".page p").nth(4).click();
  await page.keyboard.type("Hello there. ");
  await shot("letter");
  await page.click("[data-do=copy]");
  assert.match(await page.evaluate(() => navigator.clipboard.readText()), /Hello there\./);
  const file = await save(() => page.click("[data-do=html]"));
  assert.equal(file.name, "Cover_Letter_Contoso_Backend_Engineer.html");
  assert(!file.body.toString().includes("contenteditable"));
  await page.click("[data-do=keep]");
  await page.locator(".toast", { hasText: "Saved" }).last().waitFor();
  await go("resume"); await settled();
  await page.click("[data-do=track]");
  await page.locator(".toast", { hasText: "application" }).last().waitFor();
});
step("Kanban: columns, metrics, moving, editing, searching, deleting", async () => {
  await go("applications");
  assert.equal(await page.locator(".column").count(), 6);
  assert.equal(await page.locator(".column .none").count(), 5);
  assert.equal(await page.locator(".card").count(), 1);
  const links = await page.locator(".card a").evaluateAll((all) => all.map((a) => a.href));
  assert.equal(links.length, 2);
  assert.match(await (await page.request.get(links[0])).text(), /Maya Fernandes/);
  const letter = await (await page.request.get(links[1])).text();
  assert(letter.includes("Hello there.") && !letter.includes("contenteditable"));
  await page.locator(".card").dragTo(page.locator(".column[data-stage=Interview]"));
  await until(async () => (await page.locator(".column[data-stage=Interview] .card").count()) === 1, "drag did not move the card");
  assert.match(await text("#metrics"), /100%\s*Interview rate/);
  await page.locator(".card select").selectOption("Offer");
  await until(async () => (await page.locator(".column[data-stage=Offer] .card").count()) === 1, "stage list did not move the card");
  await page.click(".board-view .page-head [data-do=edit]");
  assert.equal(await page.inputValue("dialog[open] [name=company]"), "Contoso");
  await page.fill("dialog[open] [name=role]", "Analyst"); await page.fill("dialog[open] [name=company]", "Fabrikam");
  await page.fill("dialog[open] [name=next_action_date]", "2027-02-03"); await page.fill("dialog[open] [name=notes]", "Ask about <b>team</b>");
  await page.fill("dialog[open] [name=job_url]", "https://example.com/job");
  await page.click("dialog[open] .main"); await noDialog();
  const card = page.locator(".card", { hasText: "Fabrikam" });
  assert.match(await card.innerText(), /Ask about <b>team<\/b>[\s\S]*Resume[\s\S]*Job/);
  await shot("kanban");
  await page.fill("#crm-search", "fabrikam");
  assert.equal(await page.locator(".card").count(), 1);
  await page.fill("#crm-search", "");
  await card.locator("[data-do=remove]").click(); await card.locator("[data-do=remove]").click();
  await until(async () => (await page.locator(".card").count()) === 1, "not deleted");
});
step("settings save a key without showing it, and the look changes", async () => {
  await page.click("#settings-button");
  await page.fill("dialog[open] [name=openai_api_key]", "sk-test");
  await page.selectOption("#look", "light");
  await page.click("dialog[open] .main");
  await until(async () => (await (await page.request.get(`${URL}api/status`)).json()).ai_provider === "openai", "provider not active");
  await noDialog();
  assert.match(await text("#settings-button"), /OpenAI/);
  await go("resume"); await settled();
  assert.match(await text("[data-do=tailor]"), /Tailor with AI/);
  await shot("light");
  await page.click("#settings-button");
  await $("dialog[open]").waitFor();
  await shot("settings");
  assert(!(await page.content()).includes("sk-test"));
  await page.check("dialog[open] [name=clear_openai]");
  await page.click("dialog[open] .main");
  await until(async () => (await (await page.request.get(`${URL}api/status`)).json()).ai_provider === null, "key not removed");
  await noDialog();
  await page.click("#theme-button");
  assert.equal(await page.getAttribute("html", "data-theme"), "dark");
});
step("a blank vault works", async () => {
  await go("vault");
  await more("vault", "More"); await page.click("[data-do=blank]");
  await until(async () => /0 career/.test(await text("#vault-count")), "not blank");
  await go("resume"); await settled();
  await until(fits, "no preview for an empty vault");
  await go("vault");
  await page.locator(".toast button", { hasText: "Undo" }).last().click();
  await until(async () => (await profile()).personal_info.name === "Maya Fernandes", "undo did not work");
  await go("resume"); await settled();
  await until(async () => (await page.locator("#content .entry").count()) > 4, "the resume stayed empty after undo");
});
step("a server that lost its files gets the vault back from this browser", async () => {
  await go("vault");
  await page.click("[data-do=editDetails]"); await page.fill("dialog[open] [name=name]", "Kept Person"); await page.click("dialog[open] .main"); await noDialog();
  await page.waitForTimeout(1600);
  await page.goto("about:blank");
  await page.request.put(`${URL}api/profile/personal_info`, { data: { name: "Your Name" } }); // what the app treats as a sample
  await page.goto(URL);
  await page.locator(".toast", { hasText: "restored from this browser" }).waitFor();
  await until(async () => (await profile()).personal_info.name === "Kept Person", "not restored");
});
step("phone and tablet: nothing is wider than the screen", async () => {
  for (const [width, height] of [[360, 740], [390, 844], [768, 1024], [1024, 768]]) {
    await page.setViewportSize({ width, height });
    for (const view of ["home", "resume", "vault", "applications", "letter"]) {
      await go(view);
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      assert(wide <= 0, `${view} is ${wide}px too wide at ${width}`);
      if (width === 390) await shot(`phone-${view}`);
    }
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await go("resume");
  await page.click("#view-resume .switch [data-pane=preview]");
  await page.waitForTimeout(200);
  const box = await page.locator("#view-resume .paper").boundingBox();
  assert(box.width > 330 && box.x >= 0 && box.x + box.width <= 390, `preview is ${JSON.stringify(box)}`);
  await shot("phone-preview");
});

(async () => {
  for (let i = 0; i < 60; i++) { try { await fetch(`${URL}api/status`); break; } catch { await new Promise((r) => setTimeout(r, 250)); } }
  browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: Number(process.env.SCALE || 1), acceptDownloads: true, permissions: ["clipboard-read", "clipboard-write"] });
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
      await page.evaluate(() => document.querySelectorAll("dialog[open]").forEach((d) => d.close()));
    }
  }
  problems.forEach((p) => console.log(`PROBLEM  ${p}`));
  await browser.close();
  console.log(failed || problems.length ? `${failed} failed, ${problems.length} problems` : `All ${steps.length} checks passed`);
  process.exitCode = failed || problems.length ? 1 : 0;
})().finally(() => { server.kill(); fs.rmSync(HOME, { recursive: true, force: true }); });
