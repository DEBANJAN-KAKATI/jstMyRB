// Builder: choose content for a job, see it on the page, download it.
import { $, $$, api, app, busy, copy, debounce, dialog, download, fill, html, icon, onAction, plain, run, saved, sheet, toast, when } from "./core.js";

const blank = () => ({ category: "auto", useAi: false, selection: null, tiers: {}, bullets: {}, paper: "a4", fontSize: null, lineHeight: null });
const state = { ...blank(), result: null };
const KINDS = { experiences: "experience_ids", projects: "project_ids" };
let root, layout, latest = 0, zoom = 1;

const itemName = (item) => plain(item.title || item.role);
const remember = () => {
  const { result, ...choices } = state;
  saved.write({ resume: choices, job: app.job });
};

// -- talking to the server ---------------------------------------------------
async function refresh({ autoFit = false, useAi = false } = {}) {
  const ticket = ++latest;
  $(".preview", root).classList.add("loading");
  try {
    const result = await api.post("/api/resume/tailor", {
      category: state.category, company: app.job.company, role: app.job.role, job_text: app.job.text,
      ...(state.selection || {}), tiers: state.tiers, bullets: state.bullets, paper: state.paper,
      font_size: autoFit ? null : state.fontSize, line_height: autoFit ? null : state.lineHeight, use_ai: useAi, auto_fit: autoFit,
    });
    if (ticket !== latest) return null; // a newer change is on its way
    accept(result, autoFit);
    return result;
  } finally { if (ticket === latest) $(".preview", root).classList.remove("loading"); }
}

/** Keep what the server chose, so later edits start from exactly what is on screen. */
function accept(result, autoFit) {
  const { resume } = result;
  state.result = result;
  if (autoFit) state.fontSize = state.lineHeight = null;
  const items = [...resume.experiences, ...resume.projects];
  state.selection = {
    experience_ids: resume.experiences.map((i) => i.id), project_ids: resume.projects.map((i) => i.id),
    skill_groups: resume.skills.map((g) => g.key), coursework_groups: resume.coursework.map((g) => g.key),
  };
  state.tiers = Object.fromEntries(items.map((i) => [i.id, i.selected_tier]));
  state.bullets = Object.fromEntries(items.filter((i) => i.custom).map((i) => [i.id, i.custom]));
  remember();
  drawContent();
  drawPreview();
}

async function tailor(button) {
  readJob();
  const before = copy({ ...state, result: null }), useAi = state.useAi && Boolean(app.status.ai_provider);
  Object.assign(state, { selection: null, tiers: {}, bullets: {} });
  await busy(button, useAi ? "Asking the AI" : "Tailoring", async () => {
    let result;
    try { result = await refresh({ autoFit: true, useAi }); } catch (error) { Object.assign(state, { ...before, result: state.result }); throw error; }
    if (!result) return;
    if (result.ai_error) toast(`${result.ai_error} The resume was tailored without AI.`, { bad: true });
    else toast(app.job.role || app.job.text ? "Tailored to this job." : "Resume built from your vault.", { action: "Undo", onAction: () => { Object.assign(state, { ...before, result: null }); return refresh(); } });
    result.resume.notes.forEach((note) => toast(note, { bad: true }));
  });
  switchPane("preview");
}

// -- left side --------------------------------------------------------------------
function readJob() {
  app.job = { company: $("#job-company").value.trim(), role: $("#job-role").value.trim(), text: $("#job-text").value.trim() };
}

