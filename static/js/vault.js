// Storage Vault: the person's whole history as cards. Every change is saved at once and can be undone.
import { $, api, app, dialog, fill, html, onAction, plain, rich, sure, toast, when } from "./core.js";
import * as builder from "./builder.js";
import { importGitHub } from "./github.js";
import { DETAILS, KINDS, deleteRecord, editDetails, editRecord, entries, toggle, undo } from "./records.js";
import { importLinkedIn, importResume, openBackup, publishPortfolio } from "./sync.js";

const ORDER = ["projects", "experiences", "skills", "education", "patents_certifications", "pors_achievements", "awards_medals", "coursework", "other"];
let root, query = "", filter = "all";

export const recordCount = () => ORDER.reduce((sum, kind) => sum + entries(kind).length, 0);

function points(item) {
  if (!item.bullets?.length) return html`<p class="quiet">No bullets yet.</p>`;
  return html`<ol class="points">${item.bullets.map((b, i) => html`<li><b>Pt ${i + 1}:</b> ${rich(b)}</li>`)}</ol>`;
}

function card(e) {
  const spec = KINDS[e.kind], on = builder.isOn(e.kind, e.id), invented = app.status.invented_bullets.includes(e.id);
  return html`<li class="record" data-kind="${e.kind}"><div class="row top"><span class="tone ${spec.tone}">${spec.emoji} ${e.kind === "other" ? plain(e.item.section) : spec.title}</span><span class="grow"></span><span class="badge ${on ? "in" : ""}">${on ? "✓ In resume" : "In vault"}</span></div>
    <h3>${e.name}</h3>${when(e.sub, html`<p class="sub">${e.sub}</p>`)}
    ${when(e.tags.length || e.item?.visibility === "private", html`<p class="hash">${e.item?.visibility === "private" ? "🔒 private " : ""}${e.tags.map((t) => `#${t}`).join(" ")}</p>`)}
    ${when(invented, html`<p class="warning">Some bullets here were written automatically by an earlier version and contain made-up claims. Replace them before you send a resume.</p>`)}
    ${when(spec.bullets, () => points(e.item))}
    <div class="row foot"><button type="button" class="small" data-do="edit" data-kind="${e.kind}" data-id="${e.id}" aria-label="Edit ${e.name}">✏️ Edit</button><button type="button" class="small" data-do="remove" data-kind="${e.kind}" data-id="${e.id}" aria-label="Delete ${e.name}">🗑️</button><span class="grow"></span>
      ${on ? html`<button type="button" class="small danger" data-do="off" data-kind="${e.kind}" data-id="${e.id}" aria-label="Remove ${e.name} from the resume">✕ Remove</button>` : html`<button type="button" class="small main" data-do="on" data-kind="${e.kind}" data-id="${e.id}" aria-label="Add ${e.name} to the resume">+ Add to resume</button>`}</div></li>`;
}

function details() {
  const info = app.vault.personal_info;
  return html`<li class="record you"><div class="row top"><span class="tone indigo">👤 Your details</span><span class="grow"></span><button type="button" class="small" data-do="editDetails">✏️ Edit</button></div>
    <dl class="details">${DETAILS.map(([label, name]) => html`<div><dt>${label}</dt><dd>${plain(info[name]) || html`<span class="quiet">Not set</span>`}</dd></div>`)}</dl>${when(plain(info.summary), html`<p class="sub">${plain(info.summary)}</p>`)}</li>`;
}

function draw() {
  const words = query.split(/\s+/).filter(Boolean), counts = Object.fromEntries(ORDER.map((kind) => [kind, entries(kind).length]));
  const total = recordCount();
  $("#vault-count", root).textContent = `✓ ${total} career ${total === 1 ? "record" : "records"}`;
  fill($("#vault-filters", root), [["all", "All records", total], ...ORDER.map((kind) => [kind, `${KINDS[kind].emoji} ${KINDS[kind].title}`, counts[kind]])].map(([key, label, count]) => html`<button type="button" data-do="filter" data-key="${key}" aria-pressed="${key === filter}">${label} <span>${count}</span></button>`));
  const shown = (filter === "all" ? ORDER : [filter]).flatMap(entries).filter((e) => words.every((w) => plain(`${e.name} ${e.sub} ${KINDS[e.kind].title} ${JSON.stringify(e.item || e.values)}`).toLowerCase().includes(w)));
  fill($("#vault-cards", root), html`${when(filter === "all" && !query, details)}${shown.map(card)}
    ${when(!shown.length, html`<li class="none">${query ? "Nothing matches your search." : html`Nothing here yet. ${filter === "all" ? html`<button type="button" class="link" data-do="importResume">Import a resume you already have</button> or add your first record above.` : html`<button type="button" class="link" data-do="add" data-kind="${filter}">Add ${KINDS[filter].one}</button>`}`}</li>`)}`);
}

