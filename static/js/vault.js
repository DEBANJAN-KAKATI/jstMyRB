// Vault: the person's whole history. Every change is saved at once and can be undone.
import { $, $$, api, app, busy, dialog, field, fill, html, icon, onAction, plain, rich, run, toast, when } from "./core.js";
import { importLinkedIn, publishPortfolio } from "./sync.js";

const text = (label, name, options) => ({ label, name, ...options });
const SECTIONS = {
  experiences: { title: "Experience", one: "experience", bullets: true, name: (i) => i.role, sub: (i) => [i.company, i.duration, i.location],
    fields: [text("Role", "role", { required: true }), text("Company", "company", { required: true }), text("Dates", "duration", { placeholder: "Jul 2023 – Present" }), text("Location", "location")] },
  projects: { title: "Projects", one: "project", bullets: true, name: (i) => i.title, sub: (i) => [i.context],
    fields: [text("Title", "title", { required: true }), text("Context", "context", { placeholder: "Course project, open source, competition" }), text("Repository link", "github_url", { type: "url" })] },
  education: { title: "Education", one: "education", name: (i) => i.institution, sub: (i) => [i.degree, i.duration, i.gpa],
    fields: [text("Institution", "institution", { required: true }), text("Degree", "degree"), text("Dates", "duration"), text("Grade", "gpa", { placeholder: "3.8 / 4.0" }), text("Location", "location")] },
  patents_certifications: { title: "Patents and certifications", one: "certification", name: (i) => i.title, sub: (i) => [i.type, i.details],
    fields: [text("Type", "type", { placeholder: "Certification or Patent" }), text("Title", "title", { required: true }), text("Details", "details"), text("Date", "date"), text("Link", "url", { type: "url" })] },
  pors_achievements: { title: "Leadership and achievements", one: "achievement", name: (i) => i.title, sub: (i) => [i.details],
    fields: [text("Title", "title", { required: true }), text("Details", "details"), text("Date", "date"), text("Link", "url", { type: "url" })] },
  awards_medals: { title: "Awards", one: "award", name: (i) => i.title, sub: (i) => [i.details],
    fields: [text("Title", "title", { required: true }), text("Details", "details"), text("Date", "date"), text("Link", "url", { type: "url" })] },
};
const GROUPS = { skills: "Skills", coursework: "Coursework" };
const DETAILS = [["Full name", "name"], ["Email", "email", "email"], ["Phone", "phone", "tel"], ["Location", "location"], ["LinkedIn", "linkedin", "url"], ["GitHub", "github", "url"], ["Website", "website", "url"]];
const ORDER = ["personal_info", "experiences", "projects", "skills", "education", "coursework", "patents_certifications", "pors_achievements", "awards_medals"];
const titleOf = (key) => (key === "personal_info" ? "Your details" : GROUPS[key] || SECTIONS[key].title);
const undo = { action: "Undo", onAction: () => app.undo() };
let root, query = "";

const matches = (value) => !query || plain(JSON.stringify(value)).toLowerCase().includes(query);

function entry(key, item) {
  const spec = SECTIONS[key], name = plain(spec.name(item)), check = app.status.invented_bullets.includes(item.id);
  return html`<li class="record">
    <div class="grow"><h3>${name}</h3><p class="sub">${spec.sub(item).map(plain).filter(Boolean).join(", ")}</p>
      ${when(check, html`<p class="warning">Some bullets here were written automatically by an earlier version and contain made-up claims. Replace them before you send a resume.</p>`)}
      ${when(spec.bullets, item.bullets?.length ? html`<ul>${item.bullets.map((b) => html`<li>${rich(b)}</li>`)}</ul>` : html`<p class="quiet">No bullets yet.</p>`)}
      ${when(item.tags?.length || item.visibility === "private", html`<ul class="chips">${item.visibility === "private" ? html`<li>Private</li>` : ""}${(item.tags || []).map((t) => html`<li>${t.replace(/_/g, " ")}</li>`)}</ul>`)}</div>
    <div class="row"><button type="button" class="small" data-do="edit" data-key="${key}" data-id="${item.id}" aria-label="Edit ${name}">Edit</button><button type="button" class="small" data-do="remove" data-key="${key}" data-id="${item.id}" aria-label="Delete ${name}">Delete</button></div></li>`;
}

