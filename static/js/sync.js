// LinkedIn data export import, and publishing a public copy of the vault to a portfolio repository.
import { $, $$, api, app, busy, dialog, field, fill, html, onAction, run, toast, when } from "./core.js";

const NAMES = {
  projects: "projects", experiences: "experience", education: "education", skills: "skills", patents_certifications: "certifications",
  pors_achievements: "achievements", awards_medals: "awards", testimonials: "recommendations", coursework: "coursework", personal_info: "personal details",
};
const nameOf = (section) => NAMES[section] || section;

const readBase64 = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
  reader.onerror = () => reject(new Error("That file could not be read."));
  reader.readAsDataURL(file);
});

export function importLinkedIn() {
  let preview;
  const box = dialog({
    title: "Import from LinkedIn", wide: true,
    body: html`<ol><li>On LinkedIn, open Settings, then Data privacy, then “Get a copy of your data”.</li><li>Choose Positions, Profile, Skills, Education, Certifications, Projects, Honors and Recommendations, or the whole archive.</li><li>LinkedIn emails you a .zip file. Choose it here.</li></ol>
      <label class="field"><span>LinkedIn export</span><input type="file" id="linkedin-file" accept=".zip,application/zip"></label><p class="quiet">Nothing changes until you choose what to import.</p><div id="linkedin-items"></div>`,
    submit: "Import selected",
    async onSubmit() {
      if (!preview) throw new Error("Choose your LinkedIn export first.");
      const keys = $$("#linkedin-items input:checked", box).map((i) => i.value);
      if (!keys.length) throw new Error("Select at least one item.");
      const result = await api.post("/api/linkedin/apply", { import_id: preview.import_id, keys });
      await app.changed();
      toast(`${result.added} added, ${result.updated} updated.`, { action: "Undo", onAction: () => app.undo() });
    },
  });
  const LABEL = { new: "New", changed: "Changed", duplicate: "In your vault" };
  $("#linkedin-file", box).addEventListener("change", (event) => run(async () => {
    const [file] = event.target.files;
    if (!file) return;
    preview = null;
    fill($("#linkedin-items", box), html`<p>Reading the file</p>`);
    try { preview = await api.post("/api/linkedin/import_export", { filename: file.name, data_base64: await readBase64(file) }); } catch (error) { fill($("#linkedin-items", box), html`<p class="warning">${error.message}</p>`); return; }
    const groups = Object.groupBy ? Object.groupBy(preview.items, (i) => i.section) : preview.items.reduce((all, i) => ({ ...all, [i.section]: [...(all[i.section] || []), i] }), {});
    fill($("#linkedin-items", box), Object.entries(groups).map(([section, items]) => html`<h3>${nameOf(section)}</h3><ul class="picker">${items.map((i) => html`<li><label><input type="checkbox" value="${i.key}" ${i.status === "new" ? html`checked` : ""} ${i.status === "duplicate" ? html`disabled` : ""}>
      <span><b>${i.label}</b> <small class="tag">${LABEL[i.status]}</small><small>${i.detail}</small>${Object.entries(i.changes || {}).map(([name, [from, to]]) => html`<small>${name}: ${from || "empty"} becomes ${to}</small>`)}</span></label></li>`)}</ul>`));
  }));
}

export async function publishPortfolio() {
  const [settings, preview] = await Promise.all([api.get("/api/portfolio/settings"), api.get("/api/portfolio/preview")]);
  const { diff, counts, report } = preview;
  const changes = [["Added", diff.added], ["Updated", diff.updated], ["Removed", diff.removed]].filter(([, items]) => items.length);
  const checkbox = (name, label, on) => html`<label class="check"><input type="checkbox" name="${name}" ${on ? html`checked` : ""}> ${label}</label>`;
  const box = dialog({
    title: "Publish to your portfolio", wide: true,
    body: html`<p>This commits a public copy of your vault, <code>data/vault.public.json</code>, to your portfolio repository on GitHub. Your phone number, applications, letters, settings and private entries are never included.</p>
      <div class="pair">${field("Repository", "repo", settings.repo, { placeholder: "owner/portfolio" })}${field("Branch", "branch", settings.branch)}</div>
      ${field("GitHub token", "token", "", { type: "password", autocomplete: "off", placeholder: settings.token_set ? "Saved. Paste a new one to replace it" : "", hint: "A fine-grained token for that repository only, with Contents: Read and write." })}
      <div class="row">${checkbox("show_email", "Include my email", settings.show_email)}${checkbox("show_gpa", "Include my grades", settings.show_gpa)}</div>
      <h3>${preview.first_publish ? "First publish" : "Since you last published"}</h3>
      <p>In the file: ${Object.entries(counts).filter(([, n]) => n).map(([key, n]) => `${nameOf(key)} (${n})`).join(", ") || "nothing yet"}.</p>
      ${when(!preview.first_publish, changes.length ? html`<ul>${changes.map(([label, items]) => html`<li><b>${label}:</b> ${items.map((i) => i.title).join(", ")}</li>`)}</ul>` : html`<p class="quiet">No changes.</p>`)}
      ${when(report.template_bullets_removed, html`<p class="warning">${report.template_bullets_removed} automatically written bullets with made-up claims are left out.</p>`)}
      ${when(report.private_items_excluded, html`<p class="quiet">${report.private_items_excluded} private entries are left out.</p>`)}`,
    extra: html`<button type="button" data-do="keep">Save settings</button><a class="button" href="/api/portfolio/export?download=1" download>Download the file</a>`,
    submit: "Publish",
    async onSubmit(values) {
      await store(values);
      const result = await api.post("/api/portfolio/publish");
      toast("Published to your portfolio.", result.commit_url ? { action: "View commit", onAction: () => window.open(result.commit_url, "_blank", "noopener") } : {});
    },
  });
  const store = (values) => api.post("/api/portfolio/settings", { repo: values.repo, branch: values.branch, token: values.token || null, show_email: Boolean(values.show_email), show_gpa: Boolean(values.show_gpa) });
  onAction(box, { keep: (_, button) => busy(button, "Saving", async () => { await store(Object.fromEntries(new FormData($("form", box)))); toast("Portfolio settings saved."); }) });
}
