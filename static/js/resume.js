// Resume Builder: choose content for a job, shape it, see it on the page, download it.
import { $, $$, api, app, busy, debounce, dialog, download, field, fill, html, icon, onAction, plain, run, sheet, toast, when } from "./core.js";
import * as builder from "./builder.js";
import { openDrawer } from "./drawer.js";
import { SECTIONS, fromStars, splitSkills, toStars, undo } from "./records.js";
import { openList, saveAs } from "./resumes.js";

const { state } = builder;
const ROLES = { quant: "📈 Quant", ai_ml: "🤖 AI / ML", sde: "💻 SDE / Systems", full_stack: "🧩 Full stack", ds: "📊 Data science", product: "🚀 Product", finance: "💰 Finance", chemical: "🧪 Chemical", general: "📄 General" };
const TABS = { ai: "⚡ AI Tailor", offline: "🛠️ Offline Custom", design: "🎨 Design & Sections" };
const ACCENTS = ["#000000", "#1746d1", "#1f3a5f", "#0f5c5c", "#14693f", "#7a1f3d", "#6d28d9", "#b45309"];
let root, layout, zoom = 1, tab = "ai", analysis = null;

// -- job ------------------------------------------------------------------------------
function readJob() {
  if (!$("#job-role")) return;
  app.job = { company: $("#job-company").value.trim(), role: $("#job-role").value.trim(), text: $("#job-text").value.trim() };
  builder.remember();
}

async function tailor(button, { category = "auto", offline = false } = {}) {
  readJob();
  const useAi = !offline && Boolean(app.status.ai_provider), before = state.category;
  state.category = category;
  state.mode = offline ? "offline" : "ai";
  await busy(button, useAi ? "AI is thinking" : "Tailoring", async () => {
    let done;
    try { done = await builder.tailor({ useAi }); } catch (error) { state.category = before; throw error; }
    if (!done) return;
    if (done.result.ai_error) toast(`${done.result.ai_error} The resume was tailored without AI.`, { bad: true });
    else toast(app.job.role || app.job.text ? "Tailored to this job." : "Resume built from your vault.", { action: "Undo", onAction: done.undo });
    done.result.resume.notes.forEach((note) => toast(note, { bad: true }));
  });
  drawTab();
  switchPane("preview");
}

async function parseJob(button) {
  readJob();
  if (!app.job.text && !app.job.role) throw new Error("Paste the job description first.");
  analysis = await busy(button, "Reading", () => api.post("/api/job/analyse", { job_text: app.job.text, role: app.job.role, company: app.job.company }));
  drawAnalysis();
}

function drawAnalysis() {
  const box = $("#match", root);
  if (!box) return;
  if (!analysis) { fill(box, ""); return; }
  const { match_rate: rate, matched_skills: have, missing_skills: miss, jd_domain: domain, summary } = analysis;
  const chips = (list, kind) => html`<ul class="chips ${kind}">${list.map((s) => html`<li>${s}</li>`)}</ul>`;
  fill(box, html`<section class="block"><div class="row"><h2 class="grow">🔍 Job match</h2>${rate === null ? "" : html`<span class="badge ${rate >= 70 ? "in" : rate >= 40 ? "amber" : "rose"}">${rate}% match</span>`}</div>
    <p class="quiet">Domain: <b>${app.status.categories.find((c) => c.key === domain)?.title || "General"}</b>. ${summary}</p>
    ${rate === null ? html`<p>No specific skills were found in this text.</p>` : html`${when(have.length, html`<p><b>In your vault (${have.length})</b></p>${chips(have, "have")}`)}${when(miss.length, html`<p><b>Missing (${miss.length})</b>. Add any you really have:</p>${chips(miss, "miss")}`)}`}</section>`);
}

