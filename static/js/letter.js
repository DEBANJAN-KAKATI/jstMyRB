// Cover letter: written from the vault, edited on the page, printed or saved with the application.
import { $, api, app, busy, fill, html, onAction, saved, sheet, toast } from "./core.js";

let root, layout;

const readJob = () => { app.job = { company: $("#letter-company").value.trim(), role: $("#letter-role").value.trim(), text: $("#letter-text").value.trim() }; saved.write({ job: app.job }); };
const page = () => $("iframe", root).contentDocument?.querySelector(".page");
const written = () => Boolean(page());

function drawAiChoice() {
  fill($("#letter-ai", root), app.status.ai_provider ? html`<label class="check"><input type="checkbox" id="letter-use-ai" checked> Write it with AI, using only facts from the vault</label>` : "");
}

/** The letter as a standalone page, without the editing attributes. */
function letterHtml() {
  const copy = $("iframe", root).contentDocument.documentElement.cloneNode(true);
  copy.querySelector(".page").removeAttribute("contenteditable");
  return `<!DOCTYPE html>\n${copy.outerHTML}`;
}

export function start(element) {
  root = element;
  fill(root, html`<div class="side"><section><h1>Cover letter</h1>
      <div class="pair"><label class="field"><span>Role</span><input id="letter-role" autocomplete="off"></label><label class="field"><span>Company</span><input id="letter-company" autocomplete="off"></label></div>
      <label class="field"><span>Job description</span><textarea id="letter-text" rows="8" placeholder="Paste the posting here"></textarea></label>
      <div id="letter-ai"></div><button type="button" class="main" data-do="write">Write the letter</button><p id="letter-note" role="status"></p></section></div>
    <div class="preview"><div class="toolbar" hidden><span>Click the letter to edit it.</span><span class="grow"></span><button type="button" data-do="keep">Save to applications</button><button type="button" class="main" data-do="print">Print or save PDF</button></div>
      <div class="desk"><p class="empty">Your letter will appear here.</p><div class="paper" hidden><iframe title="Cover letter" sandbox="allow-same-origin allow-modals"></iframe></div></div></div>`);
  drawAiChoice();
  app.listeners.push(drawAiChoice);
  const frame = $("iframe", root);
  frame.addEventListener("load", () => {
    if (!written()) return;
    page().contentEditable = "true";
    page().addEventListener("input", () => layout());
    page().addEventListener("paste", (event) => { event.preventDefault(); frame.contentDocument.execCommand("insertText", false, event.clipboardData.getData("text/plain")); });
    layout = sheet(frame, $(".desk", root), (p) => p.offsetHeight);
    layout();
  });
  new ResizeObserver(() => layout?.()).observe($(".desk", root));
  onAction(root, {
    write: (_, button) => busy(button, "Writing", async () => {
      readJob();
      const useAi = $("#letter-use-ai")?.checked ?? false;
      const result = await api.post("/api/cover_letter", { company: app.job.company, role: app.job.role, job_text: app.job.text, use_ai: useAi });
      $(".toolbar", root).hidden = $(".paper", root).hidden = false;
      $(".desk .empty", root).hidden = true;
      frame.srcdoc = result.html;
      $("#letter-note").textContent = result.note;
    }),
    print: () => frame.contentWindow.print(),
    keep: async () => {
      readJob();
      const result = await api.post("/api/tracker", { company: app.job.company, role: app.job.role, job_text: app.job.text, cover_letter: letterHtml() });
      toast(result.created ? "Saved as a new application." : "Saved with your application.", { action: "Open applications", onAction: () => { location.hash = "#applications"; } });
    },
  });
}

export function open() {
  for (const [id, key] of [["#letter-role", "role"], ["#letter-company", "company"], ["#letter-text", "text"]]) $(id).value = app.job[key];
  layout?.();
}