function sectionBody(key) {
  if (key === "personal_info") {
    const info = app.vault.personal_info;
    return html`<dl class="details">${DETAILS.map(([label, name]) => html`<div><dt>${label}</dt><dd>${plain(info[name]) || html`<span class="quiet">Not set</span>`}</dd></div>`)}</dl>`;
  }
  if (GROUPS[key]) {
    const groups = Object.entries(app.vault[key]).filter(matches);
    return html`<ul class="records">${groups.map(([name, entries]) => html`<li class="record"><div class="grow"><h3>${name.replace(/_/g, " ")}</h3><p class="sub">${entries.map(plain).join(", ") || "Empty"}</p></div>
      <div class="row"><button type="button" class="small" data-do="editGroup" data-key="${key}" data-id="${name}" aria-label="Edit ${name}">Edit</button><button type="button" class="small" data-do="removeGroup" data-key="${key}" data-id="${name}" aria-label="Delete ${name}">Delete</button></div></li>`)}</ul>
      ${when(!groups.length, html`<p class="quiet">${query ? "Nothing matches." : "Nothing here yet."}</p>`)}`;
  }
  const items = app.vault[key].filter(matches);
  return html`<ul class="records">${items.map((item) => entry(key, item))}</ul>${when(!items.length, html`<p class="quiet">${query ? "Nothing matches." : "Nothing here yet."}</p>`)}`;
}

function drawSections() {
  const count = (key) => (key === "personal_info" ? "" : Array.isArray(app.vault[key]) ? app.vault[key].length : Object.keys(app.vault[key]).length);
  fill($("#vault-nav", root), ORDER.map((key) => html`<a href="#vault/${key}">${titleOf(key)} <span>${count(key)}</span></a>`));
  fill($("#vault-body", root), ORDER.filter((key) => !query || key !== "personal_info").map((key) => html`<section id="part-${key}"><div class="row"><h2>${titleOf(key)}</h2><span class="grow"></span>
    <button type="button" class="small" data-do="${key === "personal_info" ? "editInfo" : GROUPS[key] ? "editGroup" : "edit"}" data-key="${key}">${key === "personal_info" ? "Edit" : html`${icon("plus")} Add`}</button></div>${sectionBody(key)}</section>`));
}