// -- left side --------------------------------------------------------------------------
function jobCard() {
  const ai = app.status.ai_provider;
  return html`<section class="block"><h2 class="cap">Target company & role</h2>
    <div class="pair"><input id="job-company" value="${app.job.company}" placeholder="Company, e.g. Contoso" aria-label="Company" autocomplete="off"><input id="job-role" value="${app.job.role}" placeholder="Role, e.g. Backend Engineer" aria-label="Role" autocomplete="off"></div>
    <textarea id="job-text" rows="5" placeholder="Paste the job description here" aria-label="Job description">${app.job.text}</textarea>
    <div class="row"><button type="button" class="main grow" data-do="tailor">⚡ ${ai ? "AI Think & Tailor" : "Tailor to this job"}</button><button type="button" data-do="parse">🔍 Parse JD</button></div>
    ${when(!ai, html`<p class="quiet">No AI is set up, so this ranks your vault against the job on this device. <button type="button" class="link" data-do="settings">Configure AI</button></p>`)}
    <button type="button" class="tint amber" data-do="track">📌 Log this version to the CRM</button></section>
    <div id="match" aria-live="polite"></div>${reasoning()}`;
}

const reasoning = () => when(state.reasoning, html`<section class="block tinted"><h2>🧠 ${state.usedAi ? "Strategic AI rationale" : "Why these entries"}</h2><p>${state.reasoning}</p></section>`);

function roleCard() {
  return html`<section class="block"><h2 class="cap">Quick role type</h2><p class="quiet">Builds the resume offline, with no AI. Pick a type, or write any role and press Enter.</p>
    <div class="roles">${app.status.categories.map((c) => html`<button type="button" class="small" data-do="quick" data-key="${c.key}" title="${c.title}" aria-pressed="${state.mode === "offline" && state.category === c.key}">${ROLES[c.key] || c.title}</button>`)}</div>
    <div class="row"><input id="role-type" class="grow" placeholder="Any role: Marketing Manager, Nurse, Teacher" aria-label="Role type" autocomplete="off"><button type="button" class="main" data-do="custom">Build</button></div></section>${reasoning()}`;
}

function designCard() {
  const { style } = state, look = app.status.templates.find((t) => t.key === style.template), accent = style.accent || look.accent;
  const pressed = (on) => html`aria-pressed="${on}"`;
  return html`<section class="block"><h2 class="cap">Template</h2><div class="templates">${app.status.templates.map((t) => html`<button type="button" class="template t-${t.key}" data-do="template" data-key="${t.key}" ${pressed(t.key === style.template)}><span class="mini ${t.align} ${t.heading} ${t.font} ${t.band ? "band" : ""}" style="--a:${t.key === style.template ? accent : t.accent}" aria-hidden="true"><i></i><u></u><s></s><u></u><s></s><s></s></span>${t.name}</button>`)}</div>
      <h2 class="cap">Accent color</h2><div class="row wrap swatches">${ACCENTS.map((c) => html`<button type="button" data-do="accent" data-color="${c}" style="--a:${c}" aria-label="Accent ${c}" ${pressed(c === accent)}></button>`)}<label class="own" title="Any color"><input type="color" id="accent" value="${accent}" aria-label="Your own accent color"></label></div>
      <div class="pair"><label class="field"><span>Font</span><select id="font">${[["serif", "Serif (Times)"], ["sans", "Sans (Helvetica)"]].map(([key, name]) => html`<option value="${key}" ${key === (style.font || look.font) ? html`selected` : ""}>${name}</option>`)}</select></label>
        <label class="field"><span>Length</span><select id="pages"><option value="1">One page</option><option value="2" ${Number(style.pages) === 2 ? html`selected` : ""}>Up to two pages</option></select></label></div></section>
    <section class="block"><h2 class="cap">Header & summary</h2>
      <label class="field"><span>Headline under your name</span><input id="headline" value="${state.headline ?? plain(app.vault.personal_info.headline)}" placeholder="Backend Engineer"></label>
      <label class="field"><span>Summary</span><textarea id="summary" rows="3" placeholder="One or two sentences. Leave empty for none.">${toStars(state.summary ?? app.vault.personal_info.summary)}</textarea></label>
      <div><button type="button" class="small" data-do="writeSummary">✨ ${app.status.ai_provider ? "Write it with AI" : "Draft it from my vault"}</button></div></section>
    <section class="block"><h2 class="cap">Sections</h2><p class="quiet">Reorder, rename or hide any section. Add your own, such as Languages, with “+ Add”.</p>
      <ul class="arrange">${state.result.sections.map((s, i, all) => html`<li class="${s.hidden ? "off" : ""}"><input type="checkbox" data-section="${s.key}" ${s.hidden ? "" : html`checked`} aria-label="Show ${s.title}"><input class="grow" data-title="${s.key}" value="${s.title}" placeholder="${s.usual}" aria-label="Heading of ${s.usual}">
        <button type="button" class="square" data-do="moveSection" data-index="${i}" data-by="-1" ${i === 0 ? html`disabled` : ""} aria-label="Move ${s.title} up">${icon("up")}</button><button type="button" class="square" data-do="moveSection" data-index="${i}" data-by="1" ${i === all.length - 1 ? html`disabled` : ""} aria-label="Move ${s.title} down">${icon("down")}</button></li>`)}</ul>
      <div class="row wrap"><button type="button" class="small" data-do="create" data-kind="other">+ Add a section</button><button type="button" class="link" data-do="resetSections">Reset order and names</button></div></section>`;
}

