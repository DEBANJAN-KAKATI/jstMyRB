// Home Hub: where to go next, what is in the vault, and quick imports.
import { $, api, app, fill, html, onAction, plain } from "./core.js";
import * as builder from "./builder.js";
import * as resumes from "./resumes.js";
import { importGitHub } from "./github.js";
import { importLinkedIn, importResume, openBackup } from "./sync.js";
import { recordCount } from "./vault.js";

const CARDS = [
  { to: "resume", tone: "indigo", emoji: "📄", over: "Any template • one or two pages", title: "Resume Builder", go: "Launch Resume Builder", tags: ["AI or offline", "1/2/3 point tiers", "5 templates", "PDF, Word, LaTeX"],
    text: "Tailor a resume to any job. Live page preview, points you can dial up or down, an XYZ critic for every bullet, and your own sections, order and colors." },
  { to: "vault", tone: "amber", emoji: "🗄️", over: "Centralized career database", title: "Storage Vault", go: "Open Storage Vault", tags: ["Search & filters", "Point variations", "Undo & versions", "Import"],
    text: "Every project, job, skill, course, certificate and award you have, in one place. Each resume picks from it, and nothing is lost." },
  { to: "applications", tone: "cyan", emoji: "📊", over: "Recruitment lifecycle", title: "Application CRM Kanban", go: "Open CRM Kanban", tags: ["Funnel metrics", "Drag between stages", "Resume snapshots", "Next steps"],
    text: "Follow each application from Wishlist to Offer. The exact resume and letter you sent stay linked to its card." },
  { to: "letter", tone: "green", emoji: "✉️", over: "Executive correspondence", title: "Cover Letter Studio", go: "Draft Cover Letter", tags: ["AI or offline", "Edit on the page", "Copy, HTML, PDF", "CRM link"],
    text: "A one-page letter in a matching style, written from your real work. Edit it on the page, then print it or save it with the application." },
];
let root;

export async function draw() {
  const info = app.vault.personal_info, first = plain(info.name).split(/\s+/)[0], school = app.vault.education[0], { score } = builder.state.result;
  const [saved, { metrics }] = await Promise.all([resumes.list(), api.get("/api/tracker")]);
  const facts = { resume: `${saved.length} saved`, vault: `${recordCount()} records`, applications: `${metrics.total} tracked`, letter: app.job.company ? `For ${app.job.company}` : "" };
  const about = plain(info.headline) || [plain(school?.institution), plain(school?.degree)].filter(Boolean).join(" • ");
  fill(root, html`<div class="hub">
    <div class="hero">${about ? html`<p class="pill">${about}</p>` : ""}<h1>Where would you like to go today?</h1><p>Welcome${first ? `, ${first}` : ""}. Pick a workspace to tailor resumes, explore your career vault, follow applications or write a cover letter.</p></div>
    <div class="hub-cards">${CARDS.map((c) => html`<a class="hub-card ${c.tone}" href="#${c.to}"><span class="over">${c.over}</span><span class="emoji" aria-hidden="true">${c.emoji}</span><h2>${c.title} ${facts[c.to] ? html`<small>${facts[c.to]}</small>` : ""}</h2><p>${c.text}</p>
      <ul class="chips">${c.tags.map((t) => html`<li>${t}</li>`)}</ul><span class="go">${c.go} →</span></a>`)}</div>
    <div class="ribbon"><b>⚡ Quick integrations:</b><button type="button" class="small" data-do="importResume">📄 Import a resume</button><button type="button" class="small" data-do="importGitHub">🐙 GitHub sync</button><button type="button" class="small" data-do="importLinkedIn">💼 LinkedIn sync</button><button type="button" class="small" data-do="openBackup">📥 Sync / back up vault</button>
      <span class="grow"></span><a class="badge grade-${score.grade[0]}" href="#resume">${score.grade} • ${score.total_score}/100 ATS check</a><span class="badge ${app.status.ai_provider ? "in" : ""}">${app.status.ai_provider ? "✓ AI on" : "Offline mode"}</span></div>
    ${saved.length ? html`<section class="hub-saved"><h2>🗂️ Saved resumes</h2><ul class="saved-list">${resumes.rows(saved)}</ul></section>` : ""}</div>`);
}

export function start(element) {
  root = element;
  onAction(root, { importResume, importGitHub, importLinkedIn, openBackup, ...resumes.handlers(draw) });
  app.listeners.push(() => { if (!root.hidden) draw(); });
}
export const open = () => draw();