function drawShell() {
  fill(root, html`
    <div class="switch" role="group" aria-label="Show"><button type="button" data-do="pane" data-pane="edit" aria-pressed="true">Edit</button><button type="button" data-do="pane" data-pane="preview" aria-pressed="false">Preview</button></div>
    <div class="side">
      <section>
        <h1>Tailor your resume</h1>
        <div class="pair">
          <label class="field"><span>Role</span><input id="job-role" value="${app.job.role}" placeholder="Backend Engineer" autocomplete="off"></label>
          <label class="field"><span>Company</span><input id="job-company" value="${app.job.company}" placeholder="Contoso" autocomplete="off"></label>
        </div>
        <label class="field"><span>Job description</span><textarea id="job-text" rows="5" placeholder="Paste the posting here">${app.job.text}</textarea></label>
        <label class="field"><span>Focus</span><select id="category"><option value="auto">Detect from the job</option>${app.status.categories.map((c) => html`<option value="${c.key}">${c.title}</option>`)}</select></label>
        <div id="ai-choice"></div>
        <div class="row"><button type="button" class="main grow" data-do="tailor">Tailor resume</button><button type="button" data-do="check">Check the match</button></div>
        <div id="match" aria-live="polite"></div>
      </section>
      <div id="content"></div>
      <section>
        <h2>Page</h2>
        <div class="pair">
          <label class="field"><span>Paper</span><select id="paper"><option value="a4">A4</option><option value="letter">US Letter</option></select></label>
          <label class="field"><span>Type size</span><select id="sizing"><option value="auto">Automatic</option><option value="own">Set by hand</option></select></label>
        </div>
        <div id="sizes" hidden>
          <label class="field"><span>Size <output id="font-out"></output></span><input type="range" id="font-size" min="9" max="11.5" step="0.1"></label>
          <label class="field"><span>Line spacing <output id="line-out"></output></span><input type="range" id="line-height" min="1" max="1.4" step="0.01"></label>
        </div>
      </section>
    </div>
    <div class="preview">
      <div class="toolbar">
        <div class="fit"><div class="meter"><i></i></div><span role="status"></span></div>
        <button type="button" class="small" data-do="fit" hidden></button>
        <button type="button" class="small score" data-do="score"></button>
        <span class="grow"></span>
        <span class="zoom"><button type="button" class="square" data-do="zoom" data-by="0.8" aria-label="Zoom out">&minus;</button><button type="button" class="square" data-do="zoom" data-by="1.25" aria-label="Zoom in">+</button></span>
        <button type="button" data-do="track">Save to applications</button>
        <button type="button" class="main" data-do="pdf">${icon("download")} PDF</button>
        <details class="menu"><summary>More</summary><div>
          <button type="button" data-do="file" data-kind="html">Download HTML</button>
          <button type="button" data-do="file" data-kind="tex">Download LaTeX</button>
          <button type="button" data-do="print">Print</button>
          <button type="button" data-do="again">Start over</button></div></details>
      </div>
      <div class="desk"><div class="paper"><iframe title="Resume preview" sandbox="allow-same-origin allow-modals"></iframe><div class="cut" hidden><span>Page ends here</span></div></div></div>
    </div>`);
}

function drawAiChoice() {
  fill($("#ai-choice", root), app.status.ai_provider
    ? html`<label class="check"><input type="checkbox" id="use-ai" ${state.useAi ? html`checked` : ""}> Let the AI choose and reword, using only facts from the vault</label>` : "");
}

const row = (kind, item, index, total) => html`<li class="entry">
  <div class="entry-top"><div><b>${itemName(item)}</b>${when(item.company, html`<small>${plain(item.company)}</small>`)}${when(item.custom, html`<small class="tag">Reworded for this resume</small>`)}</div>
    <button type="button" class="square" data-do="move" data-kind="${kind}" data-index="${index}" data-by="-1" ${index === 0 ? html`disabled` : ""} aria-label="Move ${itemName(item)} up">${icon("up")}</button>
    <button type="button" class="square" data-do="move" data-kind="${kind}" data-index="${index}" data-by="1" ${index === total - 1 ? html`disabled` : ""} aria-label="Move ${itemName(item)} down">${icon("down")}</button>
    <button type="button" class="square" data-do="drop" data-kind="${kind}" data-id="${item.id}" aria-label="Remove ${itemName(item)}">${icon("close")}</button></div>
  <div class="row"><div class="steps" role="group" aria-label="Bullets for ${itemName(item)}">${[1, 2, 3].map((n) => html`<button type="button" data-do="tier" data-id="${item.id}" data-tier="${n}" aria-pressed="${n === Math.min(Number(item.selected_tier), item.available || 1)}" ${n > Math.max(item.available, 1) ? html`disabled` : ""}>${n}</button>`)}</div>
    <small>${item.available ? "bullets" : "No bullets yet"}</small><span class="grow"></span>
    <button type="button" class="link" data-do="wording" data-kind="${kind}" data-id="${item.id}">Edit wording</button></div>
</li>`;

