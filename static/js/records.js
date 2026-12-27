// What each kind of vault entry looks like, and the forms to add and edit one.
import { $, api, app, dialog, field, html, plain, run, toast, when } from "./core.js";
import * as builder from "./builder.js";

const text = (label, name, options) => ({ label, name, ...options });
const extra = [text("Title", "title", { required: true }), text("Details", "details"), text("Date", "date"), text("Link", "url", { type: "url" })];
export const SECTIONS = {
  projects: { title: "Projects", one: "project", emoji: "📁", tone: "indigo", bullets: true, name: (i) => i.title, sub: (i) => [i.context],
    fields: [text("Title", "title", { required: true }), text("Context", "context", { placeholder: "Course project, open source, competition" }), text("Repository link", "github_url", { type: "url" })] },
  experiences: { title: "Experience", one: "experience", emoji: "🏢", tone: "green", bullets: true, name: (i) => i.role, sub: (i) => [i.company, i.duration, i.location],
    fields: [text("Role", "role", { required: true }), text("Company", "company", { required: true }), text("Dates", "duration", { placeholder: "Jul 2023 – Present" }), text("Location", "location")] },
  education: { title: "Education", one: "education", emoji: "🎓", tone: "blue", name: (i) => i.institution, sub: (i) => [i.degree, i.duration, i.gpa],
    fields: [text("Institution", "institution", { required: true }), text("Degree", "degree"), text("Dates", "duration"), text("Grade", "gpa", { placeholder: "3.8 / 4.0" }), text("Location", "location")] },
  patents_certifications: { title: "Patents & certifications", one: "patent or certification", emoji: "📜", tone: "amber", name: (i) => i.title, sub: (i) => [i.type, i.details],
    fields: [text("Type", "type", { placeholder: "Certification or Patent" }), ...extra] },
  pors_achievements: { title: "Leadership & achievements", one: "leadership role or achievement", emoji: "🏆", tone: "rose", name: (i) => i.title, sub: (i) => [i.details], fields: extra },
  awards_medals: { title: "Awards", one: "award", emoji: "🎖️", tone: "amber", name: (i) => i.title, sub: (i) => [i.details], fields: extra },
  other: { title: "Your own sections", one: "entry in your own section", emoji: "✨", tone: "cyan", name: (i) => i.title, sub: (i) => [i.section, i.details],
    fields: [text("Section heading", "section", { required: true, placeholder: "Languages, Publications, Volunteering", list: "section-names" }), ...extra] },
};
export const GROUPS = {
  skills: { title: "Skills", one: "skill group", emoji: "🏷️", tone: "cyan", entries: "Skills", placeholder: "Programming" },
  coursework: { title: "Coursework", one: "coursework group", emoji: "📚", tone: "violet", entries: "Courses", placeholder: "Mathematics" },
};
export const KINDS = { ...SECTIONS, ...GROUPS };
export const DETAILS = [["Full name", "name"], ["Headline", "headline"], ["Email", "email", "email"], ["Phone", "phone", "tel"], ["Location", "location"], ["LinkedIn", "linkedin", "url"], ["GitHub", "github", "url"], ["Website", "website", "url"]];
export const undo = { action: "Undo", onAction: () => app.undo() };

const SMALL = new Set(["and", "of", "for", "in"]);
/** "web_tools" becomes "Web Tools"; a name the person typed stays as it is. */
export const groupName = (key) => (/[A-Z ]/.test(key) ? key.replace(/_/g, " ") : key.split("_").map((w, i) => (i && SMALL.has(w) ? w : w === "ai" || w === "ml" ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1))).join(" "));

/** Every vault entry of a kind as {kind, id, name, sub, tags, bullets, item}. */
export function entries(kind) {
  if (GROUPS[kind]) return Object.entries(app.vault[kind]).map(([key, values]) => ({ kind, id: key, name: groupName(key), sub: values.map(plain).join(", "), tags: [], values }));
  const spec = SECTIONS[kind];
  return app.vault[kind].map((item) => ({ kind, id: item.id, name: plain(spec.name(item)), sub: spec.sub(item).map(plain).filter(Boolean).join(" • "), tags: item.tags || [], item }));
}

// -- text in forms: **stars** stand for bold --------------------------------------------
export const toStars = (value) => String(value ?? "").replace(/<\/?(?:b|strong)\s*>/gi, "**");
export const fromStars = (value) => value.trim().replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
const lines = (value) => (value || "").split("\n").map((l) => fromStars(l.replace(/^\s*[•*-]\s+/, ""))).filter(Boolean);
const toLines = (bullets) => (bullets || []).map(toStars).join("\n");
const list = (value) => (value || "").split(/[,\n]/).map((v) => v.trim()).filter(Boolean);
/** Splits on commas, but not inside brackets: "Python (NumPy, Pandas)" is one skill. */
export const splitSkills = (value) => (value || "").split(/\n|,(?![^(]*\))/).map((v) => v.trim()).filter(Boolean);