// -- editors ----------------------------------------------------------------------------
const lines = (value) => (value || "").split("\n").map((l) => l.trim()).filter(Boolean).map((l) => l.replace(/^[•*-]\s+/, "").replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"));
const toLines = (bullets) => (bullets || []).map((b) => b.replace(/<\/?(?:b|strong)\s*>/gi, "**")).join("\n");
const list = (value) => (value || "").split(/[,\n]/).map((v) => v.trim()).filter(Boolean);
/** Splits on commas, but not inside brackets: "Python (NumPy, Pandas)" is one skill. */
const skills = (value) => (value || "").split(/\n|,(?![^(]*\))/).map((v) => v.trim()).filter(Boolean);

function editItem(key, id) {
  const spec = SECTIONS[key], item = id ? app.vault[key].find((i) => i.id === id) : {};
  const same = (n) => JSON.stringify(item.points_tier?.[n] || []) === JSON.stringify((item.bullets || []).slice(0, n));
  const short = (n) => (same(n) ? "" : toLines(item.points_tier[n]));
  dialog({
    title: id ? `Edit ${spec.one}` : `Add ${spec.one}`, wide: spec.bullets,
    body: html`<div class="pair">${spec.fields.map(({ label, name, ...options }) => field(label, name, plain(item[name]), options))}</div>
      ${when(spec.bullets, html`${field("Bullets", "bullets", toLines(item.bullets), { rows: 7, hint: "One per line, strongest first: a resume with room for one or two uses the first ones. Put **two stars** around words to make them bold." })}
        <details ${short(1) || short(2) ? html`open` : ""}><summary>Use different wording for short versions</summary>
          ${field("When there is room for one bullet", "tier1", short(1), { rows: 2 })}${field("When there is room for two", "tier2", short(2), { rows: 3 })}</details>`)}
      ${field("Tags", "tags", (item.tags || []).join(", "), { hint: "Separate with commas. They help match this to a role." })}
      <label class="check"><input type="checkbox" name="private" ${item.visibility === "private" ? html`checked` : ""}> Keep out of the public portfolio</label>`,
    submit: "Save",
    async onSubmit(values) {
      const body = { ...values, tags: list(values.tags), visibility: values.private ? "private" : "public" };
      if (spec.bullets) {
        body.bullets = lines(values.bullets);
        body.points_tier = { 1: lines(values.tier1).slice(0, 1), 2: lines(values.tier2).slice(0, 2) };
      }
      await (id ? api.put(`/api/profile/items/${key}/${id}`, body) : api.post(`/api/profile/items/${key}`, body));
      await app.changed();
      toast("Saved.", undo);
    },
  });
}

function editGroup(key, name = "") {
  dialog({
    title: name ? `Edit ${GROUPS[key].toLowerCase()}` : `Add ${GROUPS[key].toLowerCase()}`,
    body: html`${field("Group name", "name", name.replace(/_/g, " "), { required: true, placeholder: key === "skills" ? "Programming" : "Mathematics" })}
      ${field(key === "skills" ? "Skills" : "Courses", "entries", (app.vault[key][name] || []).map(plain).join(", "), { rows: 5, hint: "Separate with commas." })}`,
    submit: "Save",
    async onSubmit(values) {
      const unchanged = name && values.name.trim() === name.replace(/_/g, " ");
      await api.put(`/api/profile/groups/${key}`, { name: unchanged ? name : values.name, old_name: name, entries: skills(values.entries) });
      await app.changed();
      toast("Saved.", undo);
    },
  });
}

function editInfo() {
  dialog({
    title: "Your details",
    body: html`<div class="pair">${DETAILS.map(([label, name, type = "text"]) => field(label, name, plain(app.vault.personal_info[name]), { type }))}</div>`,
    submit: "Save",
    async onSubmit(values) { await api.put("/api/profile/personal_info", values); await app.changed(); toast("Saved.", undo); },
  });
}

// -- bringing data in --------------------------------------------------------------------
function importFile() {
  const picker = Object.assign(document.createElement("input"), { type: "file", accept: ".json,application/json" });
  picker.onchange = () => run(async () => {
    let data;
    try { data = JSON.parse(await picker.files[0].text()); } catch { throw new Error("That file is not valid JSON."); }
    await api.post("/api/profile/import", data);
    await app.changed();
    toast("Your vault was replaced with the file.", undo);
  });
  picker.click();
}

function importGitHub() {
  const box = dialog({
    title: "Import from GitHub", wide: true,
    body: html`<div class="row"><label class="field grow"><span>GitHub username</span><input name="username" value="${plain(app.vault.personal_info.github).replace(/^https?:\/\/(www\.)?github\.com\//, "").replace(/\/.*/, "")}"></label><button type="button" data-do="find">Find repositories</button></div>
      <p class="quiet">Only public details are read. Each repository becomes a project with what its description says. Add your results yourself.</p><ul class="records" id="repos"></ul>`,
  });
  const username = () => $("[name=username]", box).value;
  const find = (_, button) => busy(button || $("[data-do=find]", box), "Looking", async () => {
    const { repos } = await api.get(`/api/github/repos?username=${encodeURIComponent(username())}`);
    fill($("#repos", box), repos.length ? repos.map((r) => html`<li class="record"><div class="grow"><h3>${r.name}</h3><p class="sub">${[r.language, r.fork && "fork", r.stars && `${r.stars} stars`, r.updated_at].filter(Boolean).join(", ")}</p><p>${r.description}</p></div>
      <button type="button" class="small" data-do="take" data-repo="${r.name}" ${r.imported ? html`disabled` : ""}>${r.imported ? "In your vault" : "Import"}</button></li>`) : html`<li class="quiet">No public repositories.</li>`);
  });
  onAction(box, {
    find,
    take: async ({ repo }, button) => {
      const project = await busy(button, "Importing", () => api.post("/api/github/import", { username: username(), repo }));
      button.textContent = "In your vault";
      button.disabled = true;
      await app.changed();
      toast(project.bullets.length ? `Imported ${plain(project.title)}.` : `Imported ${plain(project.title)}. It has no description, so add its bullets yourself.`, undo);
    },
  });
  $("form", box).addEventListener("submit", () => run(find));
}

async function history() {
  const versions = await api.get("/api/profile/versions");
  const box = dialog({
    title: "Earlier versions",
    body: versions.length ? html`<p class="quiet">Your vault as it was before each change.</p><ul class="records">${versions.map((v) => html`<li class="record"><div class="grow"><h3>${new Date(v.timestamp).toLocaleString()}</h3><p class="sub">Before: ${v.reason.charAt(0).toLowerCase() + v.reason.slice(1)}</p></div><button type="button" class="small" data-do="restore" data-id="${v.id}">Restore</button></li>`)}</ul>` : html`<p>No changes yet.</p>`,
  });
  onAction(box, { restore: async ({ id }) => { await api.post(`/api/profile/versions/${id}/restore`); box.close(); await app.changed(); toast("Restored.", undo); } });
}

export function start(element) {
  root = element;
  fill(root, html`<div class="page-head"><div><h1>Career vault</h1><p>Everything you have done, in one place. Each resume picks from it.</p></div>
      <div class="row"><input type="search" id="vault-search" placeholder="Search your vault" aria-label="Search your vault">
        <details class="menu"><summary>Import</summary><div><button type="button" data-do="importLinkedIn">LinkedIn data export</button><button type="button" data-do="importGitHub">GitHub repositories</button><button type="button" data-do="importFile">Vault file (JSON)</button></div></details>
        <details class="menu"><summary>More</summary><div><a href="/api/profile/export" download>Download a backup</a><button type="button" data-do="history">Earlier versions</button><button type="button" data-do="publishPortfolio">Publish to portfolio</button><button type="button" data-do="blank">Start a blank vault</button></div></details></div></div>
    <div class="vault"><nav id="vault-nav" aria-label="Vault sections"></nav><div id="vault-body"></div></div>`);
  drawSections();
  app.listeners.push(drawSections);
  $("#vault-search").addEventListener("input", (event) => { query = event.target.value.trim().toLowerCase(); drawSections(); });
  root.addEventListener("click", (event) => $$("details.menu[open]", root).forEach((d) => { if (!d.contains(event.target) || event.target.closest(".menu > div")) d.open = false; }));
  onAction(root, {
    edit: ({ key, id }) => editItem(key, id),
    editGroup: ({ key, id }) => editGroup(key, id),
    editInfo, importFile, importGitHub, importLinkedIn, publishPortfolio, history,
    remove: async ({ key, id }) => { await api.del(`/api/profile/items/${key}/${encodeURIComponent(id)}`); await app.changed(); toast("Deleted.", undo); },
    removeGroup: async ({ key, id }) => { await api.del(`/api/profile/groups/${key}?name=${encodeURIComponent(id)}`); await app.changed(); toast("Deleted.", undo); },
    blank: async () => { await api.post("/api/profile/reset"); await app.changed(); toast("Started a blank vault.", undo); },
  });
}

export function open(part) {
  if (part) document.getElementById(`part-${part}`)?.scrollIntoView();
}