const groupRow = (key, group) => html`<li class="entry slim"><div><b>${group.category}</b><small>${group.entries}</small></div>
  <button type="button" class="square" data-do="dropGroup" data-kind="${key}" data-id="${group.key}" aria-label="Remove ${group.category}">${icon("close")}</button></li>`;

function drawContent() {
  const { resume } = state.result;
  const block = (title, kind, rows, empty) => html`<section><div class="row"><h2>${title}</h2><span class="grow"></span><button type="button" class="link" data-do="add" data-kind="${kind}">${icon("plus")} Add</button></div>
    ${rows.length ? html`<ul class="entries">${rows}</ul>` : html`<p class="quiet">${empty}</p>`}</section>`;
  fill($("#content", root), html`
    ${block("Experience", "experiences", resume.experiences.map((e, i, all) => row("experiences", e, i, all.length)), "None on this resume.")}
    ${block("Projects", "projects", resume.projects.map((p, i, all) => row("projects", p, i, all.length)), "None on this resume.")}
    ${block("Skills", "skill_groups", resume.skills.map((g) => groupRow("skill_groups", g)), "None on this resume.")}
    ${block("Coursework", "coursework_groups", resume.coursework.map((g) => groupRow("coursework_groups", g)), "None on this resume.")}`);
}

// -- right side ----------------------------------------------------------------------
function drawPreview() {
  const { fit, score, html: page } = state.result;
  const meter = $(".fit", root), over = !fit.fits, full = Math.round(fit.fill * 100);
  meter.classList.toggle("over", over);
  $("i", meter).style.width = `${Math.min(100, full)}%`;
  $("span", meter).textContent = over ? `${Math.max(1, full - 100)}% past one page` : `Fits one page, ${full}% full`;
  const fixer = $("[data-do=fit]", root);
  fixer.hidden = !over && full >= 88;
  fixer.textContent = over ? "Fit to page" : "Fill the page";
  $(".score", root).textContent = score.keywords_scored ? `Score ${score.total_score}` : `Score ${score.total_score}, no job yet`;
  $("[data-do=pdf]", root).disabled = over;
  $("[data-do=pdf]", root).title = over ? "Fit the resume to one page first" : "";

  $("#sizing").value = state.fontSize ? "own" : "auto";
  $("#sizes").hidden = !state.fontSize;
  $("#font-size").value = fit.font_size;
  $("#line-height").value = fit.line_height;
  $("#font-out").textContent = `${fit.font_size.toFixed(1)} pt`;
  $("#line-out").textContent = fit.line_height.toFixed(2);

  $("iframe", root).srcdoc = page;
  if (fit.unsupported.length) toast(`The PDF font has no ${fit.unsupported.join(" ")}. Use Print for those characters.`, { bad: true });
}

/** Browsers space type slightly differently from the PDF, so nudge it to agree about what fits. */
function settle() {
  const doc = $("iframe", root).contentDocument, page = doc && $(".page", doc);
  if (!page || !state.result) return;
  const style = doc.documentElement.style, limit = parseFloat(getComputedStyle(doc.documentElement).getPropertyValue("--h")) * 96 / 72;
  page.style.minHeight = "0";
  let size = state.result.fit.font_size;
  while (state.result.fit.fits && page.offsetHeight > limit && size > 8) style.setProperty("--size", `${(size = Math.round(size * 20 - 1) / 20)}pt`);
  const height = page.offsetHeight;
  page.style.minHeight = "";
  const cut = $(".cut", root);
  cut.hidden = state.result.fit.fits;
  cut.style.setProperty("--at", `${limit}px`);
  layout = sheet($("iframe", root), $(".desk", root), () => Math.max(limit, height));
  layout(zoom);
}