function drawTab() {
  fill($("#tab-body", root), tab === "design" ? designCard() : tab === "offline" ? roleCard() : jobCard());
  $$(".tabs [data-tab]", root).forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === tab));
  if (tab === "ai") drawAnalysis();
}

function drawShell() {
  fill(root, html`
    <div class="switch" role="group" aria-label="Show"><button type="button" data-do="pane" data-pane="edit" aria-pressed="true">✏️ Tailor & edit</button><button type="button" data-do="pane" data-pane="preview" aria-pressed="false">👁️ Page preview</button></div>
    <div class="side"><div class="row version"><span class="grow" id="version-name"></span><button type="button" class="small" data-do="list">🗂️ My resumes</button><button type="button" class="small main" data-do="save">💾 Save</button></div>
      <div class="tabs" role="tablist">${Object.entries(TABS).map(([key, label]) => html`<button type="button" role="tab" data-do="tab" data-tab="${key}">${label}</button>`)}</div>
      <div id="tab-body"></div>
      <section class="block"><div class="row"><h2 class="cap grow">Typography & page</h2><button type="button" class="link" data-do="autoSize" id="auto-size">Automatic</button></div>
        <div class="pair"><label class="field"><span>Font size <output id="font-out"></output></span><input type="range" id="font-size" min="8.5" max="12" step="0.1"></label><label class="field"><span>Line spacing <output id="line-out"></output></span><input type="range" id="line-height" min="1" max="1.5" step="0.01"></label></div>
        <div class="row"><label class="field grow"><span>Paper</span><select id="paper"><option value="a4">A4</option><option value="letter">US Letter</option></select></label><button type="button" data-do="fit" id="fit-button" class="end">🎯 Fit to page</button></div></section>
      <div id="content"></div></div>
    <div class="preview">
      <div class="toolbar"><a class="button small" href="#home">← Hub</a><span class="badge" id="fit-badge" role="status"></span><button type="button" class="badge" id="score-badge" data-do="score"></button><span class="grow"></span>
        <span class="zoom"><button type="button" class="square" data-do="zoom" data-by="0.8" aria-label="Zoom out">−</button><button type="button" class="square" data-do="zoom" data-by="1.25" aria-label="Zoom in">+</button><button type="button" class="small" data-do="zoomFit">Fit</button><output id="zoom-out"></output></span>
        <button type="button" class="small" data-do="file" data-kind="tex">🧾 LaTeX</button><button type="button" class="small" data-do="file" data-kind="html">🌐 HTML</button><button type="button" class="small" data-do="file" data-kind="docx">📝 Word</button>
        <details class="menu"><summary class="small">More</summary><div><button type="button" data-do="file" data-kind="txt">Plain text, for forms</button><button type="button" data-do="copyText">Copy as plain text</button><button type="button" data-do="file" data-kind="md">Markdown</button><button type="button" data-do="file" data-kind="json">JSON Resume</button><button type="button" data-do="again">Start over</button></div></details>
        <button type="button" class="small" data-do="print">🖨️ Print</button><button type="button" class="small main" data-do="pdf">${icon("download")} PDF</button></div>
      <div class="desk"><div class="paper"><iframe title="Resume preview" sandbox="allow-same-origin allow-modals"></iframe><div class="cut"><span></span></div><div class="cut second" hidden><span></span></div></div></div>
    </div>`);
}