export function formFor(kind, id) {
  if (GROUPS[kind]) {
    const spec = GROUPS[kind];
    return html`${field("Group name", "name", id ? groupName(id) : "", { required: true, placeholder: spec.placeholder })}
      ${field(spec.entries, "entries", (app.vault[kind][id] || []).map(plain).join(", "), { rows: 4, hint: "Separate with commas." })}`;
  }
  const spec = SECTIONS[kind], item = id ? app.vault[kind].find((i) => i.id === id) : {};
  const same = (n) => JSON.stringify(item.points_tier?.[n] || []) === JSON.stringify((item.bullets || []).slice(0, n));
  const short = (n) => (same(n) ? "" : toLines(item.points_tier[n]));
  return html`<div class="pair">${spec.fields.map(({ label, name, ...options }) => field(label, name, plain(item[name]), options))}</div>
    ${when(kind === "other", html`<datalist id="section-names">${["Languages", "Publications", "Volunteering", "Interests", "Conferences", "Memberships", "Training", "References"].map((n) => html`<option value="${n}">`)}</datalist>`)}
    ${when(spec.bullets, html`${field("Bullets", "bullets", toLines(item.bullets), { rows: 6, hint: "One per line, strongest first: 1 Pt shows the first, 2 Pts the first two, 3 Pts three. Put **two stars** around words to make them bold." })}
      <details ${short(1) || short(2) ? html`open` : ""}><summary>Different wording for 1 Pt and 2 Pts</summary>
        ${field("1 Pt version", "tier1", short(1), { rows: 2 })}${field("2 Pts version", "tier2", short(2), { rows: 3 })}</details>`)}
    ${field("Tags", "tags", (item.tags || []).join(", "), { hint: "Separate with commas. They help match this to a role." })}
    <label class="check"><input type="checkbox" name="private" ${item.visibility === "private" ? html`checked` : ""}> Keep out of the public portfolio</label>`;
}

/** Saves a form made by formFor and returns the entry's id. */
export async function saveForm(kind, id, values) {
  if (GROUPS[kind]) {
    if (!values.name.trim()) throw new Error("Give the group a name.");
    const before = Object.keys(app.vault[kind]), unchanged = id && values.name.trim() === groupName(id);
    const groups = await api.put(`/api/profile/groups/${kind}`, { name: unchanged ? id : values.name, old_name: id || "", entries: splitSkills(values.entries) });
    return Object.keys(groups).find((key) => !before.includes(key)) || Object.keys(groups).find((key) => groupName(key).toLowerCase() === values.name.trim().toLowerCase()) || id;
  }
  const body = { ...values, tags: list(values.tags), visibility: values.private ? "private" : "public" };
  if (SECTIONS[kind].bullets) {
    body.bullets = lines(values.bullets);
    body.points_tier = { 1: lines(values.tier1).slice(0, 1), 2: lines(values.tier2).slice(0, 2) };
  }
  return (await (id ? api.put(`/api/profile/items/${kind}/${id}`, body) : api.post(`/api/profile/items/${kind}`, body))).id;
}

export const onResumeCheck = html`<label class="check"><input type="checkbox" name="on_resume" checked> Also put it on my current resume</label>`;
/** Saves, reloads the vault and, for a new entry, puts it on the resume if asked. */
export async function saveAndPlace(kind, id, values) {
  const savedId = await saveForm(kind, id, values);
  await app.changed();
  if (!id && values.on_resume) await builder.add(kind, savedId);
  toast(!id && values.on_resume ? "Saved to your vault and added to the resume." : "Saved to your vault.", undo);
}

export function editRecord(kind, id = "") {
  const spec = KINDS[kind];
  dialog({ title: `${spec.emoji} ${id ? "Edit" : "Add"} ${spec.one}`, wide: true, body: html`${formFor(kind, id)}${when(!id, onResumeCheck)}`, submit: id ? "Save" : "Save to vault", onSubmit: (values) => saveAndPlace(kind, id, values) });
}

export async function deleteRecord(kind, id) {
  await api.del(GROUPS[kind] ? `/api/profile/groups/${kind}?name=${encodeURIComponent(id)}` : `/api/profile/items/${kind}/${encodeURIComponent(id)}`);
  await app.changed();
  toast("Deleted from your vault.", undo);
}

export function editDetails() {
  const info = app.vault.personal_info;
  const box = dialog({
    title: "👤 Your details", wide: true,
    body: html`<div class="pair">${DETAILS.map(([label, name, type = "text"]) => field(label, name, plain(info[name]), { type, ...(name === "headline" ? { placeholder: "Backend Engineer, 5 years in logistics" } : {}) }))}</div>
      ${field("Summary", "summary", plain(info.summary), { rows: 3, hint: "Optional. One or two sentences shown at the top of every resume, unless you change it there." })}`,
    submit: "Save",
    async onSubmit(values) { await api.put("/api/profile/personal_info", values); await app.changed(); toast("Saved.", undo); },
  });
  $("input", box).focus();
}

/** Puts an entry on the resume or takes it off. */
export const toggle = (kind, id, on, tier) => run(async () => {
  await (on ? builder.add(kind, id, tier) : builder.remove(kind, id));
  toast(on ? "Added to your resume." : "Taken off your resume. It is still in your vault.");
});