async function showHistory() {
  const versions = await api.get("/api/profile/versions");
  const box = dialog({
    title: "Earlier versions",
    body: versions.length ? html`<p class="quiet">Your vault as it was before each change.</p><ul class="records">${versions.map((v) => html`<li class="record"><div class="grow"><h3>${new Date(v.timestamp).toLocaleString()}</h3><p class="sub">Before: ${v.reason.charAt(0).toLowerCase() + v.reason.slice(1)}</p></div><button type="button" class="small" data-do="restore" data-id="${v.id}">Restore</button></li>`)}</ul>` : html`<p>No changes yet.</p>`,
  });
  onAction(box, { restore: async ({ id }) => { await api.post(`/api/profile/versions/${id}/restore`); box.close(); await app.changed(); toast("Restored.", undo); } });
}

export function start(element) {
  root = element;
  const adder = (kind, label, main) => html`<button type="button" class="small ${main ? "main" : ""}" data-do="add" data-kind="${kind}">+ ${label}</button>`;
  fill(root, html`<div class="panel"><div class="row wrap"><h1>🗄️ Storage Vault</h1><span class="badge amber" id="vault-count"></span></div>
      <p>Your career database: projects with 1, 2 and 3 point versions, experience, skills, certificates, coursework, awards and your own sections.</p>
      <div class="row wrap tools"><a class="button small" href="#home">← Back to Hub</a><button type="button" class="small tint cyan" data-do="openBackup">📥 Sync / back up</button><button type="button" class="small tint amber" data-do="publishPortfolio">🌐 Publish to portfolio</button>
        <details class="menu"><summary class="small">⬇ Import</summary><div><button type="button" data-do="importResume">📄 Resume: PDF, Word or text</button><button type="button" data-do="importLinkedIn">💼 LinkedIn export</button><button type="button" data-do="importGitHub">🐙 GitHub repositories</button><button type="button" data-do="openBackup">🗃️ Backup or JSON Resume</button></div></details>
        ${adder("projects", "Add project (1/2/3 Pts)", true)}${adder("experiences", "Add experience")}${adder("skills", "Add skill group")}${adder("pors_achievements", "Add award / POR")}
        <details class="menu"><summary class="small">More</summary><div>${["education", "patents_certifications", "awards_medals", "coursework", "other"].map((kind) => html`<button type="button" data-do="add" data-kind="${kind}">${KINDS[kind].emoji} Add ${KINDS[kind].one}</button>`)}<button type="button" data-do="history">🕘 Earlier versions</button><button type="button" data-do="blank">🧹 Start a blank vault</button></div></details>
        <a class="button small tint amber" href="#resume">📄 Resume canvas</a></div></div>
    <input type="search" id="vault-search" placeholder="🔍 Search projects, skills, companies, keywords, tags or bullet text" aria-label="Search your vault">
    <div id="vault-filters" role="group" aria-label="Show"></div><ul id="vault-cards"></ul>`);
  draw();
  app.listeners.push(draw);
  builder.onResult(draw);
  $("#vault-search").addEventListener("input", (event) => { query = event.target.value.trim().toLowerCase(); draw(); });
  onAction(root, {
    add: ({ kind }) => editRecord(kind), edit: ({ kind, id }) => editRecord(kind, id), editDetails,
    on: ({ kind, id }) => toggle(kind, id, true), off: ({ kind, id }) => toggle(kind, id, false),
    remove: ({ kind, id }, button) => sure(button, "Delete?", () => deleteRecord(kind, id)),
    filter: ({ key }) => { filter = key; draw(); },
    importResume, importGitHub, importLinkedIn, publishPortfolio, openBackup, history: showHistory,
    blank: async () => { await api.post("/api/profile/reset"); await app.changed(); toast("Started a blank vault.", undo); },
  });
}

export function open(part) {
  if (part === "personal_info") { filter = "all"; draw(); editDetails(); window.history.replaceState(null, "", "#vault"); } else if (KINDS[part]) { filter = part; draw(); }
}
