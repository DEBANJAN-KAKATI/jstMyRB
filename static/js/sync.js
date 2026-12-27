// Bringing data in (an old resume, LinkedIn), backups, and publishing a public copy of the vault to a portfolio repository.
import { $, $$, api, app, busy, debounce, dialog, field, fill, html, onAction, readBase64, run, saveFile, saved, toast, when } from "./core.js";

const NAMES = {
  projects: "projects", experiences: "experience", education: "education", skills: "skills", patents_certifications: "certifications",
  pors_achievements: "achievements", awards_medals: "awards", other: "other sections", testimonials: "recommendations", coursework: "coursework", personal_info: "personal details",
};
const nameOf = (section) => NAMES[section] || section;

const LABEL = { new: "New", changed: "Changed", duplicate: "In your vault" };
/** Entries found in a document, grouped by section, with a checkbox each. */
function found(items) {
  const groups = {};
  for (const item of items) (groups[item.section] ||= []).push(item);
  return Object.entries(groups).map(([section, entries]) => html`<h3 class="cap">${nameOf(section)}</h3><ul class="picker">${entries.map((i) => html`<li><label><input type="checkbox" value="${i.key}" ${i.status === "new" ? html`checked` : ""} ${i.status === "duplicate" ? html`disabled` : ""}>
    <span><b>${i.label}</b> <small class="tag ${i.status}">${LABEL[i.status]}</small><small>${i.detail}</small>${(i.bullets || []).map((b) => html`<small>• ${b}</small>`)}${Object.entries(i.changes || {}).map(([name, [from, to]]) => html`<small>${name}: ${from || "empty"} becomes ${to}</small>`)}</span></label></li>`)}</ul>`);
}

/** Reads an existing resume or a copied LinkedIn profile, and lets the person choose what to keep. */
export function importResume() {
  let preview;
  const box = dialog({
    title: "📄 Import a resume or profile", wide: true,
    body: html`<p>Upload a resume you already have, or paste its text. A copied LinkedIn profile, or LinkedIn’s “Save to PDF” file, works too.</p>${when(app.status.is_sample, html`<p class="note">The sample person is removed when you import.</p>`)}
      <label class="field"><span>PDF, Word or text file</span><input type="file" id="resume-file" accept=".pdf,.docx,.txt,.md"></label>
      <label class="field"><span>Or paste the text</span><textarea id="resume-text" rows="6" placeholder="Experience&#10;Backend Engineer, Contoso   Jul 2023 – Present&#10;• Built …"></textarea></label>
      <div class="row"><button type="button" data-do="read">Read the text</button><small class="grow">Nothing is saved until you choose what to import.</small></div><div id="found-items"></div>`,
    submit: "Import selected",
    async onSubmit() {
      if (!preview) throw new Error("Choose a file or paste some text first.");
      const keys = $$("#found-items input:checked", box).map((i) => i.value);
      if (!keys.length) throw new Error("Select at least one entry.");
      const { added } = await api.post("/api/import/apply", { import_id: preview.import_id, keys });
      await app.changed();
      toast(`${added} ${added === 1 ? "entry" : "entries"} added to your vault. Check the wording and dates.`, { action: "Undo", onAction: () => app.undo() });
    },
  });
  const area = $("#found-items", box);
  const read = async (body) => {
    preview = null;
    fill(area, html`<p>Reading…</p>`);
    try { preview = await api.post("/api/import/read", body); } catch (error) { fill(area, html`<p class="warning">${error.message}</p>`); return; }
    fill(area, html`<p class="note">Found ${preview.items.length} entries. Documents have no fixed structure, so check each one. You can edit them in the vault afterwards.</p>${found(preview.items)}`);
    area.scrollIntoView({ block: "start" });
  };
  $("#resume-file", box).addEventListener("change", (event) => run(async () => { const [file] = event.target.files; if (file) await read({ filename: file.name, data_base64: await readBase64(file) }); }));
  onAction(box, { read: (_, button) => busy(button, "Reading", () => read({ text: $("#resume-text", box).value })) });
}

// -- backup and the copy kept in this browser ---------------------------------------
const COPY = "jstmyrb-copy";
const readCopy = () => { try { return JSON.parse(localStorage.getItem(COPY)); } catch { return null; } };
const copyWanted = () => saved.read().keepCopy !== false;

const storeCopy = debounce(() => run(async () => {
  if (!copyWanted() || app.status.is_sample) return;
  const backup = await api.get("/api/backup"), at = new Date().toISOString();
  try { localStorage.setItem(COPY, JSON.stringify({ at, backup })); } catch {
    // Too big for the browser's storage: keep the vault, which matters most.
    try { localStorage.setItem(COPY, JSON.stringify({ at, backup: { vault: backup.vault } })); } catch { /* private window or full */ }
  }
}), 1200);

