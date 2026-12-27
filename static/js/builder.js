// The resume being built: what is on it, how it looks, and every change to it. No page code here, so any view can use it.
import { api, app, copy, saved, toast } from "./core.js";

const blankStyle = () => ({ template: "classic", font: null, accent: null, pages: 1, order: [], hidden: [], titles: {} });
const blank = () => ({
  mode: "ai", category: "auto", selection: null, entries: null, tiers: {}, bullets: {}, skillEntries: {}, summary: null, headline: null,
  style: blankStyle(), paper: "a4", fontSize: null, lineHeight: null, reasoning: "", usedAi: false, savedId: null, savedName: "",
});
export const state = { ...blank(), result: null };
/** Where each kind of vault entry is kept in the selection. */
const FIELDS = { experiences: "experience_ids", projects: "project_ids", skills: "skill_groups", coursework: "coursework_groups" };
export const ENTRY_SECTIONS = ["education", "patents_certifications", "pors_achievements", "awards_medals", "other"];
const listeners = [], workers = [];
let latest = 0;

export const onResult = (task) => listeners.push(task);
export const onWorking = (task) => workers.push(task);

/** Everything about the resume except the server's last answer. */
export const choices = () => { const { result, ...rest } = state; return copy(rest); };
export const remember = () => saved.write({ resume: choices(), job: app.job });

/** Asks the server for the resume as chosen so far. Returns null when a newer change overtook this one. */
export async function refresh({ autoFit = false, useAi = false } = {}) {
  const ticket = ++latest;
  workers.forEach((task) => task(true));
  try {
    const result = await api.post("/api/resume/tailor", {
      category: state.category, company: app.job.company, role: app.job.role, job_text: app.job.text,
      ...(state.selection || {}), entry_ids: state.entries || {}, tiers: state.tiers, bullets: state.bullets, skill_entries: state.skillEntries,
      summary: state.summary, headline: state.headline, style: state.style, paper: state.paper,
      font_size: autoFit ? null : state.fontSize, line_height: autoFit ? null : state.lineHeight, use_ai: useAi, auto_fit: autoFit,
    });
    if (ticket !== latest) return null;
    accept(result, autoFit);
    return result;
  } finally { if (ticket === latest) workers.forEach((task) => task(false)); }
}

/** Keep what the server chose, so later edits start from exactly what is on screen. */
function accept(result, autoFit) {
  const { resume } = result, items = [...resume.experiences, ...resume.projects];
  state.result = result;
  if (autoFit) state.fontSize = state.lineHeight = null;
  state.selection = {
    experience_ids: resume.experiences.map((i) => i.id), project_ids: resume.projects.map((i) => i.id),
    skill_groups: resume.skills.map((g) => g.key), coursework_groups: resume.coursework.map((g) => g.key),
  };
  state.entries = Object.fromEntries(ENTRY_SECTIONS.map((key) => [key, resume[key].map((i) => i.id)]));
  state.tiers = Object.fromEntries(items.map((i) => [i.id, i.selected_tier]));
  state.bullets = Object.fromEntries(items.filter((i) => i.custom).map((i) => [i.id, i.custom]));
  remember();
  listeners.forEach((task) => task());
}

const idsOf = (kind) => (FIELDS[kind] ? state.selection?.[FIELDS[kind]] : state.entries?.[kind]) || [];
export const isOn = (kind, id) => idsOf(kind).includes(id);
function setIds(kind, ids) {
  if (FIELDS[kind]) state.selection = { ...state.selection, [FIELDS[kind]]: ids };
  else state.entries = { ...state.entries, [kind]: ids };
}

export function add(kind, id, tier) {
  if (!isOn(kind, id)) setIds(kind, [...idsOf(kind), id]);
  if (tier) state.tiers[id] = String(tier);
  return refresh();
}
export function remove(kind, id) { setIds(kind, idsOf(kind).filter((i) => i !== id)); return refresh(); }
export function move(kind, id, by) {
  const ids = [...idsOf(kind)], from = ids.indexOf(id);
  ids.splice(from + by, 0, ...ids.splice(from, 1));
  setIds(kind, ids);
  return refresh();
}
export const setTier = (id, tier) => { state.tiers[id] = String(tier); return refresh(); };
export const setStyle = (changes) => { Object.assign(state.style, changes); return refresh(); };

/** Chooses content afresh for the job or role type. */
export async function tailor({ useAi = false } = {}) {
  const before = choices();
  Object.assign(state, { selection: null, entries: null, tiers: {}, bullets: {}, reasoning: "" });
  let result;
  try { result = await refresh({ autoFit: true, useAi }); } catch (error) { Object.assign(state, before); throw error; }
  if (!result) return null;
  Object.assign(state, { reasoning: result.resume.reasoning, usedAi: result.resume.used_ai });
  remember();
  listeners.forEach((task) => task());
  return { result, undo: () => { Object.assign(state, before); return refresh(); } };
}

/** Makes everything fit the page, and says what changed. */
export async function fitPage() {
  const before = choices(), result = await refresh({ autoFit: true });
  if (result) toast(result.changes.length ? `${result.changes.join(". ")}.` : "The page is filled.", { action: "Undo", onAction: () => { Object.assign(state, before); return refresh(); } });
}

export function startOver() {
  app.job = { company: "", role: "", text: "" };
  Object.assign(state, blank());
  return refresh({ autoFit: true });
}

export const documentBody = () => ({ resume: state.result.resume, font_size: state.fontSize, line_height: state.lineHeight, paper: state.paper });

// -- saved resumes ----------------------------------------------------------------
export async function save(name, asNew = false) {
  const { resume, score } = { resume: state.result.resume, score: state.result.score };
  const summary = { score: score.total_score, grade: score.grade, company: resume.company, role: resume.role, template: state.style.template };
  const id = asNew ? null : state.savedId, body = { name, state: { choices: choices(), job: app.job }, summary };
  const answer = await (id ? api.put(`/api/resumes/${id}`, body) : api.post("/api/resumes", body));
  Object.assign(state, { savedId: answer.id, savedName: name });
  remember();
  app.workChanged();
  return answer;
}

export async function openSaved(id) {
  const { name, state: kept } = await api.get(`/api/resumes/${id}`);
  app.job = { company: "", role: "", text: "", ...kept.job };
  Object.assign(state, blank(), kept.choices, { savedId: id, savedName: name });
  state.style = { ...blankStyle(), ...state.style };
  await refresh();
}

// -- start --------------------------------------------------------------------------
export async function start() {
  Object.assign(state, blank(), saved.read().resume);
  state.style = { ...blankStyle(), ...state.style };
  app.listeners.push(() => {
    // A different vault (imported, restored or cleared) shares no entries with this resume, so choose afresh.
    const known = new Set([...app.vault.experiences, ...app.vault.projects].map((i) => i.id));
    const kept = [...idsOf("experiences"), ...idsOf("projects")].some((id) => known.has(id));
    if (!kept) Object.assign(state, { selection: null, entries: null, tiers: {}, bullets: {}, skillEntries: {}, summary: null, headline: null, reasoning: "" });
    return refresh({ autoFit: !kept }).catch((error) => toast(error.message, { bad: true }));
  });
  await refresh({ autoFit: !state.selection });
}