const entryRow = (kind, item, index, total) => {
  const name = plain(item.title || item.role), shown = item.bullets.length;
  const at = html`data-kind="${kind}" data-id="${item.id}"`;
  return html`<li class="entry"><div class="row top"><b class="grow">${SECTIONS[kind].emoji} ${name}</b>
      <div class="steps" role="group" aria-label="Points for ${name}">${[1, 2, 3].map((n) => html`<button type="button" data-do="tier" data-id="${item.id}" data-tier="${n}" aria-pressed="${n === Math.min(Number(item.selected_tier), item.available || 1)}" ${n > Math.max(item.available, 1) ? html`disabled` : ""}>${n} ${n === 1 ? "Pt" : "Pts"}</button>`)}</div>
      <button type="button" class="square danger" data-do="drop" ${at} aria-label="Remove ${name}">${icon("close")}</button></div>
    <div class="row"><small class="grow">${shown ? `${shown} ${shown === 1 ? "bullet" : "bullets"} showing` : "No bullets yet"}${when(item.company || item.context, html` • <i>${plain(item.company || item.context)}</i>`)}${when(item.custom, html` • <span class="tag">Reworded here</span>`)}</small>
      <button type="button" class="square" data-do="move" ${at} data-by="-1" ${index === 0 ? html`disabled` : ""} aria-label="Move ${name} up">${icon("up")}</button><button type="button" class="square" data-do="move" ${at} data-by="1" ${index === total - 1 ? html`disabled` : ""} aria-label="Move ${name} down">${icon("down")}</button>
      <button type="button" class="small" data-do="critic" ${at} aria-label="XYZ critic and wording of ${name}">✨ XYZ Critic</button></div></li>`;
};
const groupRow = (kind, g) => html`<li class="entry"><div class="row top"><b class="grow accent">${kind === "skills" ? "🏷️" : "📚"} ${g.category}</b>${when(kind === "skills", html`<button type="button" class="small" data-do="editSkills" data-id="${g.key}" aria-label="Edit ${g.category} on this resume">✏️ Edit</button>`)}
  <button type="button" class="square danger" data-do="drop" data-kind="${kind}" data-id="${g.key}" aria-label="Remove ${g.category}">${icon("close")}</button></div><small>${g.entries}${when(g.custom, html` • <span class="tag">Changed here</span>`)}</small></li>`;
const plainRow = (kind, item) => { const name = plain(SECTIONS[kind].name(item)); return html`<li class="entry"><div class="row top"><b class="grow">${SECTIONS[kind].emoji} ${name}</b><button type="button" class="square danger" data-do="drop" data-kind="${kind}" data-id="${item.id}" aria-label="Remove ${name}">${icon("close")}</button></div><small>${SECTIONS[kind].sub(item).map(plain).filter(Boolean).join(" • ")}</small></li>`; };

function drawContent() {
  const { resume } = state.result;
  const block = (title, kind, rows) => html`<section class="block" data-block="${kind}"><div class="row"><h2 class="cap grow">${title}</h2><button type="button" class="small tint indigo" data-do="fromVault" data-kind="${kind}">+ Add from vault</button></div>
    ${rows.length ? html`<ul class="entries">${rows}</ul>` : html`<p class="quiet">None on this resume.</p>`}</section>`;
  fill($("#content", root), html`${block("Skills in resume", "skills", resume.skills.map((g) => groupRow("skills", g)))}
    ${block("Projects in resume", "projects", resume.projects.map((p, i, all) => entryRow("projects", p, i, all.length)))}
    ${block("Experience in resume", "experiences", resume.experiences.map((e, i, all) => entryRow("experiences", e, i, all.length)))}
    ${block("Coursework", "coursework", resume.coursework.map((g) => groupRow("coursework", g)))}
    ${builder.ENTRY_SECTIONS.map((kind) => when(app.vault[kind].length, () => block(SECTIONS[kind].title, kind, resume[kind].map((i) => plainRow(kind, i)))))}`);
  $("#version-name", root).textContent = state.savedName || "Not saved yet";
}

