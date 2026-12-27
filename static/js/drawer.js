// The panel on the right: pick from the vault, or create a new record.
import { $, api, app, fill, html, icon, onAction, plain, rich, run, when } from "./core.js";
import * as builder from "./builder.js";
import { KINDS, SECTIONS, entries, formFor, onResumeCheck, saveAndPlace, toggle } from "./records.js";

const TABS = [["skills", "🏷️ Skills"], ["projects", "📁 Projects"], ["experiences", "🏢 Experience"], ["more", "📎 More"], ["new", "➕ Create new"]];
const MORE = ["education", "coursework", "patents_certifications", "pors_achievements", "awards_medals", "other"];
let panel, tab = "projects", query = "", kind = "projects", rank = new Map();

function card(e) {
  const on = builder.isOn(e.kind, e.id), spec = KINDS[e.kind], bullets = e.item?.bullets || [], tiers = Math.min(3, bullets.length);
  return html`<li class="pick ${on ? "on" : ""}"><div class="row top"><b class="grow">${e.name}</b><span class="badge ${on ? "in" : ""}">${on ? "✓ In resume" : "Available"}</span></div>
    ${when(tab === "more", html`<small class="tone ${spec.tone}">${spec.emoji} ${spec.title}</small>`)}<small>${e.sub}</small>
    ${when(e.tags.length, html`<small class="hash">${e.tags.map((t) => `#${t}`).join(" ")}</small>`)}
    ${when(bullets.length, html`<p class="peek"><b>1-pt preview:</b> ${rich(bullets[0])}</p>`)}
    <div class="row">${on ? html`<button type="button" class="small danger" data-do="off" data-kind="${e.kind}" data-id="${e.id}">✕ Remove from resume</button>`
      : tiers > 1 ? html`<small>Add with</small>${[1, 2, 3].slice(0, tiers).map((n) => html`<button type="button" class="small" data-do="on" data-kind="${e.kind}" data-id="${e.id}" data-tier="${n}" aria-label="Add ${e.name} with ${n} ${n === 1 ? "point" : "points"}">${n} ${n === 1 ? "Pt" : "Pts"}</button>`)}`
        : html`<button type="button" class="small main" data-do="on" data-kind="${e.kind}" data-id="${e.id}" aria-label="Add ${e.name}">+ Add to resume</button>`}</div></li>`;
}

function drawList() {
  if (tab === "new") return;
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const all = (tab === "more" ? MORE : [tab]).flatMap(entries).filter((e) => words.every((w) => `${e.name} ${e.sub} ${e.tags.join(" ")} ${plain((e.item?.bullets || []).join(" "))}`.toLowerCase().includes(w)));
  if (tab === "projects" && rank.size) all.sort((a, b) => (rank.get(a.id) ?? 999) - (rank.get(b.id) ?? 999));
  fill($(".picks", panel), all.length ? all.map(card) : html`<li class="none">${query ? "Nothing matches." : html`Nothing here yet. <button type="button" class="link" data-do="tab" data-tab="new">Create one</button>`}</li>`);
}

function drawForm() {
  fill($(".drawer-body", panel), html`<form id="new-record" novalidate><label class="field"><span>What are you adding?</span><select id="new-kind">${Object.entries(KINDS).map(([key, spec]) => html`<option value="${key}" ${key === kind ? html`selected` : ""}>${spec.emoji} ${spec.title}</option>`)}</select></label>
    <div id="new-fields">${formFor(kind)}</div>${onResumeCheck}<p class="problem" role="alert" hidden></p><button class="main">Save record</button></form>`);
}

function draw() {
  fill($(".drawer-head h2", panel), tab === "new" ? "➕ Create a new record" : "Add from your vault");
  fill($(".drawer-head p", panel), tab === "new" ? "Saved in your vault, ready for every resume." : "Choose what goes on this resume, and with how many points.");
  fill($(".tabs", panel), TABS.map(([key, label]) => html`<button type="button" role="tab" data-do="tab" data-tab="${key}" aria-selected="${key === tab}">${label}</button>`));
  if (tab === "new") { drawForm(); return; }
  fill($(".drawer-body", panel), html`<input type="search" id="drawer-search" value="${query}" placeholder="Search your vault" aria-label="Search your vault"><ul class="picks"></ul>`);
  drawList();
}

/** Projects that suit the job come first. */
async function rankProjects() {
  const job = `${app.job.role} ${app.job.text}`.trim();
  rank = job ? new Map((await api.get(`/api/projects/rank?q=${encodeURIComponent(job.slice(0, 1500))}`)).map((r, i) => [r.id, i])) : new Map();
  drawList();
}

export function openDrawer(which = "projects", newKind = "") {
  query = "";
  if (which === "new") { tab = "new"; kind = newKind || kind; } else tab = MORE.includes(which) ? "more" : which;
  draw();
  if (!panel.open) panel.showModal();
  if (tab === "projects") run(rankProjects);
}

export function start() {
  panel = document.body.appendChild(document.createElement("dialog"));
  panel.className = "drawer";
  panel.setAttribute("aria-label", "Add to resume");
  fill(panel, html`<div class="drawer-head"><div class="grow"><h2></h2><p></p></div><button type="button" class="square" data-do="close" aria-label="Close panel">${icon("close")}</button></div><div class="tabs" role="tablist"></div><div class="drawer-body"></div><footer><button type="button" data-do="close">Close panel</button></footer>`);
  onAction(panel, {
    close: () => panel.close(),
    tab: ({ tab: next }) => { if (next === "new" && SECTIONS[tab] || tab === "skills") kind = tab; openDrawer(next, kind); },
    on: ({ kind: k, id, tier }) => toggle(k, id, true, tier),
    off: ({ kind: k, id }) => toggle(k, id, false),
  });
  panel.addEventListener("close", () => document.body.append($("#toasts")));
  panel.addEventListener("click", (event) => { if (event.target === panel) panel.close(); });
  panel.addEventListener("input", (event) => { if (event.target.id === "drawer-search") { query = event.target.value; drawList(); } });
  panel.addEventListener("change", (event) => { if (event.target.id === "new-kind") { kind = event.target.value; fill($("#new-fields", panel), formFor(kind)); } });
  panel.addEventListener("submit", async (event) => {
    event.preventDefault();
    const problem = $(".problem", panel), button = $("form .main", panel);
    problem.hidden = button.disabled = true;
    try { await saveAndPlace(kind, "", Object.fromEntries(new FormData(event.target))); panel.close(); } catch (error) { problem.textContent = error.message; problem.hidden = false; }
    button.disabled = false;
  });
  builder.onResult(() => { if (panel.open) drawList(); });
}
