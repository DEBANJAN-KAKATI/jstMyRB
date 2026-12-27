// Saved resumes: keep several versions and come back to any of them.
import { $, api, app, dialog, field, fill, html, icon, onAction, sure, toast } from "./core.js";
import * as builder from "./builder.js";

const when = (value) => new Date(value).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
export const list = () => api.get("/api/resumes");

/** Table rows. The name opens the resume; the job and score give it context. */
export const rows = (resumes) => html`<li class="saved head" aria-hidden="true"><span>Name</span><span>Job</span><span>ATS check</span><span>Updated</span><span></span></li>${resumes.map((r) => html`<li class="saved ${r.id === builder.state.savedId ? "on" : ""}"><button type="button" class="open" data-do="openSaved" data-id="${r.id}">${r.name}${r.id === builder.state.savedId ? html` <span class="tag">Open now</span>` : ""}</button>
  <span>${[r.role, r.company].filter(Boolean).join(" at ") || "General"}</span><span>${r.score}/100 (${r.grade})</span><span>${when(r.updated_at)}</span>
  <span class="row end-row"><button type="button" class="square" data-do="copySaved" data-id="${r.id}" aria-label="Duplicate ${r.name}" title="Duplicate">${icon("copy")}</button>
  <button type="button" class="square" data-do="renameSaved" data-id="${r.id}" data-name="${r.name}" aria-label="Rename ${r.name}" title="Rename">${icon("edit")}</button>
  <button type="button" class="square" data-do="deleteSaved" data-id="${r.id}" aria-label="Delete ${r.name}" title="Delete">${icon("trash")}</button></span></li>`)}`;

/** Button handlers for a list made by rows(). */
export const handlers = (changed) => ({
  async openSaved({ id }) { await builder.openSaved(id); location.hash = "#resume"; toast(`Opened “${builder.state.savedName}”.`); changed(); },
  async copySaved({ id }) { await api.post(`/api/resumes/${id}/copy`); app.workChanged(); changed(); },
  renameSaved({ id, name }) {
    dialog({ title: "Rename resume", body: field("Name", "name", name, { required: true }), submit: "Rename", async onSubmit(values) {
      await api.patch(`/api/resumes/${id}`, values);
      if (id === builder.state.savedId) builder.state.savedName = values.name.trim();
      app.workChanged();
      changed();
    } });
  },
  deleteSaved: ({ id }, button) => sure(button, "Delete?", async () => {
    await api.del(`/api/resumes/${id}`);
    if (id === builder.state.savedId) { builder.state.savedId = null; builder.state.savedName = ""; }
    app.workChanged();
    changed();
  }),
});

export function openList() {
  const box = dialog({ title: "My resumes", wide: true, body: html`<ul class="saved-list"></ul>` });
  const draw = async () => { const resumes = await list(); fill($(".saved-list", box), resumes.length ? rows(resumes) : html`<li class="none">Nothing saved yet. Build a resume, then choose “Save resume”.</li>`); };
  const actions = handlers(draw);
  onAction(box, { ...actions, openSaved: async (data) => { box.close(); await actions.openSaved(data); } });
  return draw();
}

export function saveAs(done = () => {}) {
  const { state } = builder, job = app.job, guess = [job.role, job.company].filter(Boolean).join(", ") || "General resume";
  dialog({
    title: "Save this resume",
    body: html`${field("Name", "name", state.savedName || guess, { required: true })}
      ${state.savedId ? html`<label class="check"><input type="checkbox" name="as_new"> Save as a new resume and leave “${state.savedName}” as it was</label>` : ""}
      <p class="quiet">Keeps the content, wording, design and job. Changes to your vault still show when you open it again.</p>`,
    submit: "Save resume",
    async onSubmit(values) { await builder.save(values.name, Boolean(values.as_new)); done(); toast(`Saved as “${values.name.trim()}”.`, { action: "See all", onAction: openList }); },
  });
}