// -- right side ----------------------------------------------------------------------------
function drawPreview() {
  const { fit, score, html: page } = state.result, full = Math.round(fit.fill * 100), over = !fit.fits, room = fit.max_pages > 1 ? "2 pages" : "1 page";
  const badge = $("#fit-badge", root);
  badge.className = `badge ${over ? "rose" : "in"}`;
  badge.textContent = over ? `⚠ ${Math.max(1, Math.round((fit.fill - 1) * fit.max_pages * 100))}% too long` : `✓ Fits ${room} (${full}%)`;
  const fixer = $("#fit-button", root);
  fixer.textContent = over ? "🎯 Fit to page" : "🎯 Fill the page";
  fixer.classList.toggle("main", over);
  const grade = $("#score-badge", root);
  grade.className = `badge grade-${score.grade[0]}`;
  grade.textContent = `${score.grade} • ${score.total_score}/100 ATS`;
  $("[data-do=pdf]", root).disabled = over;
  $("[data-do=pdf]", root).title = over ? `Fit the resume to ${room} first` : "";
  $("#auto-size", root).hidden = !state.fontSize;
  $("#paper").value = state.paper;
  $("#font-size").value = fit.font_size;
  $("#line-height").value = fit.line_height;
  $("#font-out").textContent = `${fit.font_size.toFixed(1)} pt`;
  $("#line-out").textContent = fit.line_height.toFixed(2);
  $("iframe", root).srcdoc = page;
  if (fit.unsupported.length) toast(`The PDF font has no ${fit.unsupported.join(" ")}. Use Print or Word for those characters.`, { bad: true });
}

/** Browsers space type slightly differently from the PDF, so nudge it to agree about what fits. */
function settle() {
  const doc = $("iframe", root).contentDocument, page = doc && $(".page", doc);
  if (!page || !state.result) return;
  const { fit } = state.result, style = doc.documentElement.style, base = getComputedStyle(doc.documentElement);
  const sheetHeight = parseFloat(base.getPropertyValue("--h")) * 96 / 72, limit = sheetHeight * fit.max_pages;
  page.style.minHeight = "0";
  let size = parseFloat(base.getPropertyValue("--size"));
  while (fit.fits && page.offsetHeight > limit && size > 7) style.setProperty("--size", `${(size = Math.round(size * 20 - 1) / 20)}pt`);
  const height = page.offsetHeight, pages = Math.max(1, Math.min(fit.max_pages, Math.ceil(height / sheetHeight - 0.005)));
  page.style.minHeight = "";
  const [first, second] = $$(".cut", root);
  first.style.setProperty("--at", `${sheetHeight}px`);
  $("span", first).textContent = fit.max_pages > 1 ? "Page 1 ends about here" : "One-page line";
  second.hidden = fit.max_pages < 2 || pages < 2;
  second.style.setProperty("--at", `${sheetHeight * 2}px`);
  $("span", second).textContent = "Two-page line";
  layout = sheet($("iframe", root), $(".desk", root), () => Math.max(sheetHeight * pages, height));
  applyZoom();
}
function applyZoom() { const scale = layout?.(zoom); if (scale) $("#zoom-out", root).textContent = `${Math.round(scale * 100)}%`; }

function switchPane(pane) {
  root.dataset.pane = pane;
  $$(".switch button", root).forEach((b) => b.setAttribute("aria-pressed", b.dataset.pane === pane));
  applyZoom();
}

