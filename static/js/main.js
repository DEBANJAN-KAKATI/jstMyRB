import { $, $$, api, app, dialog, field, html, run, saved, toast, when } from "./core.js";
import * as resume from "./resume.js";
import * as vault from "./vault.js";
import * as applications from "./applications.js";
import * as letter from "./letter.js";

const VIEWS = { resume, vault, applications, letter };
const ready = new Set();

function showView() {
  const [name, part] = location.hash.slice(1).split("/");
  const view = VIEWS[name] ? name : "resume";
  for (const key of Object.keys(VIEWS)) $(`#view-${key}`).hidden = key !== view;
  for (const link of $$(".topbar nav a")) {
    if (link.hash === `#${view}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  run(async () => {
    if (!ready.has(view)) { ready.add(view); await VIEWS[view].start($(`#view-${view}`)); }
    await VIEWS[view].open?.(part);
  });
}

const PROVIDERS = { gemini: "Google Gemini", openai: "OpenAI", anthropic: "Anthropic Claude" };

async function openSettings() {
  const settings = await api.get("/api/settings");
  const key = (id) => html`<div class="key-row">
    ${field(PROVIDERS[id], `${id}_api_key`, "", { type: "password", autocomplete: "off", placeholder: settings.has_key[id] ? "Saved. Paste a new key to replace it" : "Paste an API key" })}
    ${when(settings.has_key[id], html`<label class="check"><input type="checkbox" name="clear_${id}"> Remove</label>`)}</div>`;
  dialog({
    title: "AI settings",
    body: html`<p>AI is optional. Without it, the app ranks and fits your resume by itself. When you ask for an AI feature, your vault content and the job text are sent to the provider you choose here.</p>
      <label class="field"><span>Provider</span><select name="llm_provider">
        <option value="auto">First one with a key</option>
        ${Object.entries(PROVIDERS).map(([id, name]) => html`<option value="${id}">${name}</option>`)}
        <option value="ollama">Ollama, on this computer</option></select></label>
      ${Object.keys(PROVIDERS).map(key)}
      ${field("Model", "model", settings.model, { placeholder: "Leave empty for the default", hint: "Used when a single provider is chosen above." })}
      ${field("Ollama address", "ollama_endpoint", settings.ollama_endpoint)}
      ${when(settings.usage.length, html`<h3>Use so far</h3><ul class="plain">${settings.usage.map((u) => html`<li>${u.model}: ${u.calls} ${u.calls === 1 ? "request" : "requests"}, ${(u.tokens_in + u.tokens_out).toLocaleString()} tokens</li>`)}</ul>`)}
      <p class="quiet">Keys are kept in data/settings.json on this computer, which git ignores.</p>`,
    submit: "Save settings",
    async onSubmit(values) {
      const clear = Object.keys(PROVIDERS).filter((id) => values[`clear_${id}`]);
      await api.post("/api/settings", { ...values, clear });
      await app.changed();
      toast("Settings saved.");
    },
  });
  $("[name=llm_provider]").value = settings.llm_provider;
}

$("#settings-button").onclick = () => run(openSettings);
$("#start-own").onclick = () => run(async () => {
  await api.post("/api/profile/reset");
  await app.changed();
  location.hash = "#vault/personal_info";
  toast("Sample removed. Start with your details.", { action: "Undo", onAction: () => app.undo() });
});

run(async () => {
  Object.assign(app.job, saved.read().job);
  await app.load();
  const markAi = () => { $("#settings-button").classList.toggle("on", Boolean(app.status.ai_provider)); };
  markAi();
  app.listeners.push(markAi);
  addEventListener("hashchange", showView);
  showView();
});