const switchPane = (pane) => {
  root.dataset.pane = pane;
  $$(".switch button", root).forEach((b) => b.setAttribute("aria-pressed", b.dataset.pane === pane));
  layout?.(zoom);
};

// -- dialogs ------------------------------------------------------------------------------
async function addItems(kind) {
  const isGroup = kind.endsWith("_groups");
  let options;
  if (isGroup) {
    const groups = app.vault[kind === "skill_groups" ? "skills" : "coursework"];
    options = Object.entries(groups).filter(([, entries]) => entries.length).map(([key, entries]) => ({ id: key, name: key.replace(/_/g, " "), detail: entries.map(plain).join(", ") }));
  } else {
    options = app.vault[kind].map((item) => ({ id: item.id, name: itemName(item), detail: plain(item.company || item.context || "") }));
    if (kind === "projects" && (app.job.role || app.job.text)) {
      const ranked = await api.get(`/api/projects/rank?q=${encodeURIComponent(`${app.job.role} ${app.job.text}`.slice(0, 1500))}`);
      const place = new Map(ranked.map((r, i) => [r.id, i]));
      options.sort((a, b) => place.get(a.id) - place.get(b.id));
    }
  }
  const field = KINDS[kind] || kind;
  options = options.filter((o) => !state.selection[field].includes(o.id));
  dialog({
    title: { experiences: "Add experience", projects: "Add projects", skill_groups: "Add skills", coursework_groups: "Add coursework" }[kind],
    body: options.length ? html`<ul class="picker">${options.map((o) => html`<li><label><input type="checkbox" name="${o.id}"><span><b>${o.name}</b><small>${o.detail}</small></span></label></li>`)}</ul>`
      : html`<p>Everything in your vault is already on this resume. <a href="#vault" data-close>Add more to the vault</a>.</p>`,
    submit: options.length ? "Add to resume" : "",
    async onSubmit(values) {
      state.selection[field].push(...options.map((o) => o.id).filter((id) => values[id]));
      await refresh();
    },
  });
}

const boldToStars = (text) => String(text).replace(/<\/?(?:b|strong)\s*>/gi, "**");
const starsToBold = (text) => text.trim().replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");

function editWording(kind, id) {
  const item = state.result.resume[kind].find((i) => i.id === id);
  const source = app.vault[kind].find((i) => i.id === id);
  const bullets = item.bullets.length ? item.bullets : [""];
  const box = dialog({
    title: itemName(item), wide: true,
    body: html`<p class="quiet">Put **two stars** around words to make them bold.</p>${bullets.map((b, i) => html`<div class="bullet-edit">
      <label class="field"><span>Bullet ${i + 1} <output></output></span><textarea name="b${i}" rows="3">${boldToStars(b)}</textarea></label><ul class="advice"></ul>
      ${when(app.status.ai_provider, html`<button type="button" class="small" data-do="improve">Suggest a rewrite</button>`)}</div>`)}`,
    extra: html`<label class="check"><input type="checkbox" name="to_vault" checked> Also change my vault</label>`,
    submit: "Save wording",
    async onSubmit(values) {
      const next = bullets.map((_, i) => starsToBold(values[`b${i}`])).filter(Boolean);
      if (values.to_vault) {
        // A bullet worded only for this resume is not in the vault yet, so it is added there.
        const known = source.bullets.slice();
        bullets.forEach((old, i) => {
          const text = starsToBold(values[`b${i}`]), at = known.indexOf(old);
          if (text === old && at >= 0) return;
          if (at >= 0) known.splice(at, 1, ...(text ? [text] : []));
          else if (text) known.splice(i, 0, text);
        });
        await api.put(`/api/profile/items/${kind}/${id}`, { bullets: known });
        delete state.bullets[id];
        await app.changed();
      } else {
        state.bullets[id] = next;
        if (!next.length) throw new Error("Keep at least one bullet, or remove the entry from the resume.");
        await refresh();
      }
      toast(values.to_vault ? "Saved to your vault." : "Changed on this resume only.");
    },
  });
  const check = async (area) => {
    const wrap = area.closest(".bullet-edit"), text = starsToBold(area.value);
    if (!text) { $("output", wrap).textContent = ""; fill($(".advice", wrap), ""); return; }
    const result = await api.post("/api/bullet/critique", { bullet: text });
    $("output", wrap).textContent = `${result.score}/100`;
    fill($(".advice", wrap), result.issues.length ? result.issues.map((i) => html`<li>${i}</li>`) : html`<li class="good">Clear action, result and method.</li>`);
  };
  $$("textarea", box).forEach((area) => { run(() => check(area)); area.addEventListener("input", debounce(() => run(() => check(area)), 350)); });
  onAction(box, {
    improve: (_, button) => busy(button, "Asking the AI", async () => {
      const area = $("textarea", button.closest(".bullet-edit"));
      const { improved, message } = await api.post("/api/bullet/improve", { bullet: starsToBold(area.value), role: app.job.role });
      if (!improved) throw new Error(message);
      area.value = boldToStars(improved);
      await check(area);
    }),
  });
}

