// Application CRM: a Kanban board. Cards move by dragging or with the stage list on each card.
import { $, $$, api, app, dialog, field, fill, html, icon, onAction, run, sure, toast, when } from "./core.js";
import * as builder from "./builder.js";

let root, data, query = "";

const day = (value) => new Date(`${value}T00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });
const tone = (score) => (score >= 80 ? "in" : score >= 55 ? "amber" : "rose");
const late = (a) => a.next_action_date && a.next_action_date < new Date().toLocaleDateString("en-CA") && !["Offer", "Rejected"].includes(a.stage);

const card = (a) => html`<li class="card" draggable="true" data-id="${a.id}">
  <div class="row top"><div class="grow"><h3>${a.company}</h3><p class="role">${a.role}</p></div>${when(a.ats_score, html`<span class="badge ${tone(a.ats_score)}" title="ATS check of the saved resume">${a.ats_score}</span>`)}</div>
  ${when(a.notes, html`<p class="notes">${a.notes}</p>`)}
  ${when(a.next_action_date, html`<p class="next ${late(a) ? "late" : ""}">📅 Next step ${day(a.next_action_date)}</p>`)}
  ${when(a.has_resume || a.has_cover_letter || a.job_url, html`<p class="facts">${when(a.has_resume, html`<a href="/api/tracker/${a.id}/resume" target="_blank" rel="noopener">📄 Resume</a>`)}${when(a.has_cover_letter, html`<a href="/api/tracker/${a.id}/cover_letter" target="_blank" rel="noopener">✉️ Letter</a>`)}${when(a.job_url, html`<a href="${a.job_url}" target="_blank" rel="noopener noreferrer">🔗 Job</a>`)}</p>`)}
  <div class="row foot"><select data-id="${a.id}" class="grow" aria-label="Stage of ${a.role} at ${a.company}">${app.status.stages.map((s) => html`<option value="${s}" ${s === a.stage ? html`selected` : ""}>→ ${s}</option>`)}</select>
    <button type="button" class="square" data-do="edit" data-id="${a.id}" aria-label="Edit ${a.role} at ${a.company}">${icon("edit")}</button><button type="button" class="square danger" data-do="remove" data-id="${a.id}" aria-label="Delete ${a.role} at ${a.company}">${icon("close")}</button></div></li>`;

const cards = () => Object.values(data.board).flat();

function draw() {
  const { board, metrics } = data, percent = (value) => (value === null ? "–" : `${value}%`);
  $("#crm-total", root).textContent = `${metrics.total} total ${metrics.total === 1 ? "application" : "applications"}`;
  fill($("#metrics", root), [["", metrics.sent, "Total applied"], ["cyan", percent(metrics.interview_rate), "Interview rate"], ["green", percent(metrics.offer_rate), "Offer rate"]].map(([color, value, label]) => html`<div class="metric ${color}"><b>${value}</b><span>${label}</span></div>`));
  const fits = (a) => `${a.company} ${a.role} ${a.notes}`.toLowerCase().includes(query);
  fill($("#board", root), Object.entries(board).map(([stage, all]) => { const shown = all.filter(fits); return html`<section class="column" data-stage="${stage}"><h2>${stage} <span class="count">${all.length}</span></h2><ul>${shown.map(card)}${when(!shown.length, html`<li class="none">${all.length ? "Nothing matches" : "No applications in this stage"}</li>`)}</ul></section>`; }));
}

async function change(task) { data = await task; draw(); app.workChanged(); }
const move = (id, stage) => change(api.patch(`/api/tracker/${id}`, { stage }));

function edit({ id }) {
  const { job } = app, item = id ? cards().find((a) => a.id === id) : { stage: "Applied", company: job.company, role: job.role };
  dialog({
    title: id ? "Edit application" : "📌 Add application", wide: true,
    body: html`<div class="pair">${field("Company", "company", item.company, { required: true })}${field("Role", "role", item.role, { required: true })}
      <label class="field"><span>Stage</span><select name="stage">${app.status.stages.map((s) => html`<option ${s === item.stage ? html`selected` : ""}>${s}</option>`)}</select></label>
      ${field("Next step on", "next_action_date", item.next_action_date, { type: "date" })}</div>
      ${field("Link to the job", "job_url", item.job_url, { type: "url", placeholder: "https://" })}${field("Notes", "notes", item.notes, { rows: 4, placeholder: "Referral, recruiter, interview questions" })}
      ${when(!id, html`<label class="check"><input type="checkbox" name="attach" checked> Keep my current resume with it (${builder.state.savedName || "the one in the builder"})</label>`)}`,
    submit: id ? "Save" : "Add application",
    async onSubmit({ attach, ...values }) {
      if (id) { await change(api.patch(`/api/tracker/${id}`, values)); return; }
      const same = values.company.trim().toLowerCase() === job.company.toLowerCase() && values.role.trim().toLowerCase() === job.role.toLowerCase();
      const known = cards().some((a) => a.company.toLowerCase() === values.company.trim().toLowerCase() && a.role.toLowerCase() === values.role.trim().toLowerCase());
      await change(api.post("/api/tracker", { ...values, job_text: same ? job.text : "", resume: attach ? builder.state.result.resume : null }));
      toast(known ? "Updated the card you already had for this job." : "Application added.");
    },
  });
}

export function start(element) {
  root = element;
  fill(root, html`<div class="panel crm-head"><div class="grow"><div class="row wrap"><h1>📊 Application Lifecycle CRM</h1><span class="badge" id="crm-total"></span></div><p>Track every application across the recruitment stages, linked to the resume and letter you sent.</p></div>
      <div id="metrics"></div><div class="row wrap"><a class="button small" href="#home">← Back to Hub</a><button type="button" class="small main" data-do="edit">+ Add application</button></div></div>
    <input type="search" id="crm-search" placeholder="🔍 Search company, role or notes" aria-label="Search applications"><div id="board"></div>`);
  $("#crm-search", root).addEventListener("input", (event) => { query = event.target.value.trim().toLowerCase(); draw(); });
  onAction(root, { edit, remove: ({ id }, button) => sure(button, "Delete?", async () => { await change(api.del(`/api/tracker/${id}`)); toast("Application deleted."); }) });
  root.addEventListener("change", (event) => { if (event.target.dataset.id) run(() => move(event.target.dataset.id, event.target.value)); });

  root.addEventListener("dragstart", (event) => {
    const item = event.target.closest?.(".card");
    if (item) { event.dataTransfer.setData("text/plain", item.dataset.id); event.dataTransfer.effectAllowed = "move"; item.classList.add("dragging"); }
  });
  root.addEventListener("dragend", () => $$(".dragging, .over", root).forEach((e) => e.classList.remove("dragging", "over")));
  root.addEventListener("dragover", (event) => {
    const column = event.target.closest?.(".column");
    if (!column || !$(".dragging", root)) return;
    event.preventDefault();
    $$(".column.over", root).forEach((c) => c !== column && c.classList.remove("over"));
    column.classList.add("over");
  });
  root.addEventListener("drop", (event) => {
    const column = event.target.closest?.(".column"), moved = $(".dragging", root);
    if (!column || !moved) return;
    event.preventDefault();
    if (!column.contains(moved)) run(() => move(moved.dataset.id, column.dataset.stage));
  });
}

export async function open() {
  data = await api.get("/api/tracker");
  draw();
}
