// Home: the resume being worked on, what is happening with applications, and what is in the vault.
import { $, api, app, download, fill, html, icon, onAction, plain, sheet, when } from "./core.js";
import * as builder from "./builder.js";
import * as resumes from "./resumes.js";
import { importGitHub } from "./github.js";
import { openDrawer } from "./drawer.js";
import { importLinkedIn, importResume, openBackup } from "./sync.js";
import { KINDS, entries } from "./records.js";
import { ORDER, recordCount } from "./vault.js";

let root, layout;
const day = (value) => new Date(`${value}T00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

function currentResume(count) {
  const { state } = builder, { fit, score } = state.result, look = app.status.templates.find((t) => t.key === state.style.template);
  const facts = [["Job", [app.job.role, app.job.company].filter(Boolean).join(" at ") || "Not set"], ["Length", fit.fits ? `Fits ${fit.max_pages > 1 ? "2 pages" : "1 page"}, ${Math.round(fit.fill * 100)}% full` : "Too long for the page"], ["ATS check", `${score.total_score}/100 (${score.grade})`], ["Template", look?.name]];
  return html`<section class="panel current"><a class="thumb" href="#resume" aria-label="Open this resume in the builder"><div class="paper"><iframe title="Current resume" tabindex="-1" sandbox="allow-same-origin"></iframe></div></a>
    <div class="about"><p class="quiet">Current resume</p><h2>${state.savedName || "Not saved yet"}</h2>
      <dl>${facts.map(([name, value]) => html`<div><dt>${name}</dt><dd>${value}</dd></div>`)}</dl>
      <div class="stack"><a class="button main" href="#resume">Open resume builder</a><button type="button" data-do="pdf" ${fit.fits ? "" : html`disabled title="Fit the resume to its page first"`}>${icon("download")} Download PDF</button>
      ${when(state.savedId, html`<button type="button" class="link" data-do="saveCopy">Save as a new version</button>`)}${when(!state.savedId, html`<button type="button" class="link" data-do="saveCopy">Save this resume</button>`)}</div>
      ${when(!count, html`<p class="quiet">Save a version for each job, and it will be listed below.</p>`)}</div></section>`;
}

function applications({ board, metrics }) {
  const next = Object.entries(board).flatMap(([stage, all]) => all.map((a) => ({ ...a, stage }))).filter((a) => a.next_action_date && !["Offer", "Rejected"].includes(a.stage)).sort((a, b) => a.next_action_date.localeCompare(b.next_action_date)).slice(0, 4);
  const today = new Date().toLocaleDateString("en-CA"), percent = (v) => (v === null ? "–" : `${v}%`);
  return html`<section class="panel"><div class="row"><h2 class="grow">Applications</h2><a href="#applications">Open board</a></div>
    <ol class="stages">${Object.entries(board).map(([stage, all]) => html`<li class="${all.length ? "" : "zero"}"><b>${all.length}</b><span>${stage}</span></li>`)}</ol>
    <p class="quiet">${metrics.total ? `${metrics.sent} sent. Interview rate ${percent(metrics.interview_rate)}, offer rate ${percent(metrics.offer_rate)}.` : "Nothing tracked yet. Save an application from the builder, or add one on the board."}</p>
    ${when(next.length, html`<h3>Next steps</h3><ul class="lines">${next.map((a) => html`<li><time class="${a.next_action_date < today ? "late" : ""}">${day(a.next_action_date)}</time><span class="grow">${a.role}, ${a.company}</span><small>${a.stage}</small></li>`)}</ul>`)}</section>`;
}

const BRING = [["importResume", "resume", "Resume file or text", "PDF, Word, text or a copied profile"], ["importLinkedIn", "person", "LinkedIn export", "The .zip file LinkedIn sends you"], ["importGitHub", "code", "GitHub repositories", "Public projects become entries"], ["openBackup", "backup", "Back up and sync", "One file, here or on another device"]];

export async function draw() {
  const info = app.vault.personal_info, school = app.vault.education[0];
  const [saved, tracker] = await Promise.all([resumes.list(), api.get("/api/tracker")]);
  const about = plain(info.headline) || [plain(school?.degree), plain(school?.institution)].filter(Boolean).join(", ");
  fill(root, html`<header class="page-head"><div class="grow"><h1>${plain(info.name) || "Your workspace"}</h1><p>${about || "Add your details to the vault to begin."}</p></div><button type="button" data-do="importResume">${icon("upload")} Import a resume</button></header>
    <div class="dash"><div class="stack-lg">${currentResume(saved.length)}
        <section class="panel"><div class="row"><h2 class="grow">Cover letter</h2><a href="#letter">${app.job.company ? "Open letter" : "Write a letter"}</a></div><p class="quiet">${app.job.company && app.job.role ? `A one-page letter for ${app.job.role} at ${app.job.company}, drafted from your vault.` : "Enter a company and role, and a one-page letter is drafted from your vault."}</p></section></div>
      <div class="stack-lg">${applications(tracker)}
        <section class="panel"><div class="row"><h2 class="grow">Career vault</h2><a href="#vault">Open vault</a></div><ul class="tally">${ORDER.map((kind) => html`<li><a href="#vault/${kind}">${icon(kind)}<span class="grow">${KINDS[kind].title}</span><b>${entries(kind).length}</b></a></li>`)}</ul>
          <div class="row"><small class="grow">${recordCount()} records</small><button type="button" class="link" data-do="addRecord">${icon("plus")} Add a record</button></div></section></div></div>
    <section class="panel"><div class="row"><h2 class="grow">Saved resumes</h2>${when(saved.length, html`<small>${saved.length}</small>`)}</div>${saved.length ? html`<ul class="saved-list">${resumes.rows(saved)}</ul>` : html`<p class="quiet">None yet. Versions you save in the builder are listed here, ready to open, copy or rename.</p>`}</section>
    <section class="panel"><h2>Bring in your history</h2><ul class="bring">${BRING.map(([task, glyph, name, text]) => html`<li><button type="button" data-do="${task}">${icon(glyph)}<span><b>${name}</b><small>${text}</small></span></button></li>`)}</ul></section>`);
  const frame = $("iframe", root);
  frame.addEventListener("load", () => { layout = sheet(frame, $(".thumb", root), (page) => Math.min(page.offsetHeight, page.offsetWidth * 1.42)); layout(); });
  frame.srcdoc = builder.state.result.html;
}

export function start(element) {
  root = element;
  new ResizeObserver(() => layout?.()).observe(root);
  onAction(root, { importResume, importGitHub, importLinkedIn, openBackup, ...resumes.handlers(draw), addRecord: () => openDrawer("new"), saveCopy: () => resumes.saveAs(draw), pdf: () => download("/api/resume/pdf", builder.documentBody()) });
  app.listeners.push(() => { if (!root.hidden) draw(); });
}
export const open = () => draw();