function openScore() {
  const { score } = state.result;
  const names = { keywords: "Job keywords", metrics: "Measurable results", action_verbs: "Action verbs", formatting: "Complete sections" };
  dialog({
    title: `Score ${score.total_score} of 100, ${score.status.toLowerCase()}`,
    body: html`<ul class="bars">${Object.entries(names).map(([key, name]) => { const got = score.breakdown[key], max = score.max[key]; return html`<li><span>${name}</span><b>${got === null ? "Add a job to score this" : `${got} of ${max}`}</b><div class="meter"><i style="width:${got === null ? 0 : Math.round(100 * got / max)}%"></i></div></li>`; })}</ul>
      ${when(score.suggestions.length, html`<h3>What would raise it</h3><ul>${score.suggestions.map((s) => html`<li>${s}</li>`)}</ul>`)}
      <p class="quiet">This is a checklist of good practice. Real applicant tracking systems do not publish their scores.</p>`,
  });
}

async function checkMatch(button) {
  readJob();
  remember();
  if (!app.job.text && !app.job.role) throw new Error("Paste the job description first.");
  const result = await busy(button, "Checking", () => api.post("/api/job/analyse", { job_text: app.job.text, role: app.job.role, company: app.job.company }));
  const chips = (list, kind) => html`<ul class="chips ${kind}">${list.map((s) => html`<li>${s}</li>`)}</ul>`;
  fill($("#match", root), result.match_rate === null ? html`<p>No specific skills were found in this text.</p>` : html`
    <p><b>Your vault covers ${result.matched_skills.length} of ${result.hard_skills.length} skills in this job.</b></p>
    ${when(result.matched_skills.length, chips(result.matched_skills, "have"))}
    ${when(result.missing_skills.length, html`<p>Not in your vault. Add any you have:</p>${chips(result.missing_skills, "miss")}`)}`);
}

const documentBody = () => ({ resume: state.result.resume, font_size: state.fontSize, line_height: state.lineHeight, paper: state.paper });