// -- dialogs ---------------------------------------------------------------------------------
/** Critique, rewrite and edit the bullets shown for one entry. */
function openCritic({ kind, id }) {
  const item = state.result.resume[kind].find((i) => i.id === id), source = app.vault[kind].find((i) => i.id === id), bullets = item.bullets.length ? item.bullets : [""];
  const box = dialog({
    title: `✨ XYZ Critic: ${plain(item.title || item.role)}`, wide: true,
    body: html`<p class="quiet">A strong bullet says what you did (X), how it was measured (Y) and how you did it (Z). Put **two stars** around words to make them bold.</p>${bullets.map((b, i) => html`<div class="bullet-edit">
      <div class="row wrap"><b>Bullet ${i + 1}</b><span class="badge" data-score></span><span class="badge" data-xyz></span></div><textarea name="b${i}" rows="3" aria-label="Bullet ${i + 1}">${toStars(b)}</textarea><ul class="advice"></ul>
      ${app.status.ai_provider ? html`<button type="button" class="small" data-do="improve">🤖 Suggest a rewrite</button>` : ""}<div class="suggestion" hidden></div></div>`)}
      ${app.status.ai_provider ? "" : html`<p class="quiet">Set up AI to get suggested rewrites. They never add figures you did not give.</p>`}`,
    extra: html`<label class="check"><input type="checkbox" name="to_vault" checked> Also change my vault</label>`,
    submit: "Save wording",
    async onSubmit(values) {
      const next = bullets.map((_, i) => fromStars(values[`b${i}`]));
      if (!next.some(Boolean)) throw new Error("Keep at least one bullet, or remove the entry from the resume.");
      if (values.to_vault) {
        // A bullet worded only for this resume is not in the vault yet, so it is added there.
        const known = source.bullets.slice();
        bullets.forEach((old, i) => {
          const at = known.indexOf(old);
          if (next[i] === old && at >= 0) return;
          if (at >= 0) known.splice(at, 1, ...(next[i] ? [next[i]] : []));
          else if (next[i]) known.splice(i, 0, next[i]);
        });
        await api.put(`/api/profile/items/${kind}/${id}`, { bullets: known });
        delete state.bullets[id];
        await app.changed();
        toast("Saved to your vault.", undo);
      } else {
        state.bullets[id] = next.filter(Boolean);
        await builder.refresh();
        toast("Changed on this resume only.");
      }
    },
  });
  const check = async (area) => {
    const wrap = area.closest(".bullet-edit"), text = fromStars(area.value), score = $("[data-score]", wrap), xyz = $("[data-xyz]", wrap);
    score.hidden = xyz.hidden = !text;
    if (!text) { fill($(".advice", wrap), ""); return; }
    const result = await api.post("/api/bullet/critique", { bullet: text });
    score.className = `badge ${result.score >= 80 ? "in" : result.score >= 50 ? "amber" : "rose"}`;
    score.textContent = `${result.score}/100`;
    xyz.className = `badge ${result.xyz_compliant ? "in" : "amber"}`;
    xyz.textContent = result.xyz_compliant ? "✓ XYZ formula" : "Not XYZ yet";
    fill($(".advice", wrap), [...result.strengths.map((s) => html`<li class="good">${s}</li>`), ...result.issues.map((s) => html`<li>${s}</li>`)]);
  };
  $$("textarea", box).forEach((area) => { run(() => check(area)); area.addEventListener("input", debounce(() => run(() => check(area)), 350)); });
  onAction(box, {
    improve: (_, button) => busy(button, "Asking the AI", async () => {
      const wrap = button.closest(".bullet-edit"), { improved, message } = await api.post("/api/bullet/improve", { bullet: fromStars($("textarea", wrap).value), role: app.job.role });
      if (!improved) throw new Error(message);
      const offer = $(".suggestion", wrap);
      offer.hidden = false;
      offer.dataset.text = toStars(improved);
      fill(offer, html`<p>${plain(improved)}</p><button type="button" class="small main" data-do="apply">Apply & replace</button>`);
    }),
    apply: (_, button) => { const wrap = button.closest(".bullet-edit"), offer = $(".suggestion", wrap); $("textarea", wrap).value = offer.dataset.text; offer.hidden = true; return check($("textarea", wrap)); },
  });
}

