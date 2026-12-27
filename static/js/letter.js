// Cover Letter Studio: written from the vault, edited on the page, then copied, printed, downloaded or saved with the application.
import { $, $$, api, app, busy, fill, html, onAction, run, saveFile, saved, sheet, toast } from "./core.js";

let root, layout, writtenFor = "";

const readJob = () => { app.job = { company: $("#letter-company").value.trim(), role: $("#letter-role").value.trim(), text: $("#letter-text").value.trim() }; saved.write({ job: app.job }); };
const page = () => $("iframe", root).contentDocument?.querySelector(".page");
const jobKey = () => JSON.stringify(app.job);

function drawAiChoice() {
  fill($("#letter-ai", root), app.status.ai_provider ? html`<label class="check"><input type="checkbox" id="letter-use-ai" checked> Write it with AI, using only facts from the vault</label>` : html`<p class="quiet">No AI is set up, so the letter is drafted from your vault.</p>`);
}

/** The letter as a standalone page, without the editing attributes. */
function letterHtml() {
  const copy = $("iframe", root).contentDocument.documentElement.cloneNode(true);
  copy.querySelector(".page").removeAttribute("contenteditable");
  return `<!DOCTYPE html>\n${copy.outerHTML}`;
}
const fileName = () => `Cover_Letter_${[app.job.company, app.job.role].join("_").replace(/[^\p{L}\p{N}]+/gu, "_").replace(/^_+|_+$/g, "") || "draft"}.html`;

async function write(useAi) {
  const result = await api.post("/api/cover_letter", { company: app.job.company, role: app.job.role, job_text: app.job.text, use_ai: useAi });
  $$("[data-letter]", root).forEach((e) => { e.hidden = false; });
  $(".desk .empty", root).hidden = true;
  $("iframe", root).srcdoc = result.html;
  $("#letter-note").textContent = result.note;
  writtenFor = jobKey();
}

function switchPane(pane) {
  root.dataset.pane = pane;
  $$(".switch button", root).forEach((b) => b.setAttribute("aria-pressed", b.dataset.pane === pane));
  layout?.();
}

export function start(element) {
  root = element;
  fill(root, html`<div class="switch" role="group" aria-label="Show"><button type="button" data-do="pane" data-pane="edit">✏️ Details</button><button type="button" data-do="pane" data-pane="preview">👁️ Letter</button></div>
    <div class="side"><section class="block"><h2 class="cap">Target application</h2>
      <input id="letter-company" placeholder="Company, e.g. Contoso" aria-label="Company" autocomplete="off"><input id="letter-role" placeholder="Role, e.g. Backend Engineer" aria-label="Role" autocomplete="off">
      <textarea id="letter-text" rows="9" placeholder="Paste the job description here" aria-label="Job description"></textarea>
      <div id="letter-ai"></div><button type="button" class="main" data-do="write">⚡ Generate tailored cover letter</button><button type="button" class="tint amber" data-do="keep" data-letter hidden>📌 Save letter to the CRM</button><p id="letter-note" class="quiet" role="status"></p></section></div>
    <div class="preview"><div class="toolbar"><a class="button small" href="#home">← Hub</a><b>Executive one-page cover letter</b><span class="grow"></span><small data-letter hidden>Click the letter to edit it</small><button type="button" class="small" data-do="copy" data-letter hidden>📋 Copy plain text</button><button type="button" class="small" data-do="html" data-letter hidden>🌐 Download HTML</button><button type="button" class="small main" data-do="print" data-letter hidden>🖨️ Print / save PDF</button></div>
      <div class="desk"><p class="empty">Enter the company and role, then generate your letter.</p><div class="paper" data-letter hidden><iframe title="Cover letter" sandbox="allow-same-origin allow-modals"></iframe></div></div></div>`);
  drawAiChoice();
  app.listeners.push(drawAiChoice);
  switchPane("edit");
  const frame = $("iframe", root);
  frame.addEventListener("load", () => {
    if (!page()) return;
    page().contentEditable = "true";
    page().addEventListener("input", () => layout());
    page().addEventListener("paste", (event) => { event.preventDefault(); frame.contentDocument.execCommand("insertText", false, event.clipboardData.getData("text/plain")); });
    layout = sheet(frame, $(".desk", root), (p) => p.offsetHeight);
    layout();
  });
  new ResizeObserver(() => layout?.()).observe($(".desk", root));
  onAction(root, {
    pane: ({ pane }) => switchPane(pane),
    write: (_, button) => busy(button, "Writing", async () => { readJob(); await write($("#letter-use-ai")?.checked ?? false); switchPane("preview"); }),
    print: () => frame.contentWindow.print(),
    html: () => { saveFile(fileName(), letterHtml(), "text/html"); },
    async copy() {
      const text = page().innerText.replace(/\n{3,}/g, "\n\n").trim();
      try { await navigator.clipboard.writeText(text); } catch { throw new Error("Copying is blocked here. Select the letter and copy it by hand."); }
      toast("Letter copied as plain text.");
    },
    async keep() {
      readJob();
      const result = await api.post("/api/tracker", { company: app.job.company, role: app.job.role, job_text: app.job.text, cover_letter: letterHtml() });
      app.workChanged();
      toast(result.created ? "Saved as a new application." : "Saved with your application.", { action: "Open the CRM", onAction: () => { location.hash = "#applications"; } });
    },
  });
}

export function open() {
  for (const [id, key] of [["#letter-role", "role"], ["#letter-company", "company"], ["#letter-text", "text"]]) $(id).value = app.job[key];
  layout?.();
  // A first draft straight away. Asking the AI stays the person's own choice, because it sends data and can cost money.
  if (app.job.company && app.job.role && !writtenFor) run(() => write(false));
}