async function restore(data, message) {
  const before = await api.get("/api/profile/versions");
  await api.post("/api/profile/import", data);
  await app.changed();
  app.workChanged();
  toast(message, before.length || !app.status.is_sample ? { action: "Undo", onAction: () => app.undo() } : {});
}

/** A free host such as Vercel forgets its files, so the vault is put back from this browser when the server only has the sample. */
export async function keepBrowserCopy() {
  const kept = readCopy();
  if (app.status.is_sample && kept?.backup?.vault && copyWanted()) await restore(kept.backup, "Your vault was restored from this browser.");
  app.listeners.push(storeCopy);
  app.workListeners.push(storeCopy);
  storeCopy();
}

export function openBackup() {
  const kept = readCopy();
  const box = dialog({
    title: "📥 Sync and back up", wide: true,
    body: html`<section class="block"><h3>1. Save a backup</h3><p class="quiet">Your vault, applications and saved resumes in one file. AI keys are not included.</p>
        <div class="row wrap"><a class="button main" href="/api/backup?download=true" download>⬇ Download backup</a><button type="button" data-do="copyJson">📋 Copy as text</button></div></section>
      <section class="block"><h3>2. Bring it back, here or on another device</h3><p class="quiet">Takes a backup, a vault file or a JSON Resume file. It replaces the vault. Applications and saved resumes are added to those already here.</p>
        <label class="field"><span>Choose a file</span><input type="file" id="backup-file" accept=".json,application/json"></label>
        <label class="field"><span>Or paste the text</span><textarea id="backup-text" rows="4" placeholder='{"vault": …}'></textarea></label>
        <div><button type="button" data-do="paste">Restore from pasted text</button></div></section>
      <section class="block"><h3>3. Copy in this browser</h3><p class="quiet">${kept ? `Last saved ${new Date(kept.at).toLocaleString()}. ` : ""}Used automatically if the server loses your vault, as free hosts do. Turn it off on a shared computer.</p>
        <div class="row wrap"><label class="check"><input type="checkbox" id="keep-copy" ${copyWanted() ? html`checked` : ""}> Keep a copy in this browser</label>${when(kept, html`<button type="button" data-do="fromBrowser">Restore this copy</button>`)}</div></section>`,
  });
  const take = async (text) => {
    let data;
    try { data = JSON.parse(text); } catch { throw new Error("That is not valid JSON. Paste the whole backup, from the first { to the last }."); }
    await restore(data, "Backup restored.");
    box.close();
  };
  $("#backup-file", box).addEventListener("change", (event) => run(async () => { const [file] = event.target.files; if (file) await take(await file.text()); }));
  $("#keep-copy", box).addEventListener("change", (event) => { saved.write({ keepCopy: event.target.checked }); if (event.target.checked) storeCopy(); else localStorage.removeItem(COPY); });
  onAction(box, {
    paste: () => take($("#backup-text", box).value),
    fromBrowser: () => take(JSON.stringify(readCopy().backup)),
    async copyJson() {
      const text = JSON.stringify(await api.get("/api/backup"));
      try { await navigator.clipboard.writeText(text); toast("Backup copied. Paste it on the other device."); } catch { saveFile("jstmyrb-backup.json", text, "application/json"); toast("Copying is blocked here, so the backup was downloaded."); }
    },
  });
}

export function importLinkedIn() {
  let preview;
  const box = dialog({
    title: "Import from LinkedIn", wide: true,
    body: html`<ol><li>On LinkedIn, open Settings, then Data privacy, then “Get a copy of your data”.</li><li>Choose Positions, Profile, Skills, Education, Certifications, Projects, Honors and Recommendations, or the whole archive.</li><li>LinkedIn emails you a .zip file. Choose it here.</li></ol>
      <label class="field"><span>LinkedIn export</span><input type="file" id="linkedin-file" accept=".zip,application/zip"></label><p class="quiet">Nothing changes until you choose what to import. No export yet? <button type="button" class="link" data-do="other">Paste your profile text instead</button></p><div id="linkedin-items"></div>`,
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
  onAction(box, { other() { box.close(); importResume(); } });
  $("#linkedin-file", box).addEventListener("change", (event) => run(async () => {
    const [file] = event.target.files;
    if (!file) return;
    preview = null;
    fill($("#linkedin-items", box), html`<p>Reading the file</p>`);
    try { preview = await api.post("/api/linkedin/import_export", { filename: file.name, data_base64: await readBase64(file) }); } catch (error) { fill($("#linkedin-items", box), html`<p class="warning">${error.message}</p>`); return; }
    fill($("#linkedin-items", box), found(preview.items));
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