function editSkills({ id }) {
  const group = state.result.resume.skills.find((g) => g.key === id);
  dialog({
    title: `✏️ ${group.category}`,
    body: field("Skills shown", "entries", group.entries, { rows: 4, hint: "Separate with commas. This changes only this resume, unless you tick the box below." }),
    extra: html`<label class="check"><input type="checkbox" name="to_vault"> Also change my vault</label>`,
    submit: "Save",
    async onSubmit(values) {
      const entries = splitSkills(values.entries);
      if (!entries.length) throw new Error("Keep at least one skill, or remove the row.");
      if (values.to_vault) {
        await api.put("/api/profile/groups/skills", { name: id, old_name: id, entries });
        delete state.skillEntries[id];
        await app.changed();
      } else { state.skillEntries[id] = entries; await builder.refresh(); }
      toast(values.to_vault ? "Saved to your vault." : "Changed on this resume only.", values.to_vault ? undo : {});
    },
  });
}

function openScore() {
  const { score } = state.result, names = { keywords: "Job keywords", metrics: "Measurable results", action_verbs: "Action verbs", formatting: "Complete sections" };
  dialog({
    title: `🎯 ${score.grade}: ${score.total_score} of 100, ${score.status.toLowerCase()}`,
    body: html`<ul class="bars">${Object.entries(names).map(([key, name]) => { const got = score.breakdown[key], max = score.max[key]; return html`<li><span>${name}</span><b>${got === null ? "Add a job to score this" : `${got} of ${max}`}</b><div class="meter"><i style="width:${got === null ? 0 : Math.round(100 * got / max)}%"></i></div></li>`; })}</ul>
      ${when(score.suggestions.length, html`<h3>What would raise it</h3><ul>${score.suggestions.map((s) => html`<li>${s}</li>`)}</ul>`)}
      <p class="quiet">This is a checklist of good practice. Real applicant tracking systems do not publish their scores.</p>`,
  });
}

async function logToCrm() {
  readJob();
  if (!app.job.company || !app.job.role) { tab = "ai"; drawTab(); switchPane("edit"); $(app.job.role ? "#job-company" : "#job-role").focus(); throw new Error("Enter the company and role first."); }
  const result = await api.post("/api/tracker", { company: app.job.company, role: app.job.role, job_text: app.job.text, resume: state.result.resume });
  app.workChanged();
  toast(result.created ? "Logged with this exact resume." : "Updated the resume saved for this application.", { action: "Open the CRM", onAction: () => { location.hash = "#applications"; } });
}

async function copyText() {
  const response = await fetch("/api/resume/txt", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(builder.documentBody()) });
  if (!response.ok) throw new Error("The text could not be made.");
  try { await navigator.clipboard.writeText(await response.text()); } catch { throw new Error("Copying is blocked here. Download the plain text file instead."); }
  toast("Copied. Paste it into the application form.");
}

// -- view ------------------------------------------------------------------------------------------
function onChange(event) {
  const { id, value, checked, dataset } = event.target, { style } = state;
  if (dataset.section) return builder.setStyle({ hidden: checked ? style.hidden.filter((k) => k !== dataset.section) : [...style.hidden, dataset.section] });
  if (dataset.title) { const titles = { ...style.titles, [dataset.title]: value.trim() }; if (!value.trim()) delete titles[dataset.title]; return builder.setStyle({ titles }); }
  if (id === "paper") { state.paper = value; return builder.refresh(); }
  if (id === "font") return builder.setStyle({ font: value });
  if (id === "pages") { Object.assign(style, { pages: Number(value) }); return builder.fitPage(); }
  if (id === "accent") return builder.setStyle({ accent: value });
  if (id === "headline") { state.headline = value.trim(); return builder.refresh(); }
  if (id === "summary") { state.summary = fromStars(value); return builder.refresh(); }
  if (id.startsWith("job-")) readJob();
  return undefined;
}

function redraw() {
  drawContent();
  drawPreview();
  // Redraw the design tab too, unless the person is typing in it.
  if (tab !== "design") return;
  const focus = document.activeElement?.closest?.("#tab-body") ? document.activeElement : null, key = focus && (focus.id ? `#${focus.id}` : focus.dataset.title ? `[data-title="${focus.dataset.title}"]` : focus.dataset.section ? `[data-section="${focus.dataset.section}"]` : focus.dataset.do ? `[data-do="${focus.dataset.do}"]${focus.dataset.key ? `[data-key="${focus.dataset.key}"]` : focus.dataset.color ? `[data-color="${focus.dataset.color}"]` : ""}` : "");
  drawTab();
  if (key) $(key, root)?.focus();
}

