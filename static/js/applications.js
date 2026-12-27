// Board of job applications. Cards move by dragging, or with the stage list on each card.
import { $, $$, api, app, dialog, field, fill, html, onAction, run, toast, when } from "./core.js";

let root, data;

const day = (value) => new Date(`${value}T00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

const card = (a) => html`<li class="card" draggable="true" data-id="${a.id}">
  <h3>${a.role}</h3><p>${a.company}</p>
  ${when(a.notes, html`<p class="notes">${a.notes}</p>`)}
  <p class="facts">${when(a.next_action_date, html`<b>Next: ${day(a.next_action_date)}</b>`)}${when(a.ats_score, html`<span>Score ${a.ats_score}</span>`)}
    ${when(a.has_resume, html`<a href="/api/tracker/${a.id}/resume" target="_blank" rel="noopener">Resume</a>`)}${when(a.has_cover_letter, html`<a href="/api/tracker/${a.id}/cover_letter" target="_blank" rel="noopener">Letter</a>`)}</p>
  <div class="row"><select data-id="${a.id}" aria-label="Stage of ${a.role} at ${a.company}">${app.status.stages.map((s) => html`<option ${s === a.stage ? html`selected` : ""}>${s}</option>`)}</select>
    <button type="button" class="small" data-do="edit" data-id="${a.id}" aria-label="Edit ${a.role} at ${a.company}">Edit</button></div></li>`;

function draw() {
  const { board, metrics } = data, total = Object.values(board).flat().length;
  fill($("#board-summary", root), metrics.sent ? `${metrics.sent} sent, ${metrics.interviews} reached an interview (${metrics.interview_rate}%), ${metrics.offers} ${metrics.offers === 1 ? "offer" : "offers"}` : "No applications sent yet.");
  fill($("#board", root), total ? Object.entries(board).map(([stage, cards]) => html`<section class="column" data-stage="${stage}"><h2>${stage} <span>${cards.length}</span></h2><ul>${cards.map(card)}</ul></section>`)
    : html`<div class="empty"><h2>Keep track of where you applied</h2><p>Tailor a resume and choose “Save to applications”. The exact resume and letter you sent are kept with each one.</p><a class="button main" href="#resume">Tailor a resume</a></div>`);
}

async function move(id, stage) {
  data = await api.patch(`/api/tracker/${id}`, { stage });
  draw();
}

function edit({ id }) {
  const item = id ? Object.values(data.board).flat().find((a) => a.id === id) : { stage: "Applied" };
  const box = dialog({
    title: id ? "Edit application" : "Add an application",
    body: html`<div class="pair">${field("Role", "role", item.role, { required: true })}${field("Company", "company", item.company, { required: true })}
      <label class="field"><span>Stage</span><select name="stage">${app.status.stages.map((s) => html`<option ${s === item.stage ? html`selected` : ""}>${s}</option>`)}</select></label>
      ${field("Next step on", "next_action_date", item.next_action_date, { type: "date" })}</div>${field("Notes", "notes", item.notes, { rows: 4 })}`,
    extra: id ? html`<button type="button" class="danger" data-do="remove">Delete</button>` : "",
    submit: "Save",
    async onSubmit(values) { data = await (id ? api.patch(`/api/tracker/${id}`, values) : api.post("/api/tracker", values)); draw(); },
  });
  onAction(box, {
    remove: async (_, button) => {
      if (button.dataset.sure) { data = await api.del(`/api/tracker/${id}`); box.close(); draw(); toast("Application deleted."); return; }
      button.dataset.sure = "1";
      button.textContent = "Delete for good?";
    },
  });
}

export function start(element) {
  root = element;
  fill(root, html`<div class="page-head"><div><h1>Applications</h1><p id="board-summary"></p></div><button type="button" class="main" data-do="edit">Add an application</button></div><div id="board"></div>`);
  onAction(root, { edit });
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