// -- view --------------------------------------------------------------------------------------
export async function start(element) {
  root = element;
  const { resume: choices } = saved.read();
  Object.assign(state, blank(), choices);
  drawShell();
  drawAiChoice();
  $("#category").value = state.category;
  $("#paper").value = state.paper;
  switchPane("edit");
  $("iframe", root).addEventListener("load", settle);
  new ResizeObserver(() => layout?.(zoom)).observe($(".desk", root));

  onAction(root, {
    pane: ({ pane }) => switchPane(pane),
    tailor: (_, button) => tailor(button),
    check: (_, button) => checkMatch(button),
    tier: ({ id, tier }) => { state.tiers[id] = tier; return refresh(); },
    move: ({ kind, index, by }) => { const ids = state.selection[KINDS[kind]], from = Number(index); ids.splice(from + Number(by), 0, ...ids.splice(from, 1)); return refresh(); },
    drop: ({ kind, id }) => { state.selection[KINDS[kind]] = state.selection[KINDS[kind]].filter((i) => i !== id); return refresh(); },
    dropGroup: ({ kind, id }) => { state.selection[kind] = state.selection[kind].filter((i) => i !== id); return refresh(); },
    add: ({ kind }) => addItems(kind),
    wording: ({ kind, id }) => editWording(kind, id),
    score: openScore,
    async fit() {
      const before = copy({ ...state, result: null });
      const result = await refresh({ autoFit: true });
      if (result) toast(result.changes.length ? `${result.changes.join(". ")}.` : "The page is filled.", { action: "Undo", onAction: () => { Object.assign(state, before); return refresh(); } });
    },
    zoom: ({ by }) => { zoom = Math.min(2.5, Math.max(0.5, zoom * Number(by))); layout?.(zoom); },
    pdf: (_, button) => busy(button, "Preparing", () => download("/api/resume/pdf", documentBody())),
    file: ({ kind }) => download(`/api/resume/${kind}`, documentBody()),
    print: () => $("iframe", root).contentWindow.print(),
    async track() {
      readJob();
      remember();
      if (!app.job.company || !app.job.role) { switchPane("edit"); $(app.job.role ? "#job-company" : "#job-role").focus(); throw new Error("Enter the role and company first."); }
      const result = await api.post("/api/tracker", { company: app.job.company, role: app.job.role, job_text: app.job.text, resume: state.result.resume });
      toast(result.created ? "Saved with this exact resume." : "Updated the resume saved for this application.", { action: "Open applications", onAction: () => { location.hash = "#applications"; } });
    },
    again() { app.job = { company: "", role: "", text: "" }; Object.assign(state, blank()); fill($("#match", root), ""); for (const id of ["#job-role", "#job-company", "#job-text"]) $(id).value = ""; $("#category").value = "auto"; $("#paper").value = "a4"; return refresh({ autoFit: true }); },
  });
  root.addEventListener("click", (event) => { $$("details.menu[open]", root).forEach((d) => { if (!d.contains(event.target) || event.target.closest("button")) d.open = false; }); });
  root.addEventListener("change", (event) => run(async () => {
    const { id, value, checked } = event.target;
    if (id === "category") state.category = value;
    else if (id === "use-ai") state.useAi = checked;
    else if (id === "paper") { state.paper = value; await refresh(); }
    else if (id === "sizing") { [state.fontSize, state.lineHeight] = value === "own" ? [state.result.fit.font_size, state.result.fit.line_height] : [null, null]; await refresh(); }
    else if (id.startsWith("job-")) readJob();
    remember();
  }));
  const resize = debounce(() => run(refresh), 180);
  root.addEventListener("input", (event) => {
    if (event.target.id === "font-size") { state.fontSize = Number(event.target.value); $("#font-out").textContent = `${state.fontSize.toFixed(1)} pt`; resize(); }
    if (event.target.id === "line-height") { state.lineHeight = Number(event.target.value); $("#line-out").textContent = state.lineHeight.toFixed(2); resize(); }
  });
  app.listeners.push(() => {
    drawAiChoice();
    // A different vault (imported, restored or cleared) shares no entries with this resume, so choose afresh.
    const known = new Set([...app.vault.experiences, ...app.vault.projects].map((i) => i.id));
    const kept = Object.values(KINDS).flatMap((key) => state.selection?.[key] || []).some((id) => known.has(id));
    if (!kept) Object.assign(state, { selection: null, tiers: {}, bullets: {} });
    return run(() => refresh({ autoFit: !kept }));
  });
  await refresh({ autoFit: !state.selection });
}

export function open() {
  // The letter view shares the same job.
  for (const [id, key] of [["#job-role", "role"], ["#job-company", "company"], ["#job-text", "text"]]) $(id).value = app.job[key];
  layout?.(zoom);
}