export function start(element) {
  root = element;
  tab = TABS[state.mode] ? state.mode : "ai";
  drawShell();
  drawTab();
  switchPane("edit");
  $("iframe", root).addEventListener("load", settle);
  new ResizeObserver(applyZoom).observe($(".desk", root));
  builder.onWorking((on) => $(".preview", root).classList.toggle("loading", on));
  builder.onResult(redraw);

  onAction(root, {
    pane: ({ pane }) => switchPane(pane),
    tab: ({ tab: next }) => { readJob(); tab = next; if (next !== "design") state.mode = next; builder.remember(); drawTab(); },
    tailor: (_, button) => tailor(button),
    quick: ({ key }, button) => tailor(button, { category: key, offline: true }),
    custom(_, button) {
      const role = $("#role-type").value.trim();
      if (!role) throw new Error("Write a role first, for example Product Manager.");
      app.job.role = role;
      return tailor(button, { offline: true });
    },
    parse: (_, button) => parseJob(button),
    settings: () => $("#settings-button").click(),
    tier: ({ id, tier }) => builder.setTier(id, tier),
    move: ({ kind, id, by }) => builder.move(kind, id, Number(by)),
    drop: ({ kind, id }) => builder.remove(kind, id),
    fromVault: ({ kind }) => openDrawer(kind),
    create: ({ kind }) => openDrawer("new", kind),
    critic: openCritic, editSkills, score: openScore, track: logToCrm, fit: builder.fitPage, save: saveAs, list: openList, copyText,
    autoSize: () => { state.fontSize = state.lineHeight = null; return builder.refresh(); },
    template: ({ key }) => builder.setStyle({ template: key, accent: null, font: null }),
    accent: ({ color }) => builder.setStyle({ accent: color }),
    moveSection: ({ index, by }) => { const order = state.result.sections.map((s) => s.key), from = Number(index); order.splice(from + Number(by), 0, ...order.splice(from, 1)); return builder.setStyle({ order }); },
    resetSections: () => builder.setStyle({ order: [], hidden: [], titles: {} }),
    writeSummary: (_, button) => busy(button, "Writing", async () => { const { text, note } = await api.post("/api/resume_summary", { role: app.job.role, company: app.job.company, job_text: app.job.text }); state.summary = text; await builder.refresh(); if (note) toast(note); }),
    zoom: ({ by }) => { zoom = Math.min(3, Math.max(0.4, zoom * Number(by))); applyZoom(); },
    zoomFit: () => { zoom = 1; applyZoom(); },
    pdf: (_, button) => busy(button, "Preparing", () => download("/api/resume/pdf", builder.documentBody())),
    file: ({ kind }) => download(`/api/resume/${kind}`, builder.documentBody()),
    print: () => $("iframe", root).contentWindow.print(),
    again: async () => { analysis = null; await builder.startOver(); tab = "ai"; drawTab(); },
  });
  root.addEventListener("change", (event) => run(() => onChange(event)));
  root.addEventListener("keydown", (event) => { if (event.key === "Enter" && event.target.id === "role-type") $("[data-do=custom]", root).click(); if (event.key === "Enter" && (event.target.id === "job-role" || event.target.id === "job-company")) $("[data-do=tailor]", root).click(); });
  const resize = debounce(() => run(() => builder.refresh()), 180);
  root.addEventListener("input", (event) => {
    const { id, value } = event.target;
    if (id !== "font-size" && id !== "line-height") return;
    state.fontSize = Number($("#font-size").value);
    state.lineHeight = Number($("#line-height").value);
    $(id === "font-size" ? "#font-out" : "#line-out").textContent = id === "font-size" ? `${Number(value).toFixed(1)} pt` : Number(value).toFixed(2);
    resize();
  });
  app.listeners.push(drawTab);
  redraw();
}

export function open() {
  // The letter view shares the same job, and a saved resume may have been opened elsewhere.
  drawTab();
  drawContent();
  applyZoom();
}
