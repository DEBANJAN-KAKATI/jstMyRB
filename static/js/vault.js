// Storage Vault: the person's whole history as cards. Every change is saved at once and can be undone.
import { $, api, app, dialog, fill, html, icon, onAction, plain, rich, sure, toast, when } from "./core.js";
import * as builder from "./builder.js";
import { importGitHub } from "./github.js";
import { DETAILS, KINDS, deleteRecord, editDetails, editRecord, entries, toggle, undo } from "./records.js";
import { importLinkedIn, importResume, openBackup, publishPortfolio } from "./sync.js";

export const ORDER = ["projects", "experiences", "skills", "education", "patents_certifications", "pors_achievements", "awards_medals", "coursework", "other"];
let root, query = "", filter = "all";

export const recordCount = () => ORDER.reduce((sum, kind) => sum + entries(kind).length, 0);

function points(item) {
  if (!item.bullets?.length) return html`<p class="quiet">No bullets yet.</p>`;
  return html`<ol class="points">${item.bullets.map((b) => html`<li>${rich(b)}</li>`)}</ol>`;
}

function card(e) {
  const spec = KINDS[e.kind], on = builder.isOn(e.kind, e.id), invented = app.status.invented_bullets.includes(e.id);
  return html`<li class="record" data-kind="${e.kind}"><div class="row top"><h3 class="grow">${e.name}</h3><span class="state ${on ? "in" : ""}">${on ? "In resume" : "In vault"}</span></div>
    ${when(e.sub, html`<p class="sub">${e.sub}</p>`)}
    ${when(invented, html`<p class="warning">Some bullets here were written automatically by an earlier version and contain made-up claims. Replace them before you send a resume.</p>`)}
    ${when(spec.bullets, () => points(e.item))}
    ${when(e.tags.length || e.item?.visibility === "private", html`<p class="tags">${[e.item?.visibility === "private" ? "Private" : "", ...e.tags.map((t) => t.replace(/_/g, " "))].filter(Boolean).join(", ")}</p>`)}
    <div class="row foot"><button type="button" class="link" data-do="edit" data-kind="${e.kind}" data-id="${e.id}" aria-label="Edit ${e.name}">Edit</button><button type="button" class="link" data-do="remove" data-kind="${e.kind}" data-id="${e.id}" aria-label="Delete ${e.name}">Delete</button><span class="grow"></span>
      ${on ? html`<button type="button" class="small" data-do="off" data-kind="${e.kind}" data-id="${e.id}" aria-label="Remove ${e.name} from the resume">Remove from resume</button>` : html`<button type="button" class="small" data-do="on" data-kind="${e.kind}" data-id="${e.id}" aria-label="Add ${e.name} to the resume">Add to resume</button>`}</div></li>`;
}

function details() {
  const info = app.vault.personal_info;
  return html`<section class="group"><div class="row"><h2 class="grow">Your details</h2><button type="button" class="link" data-do="editDetails">Edit details</button></div>
    <div class="record you"><dl class="details">${DETAILS.map(([label, name]) => html`<div><dt>${label}</dt><dd>${plain(info[name]) || html`<span class="quiet">Not set</span>`}</dd></div>`)}</dl>${when(plain(info.summary), html`<p class="sub">${plain(info.summary)}</p>`)}</div></section>`;
}

function draw() {
  const words = query.split(/\s+/).filter(Boolean), total = recordCount();
  $("#vault-count", root).textContent = `${total} career ${total === 1 ? "record" : "records"}. Every resume picks from here, and every change can be undone.`;
  fill($("#vault-filters", root), [["all", "All records", "vault", total], ...ORDER.map((kind) => [kind, KINDS[kind].title, kind, entries(kind).length])].map(([key, label, glyph, count]) => html`<button type="button" data-do="filter" data-key="${key}" aria-pressed="${key === filter}">${icon(glyph)}<span class="grow">${label}</span><small>${count}</small></button>`));
  const found = (e) => words.every((w) => plain(`${e.name} ${e.sub} ${KINDS[e.kind].title} ${JSON.stringify(e.item || e.values)}`).toLowerCase().includes(w));
  const groups = (filter === "all" ? ORDER : [filter]).map((kind) => [kind, entries(kind).filter(found)]).filter(([, all]) => all.length);
  fill($("#vault-cards", root), html`${when(filter === "all" && !query, details)}
    ${groups.map(([kind, all]) => html`<section class="group"><div class="row"><h2 class="grow">${KINDS[kind].title} <small>${all.length}</small></h2><button type="button" class="link" data-do="add" data-kind="${kind}">${icon("plus")} Add ${KINDS[kind].one}</button></div><ul class="cards ${KINDS[kind].bullets ? "" : "compact"}">${all.map(card)}</ul></section>`)}
    ${when(!groups.length, html`<p class="none">${query ? "Nothing matches your search." : html`Nothing here yet. ${filter === "all" ? html`<button type="button" class="link" data-do="importResume">Import a resume you already have</button> or add your first record above.` : html`<button type="button" class="link" data-do="add" data-kind="${filter}">Add ${KINDS[filter].one}</button>`}`}</p>`)}`);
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
  const item = (task, glyph, label, kind = "") => html`<button type="button" data-do="${task}" data-kind="${kind}">${icon(glyph)} ${label}</button>`;
  fill(root, html`<header class="page-head"><div class="grow"><h1>Career vault</h1><p id="vault-count"></p></div>
      <div class="row wrap tools"><button type="button" data-do="openBackup">Back up and sync</button><button type="button" data-do="publishPortfolio">Publish portfolio</button>
        <details class="menu"><summary>Import</summary><div>${item("importResume", "resume", "Resume file or text")}${item("importLinkedIn", "person", "LinkedIn export")}${item("importGitHub", "code", "GitHub repositories")}${item("openBackup", "backup", "Backup or JSON Resume")}</div></details>
        <details class="menu"><summary>More</summary><div>${item("history", "history", "Earlier versions")}${item("blank", "trash", "Start a blank vault")}</div></details>
        <details class="menu"><summary class="main">Add record</summary><div>${ORDER.map((kind) => item("add", kind, KINDS[kind].one.replace(/^./, (c) => c.toUpperCase()), kind))}</div></details></div></header>
    <div class="shelf"><div id="vault-filters" role="group" aria-label="Show"></div>
      <div class="stack-lg"><label class="search">${icon("search")}<input type="search" id="vault-search" placeholder="Search titles, companies, skills, tags and bullets" aria-label="Search your vault"></label><div id="vault-cards"></div></div></div>`);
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
