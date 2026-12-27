import { $, $$, api, app, dialog, field, fill, html, icon, run, saved, toast, when } from "./core.js";
import * as builder from "./builder.js";
import * as drawer from "./drawer.js";
import * as home from "./home.js";
import * as resume from "./resume.js";
import * as vault from "./vault.js";
import * as applications from "./applications.js";
import * as letter from "./letter.js";
import { importResume, keepBrowserCopy } from "./sync.js";

const VIEWS = { home, resume, vault, applications, letter };
const ready = new Set();

function showView() {
  const [name, part] = location.hash.slice(1).split("/");
  const view = VIEWS[name] ? name : "home";
  for (const key of Object.keys(VIEWS)) $(`#view-${key}`).hidden = key !== view;
  for (const link of $$(".topbar nav a")) {
    if (link.hash === `#${view}`) { link.setAttribute("aria-current", "page"); link.scrollIntoView({ block: "nearest", inline: "center" }); } else link.removeAttribute("aria-current");
  }
  scrollTo(0, 0);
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
  const cost = settings.usage.reduce((sum, u) => sum + (u.cost_usd || 0), 0), unknown = settings.usage.some((u) => u.cost_usd === null);
  dialog({
    title: "Settings", wide: true,
    body: html`<label class="field"><span>Appearance</span><select id="look">${[["dark", "Dark"], ["light", "Light"], ["auto", "Same as my device"]].map(([key, name]) => html`<option value="${key}" ${key === window.theme.read() ? html`selected` : ""}>${name}</option>`)}</select></label>
      <p>AI is optional. Without it, the app ranks and fits your resume by itself. When you ask for an AI feature, your vault content and the job text are sent to the provider you choose here.</p>
      <label class="field"><span>Provider</span><select name="llm_provider">
        <option value="auto">First one with a key</option>
        ${Object.entries(PROVIDERS).map(([id, name]) => html`<option value="${id}">${name}</option>`)}
        <option value="ollama">Ollama, on this computer</option></select></label>
      ${Object.keys(PROVIDERS).map(key)}
      ${field("Model", "model", settings.model, { placeholder: "Leave empty for the default", hint: "Used when a single provider is chosen above." })}
      ${field("Ollama address", "ollama_endpoint", settings.ollama_endpoint)}
      ${when(settings.usage.length, html`<section class="block"><h3>Token usage and estimated cost</h3><table><thead><tr><th>Model</th><th>Requests</th><th>Tokens</th><th>Cost</th></tr></thead><tbody>${settings.usage.map((u) => html`<tr><td>${u.model}</td><td>${u.calls}</td><td>${(u.tokens_in + u.tokens_out).toLocaleString()}</td><td>${u.cost_usd === null ? "unknown" : `$${u.cost_usd.toFixed(4)}`}</td></tr>`)}</tbody></table>
        <p class="quiet">About $${cost.toFixed(4)} in total${unknown ? ", not counting models whose price is unknown" : ""}. Based on December 2026 list prices. Your provider’s bill is the real figure.</p></section>`)}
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
  $("#look").onchange = (event) => setTheme(event.target.value);
}

function setTheme(choice) {
  window.theme.set(choice);
  showTheme();
}
function showTheme() {
  const dark = document.documentElement.dataset.theme === "dark";
  fill($("#theme-button"), icon(dark ? "sun" : "moon"));
  $("#theme-button").setAttribute("aria-label", dark ? "Use the light theme" : "Use the dark theme");
}

$("#theme-button").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
$("#add-record").onclick = () => drawer.openDrawer("new");
$("#import-own").onclick = () => importResume();
$("#settings-button").onclick = () => run(openSettings);
$("#start-own").onclick = () => run(async () => {
  await api.post("/api/profile/reset");
  await app.changed();
  location.hash = "#vault/personal_info";
  toast("Sample removed. Start with your details.", { action: "Undo", onAction: () => app.undo() });
});

for (const slot of $$("[data-icon]")) slot.prepend(fill(document.createElement("span"), icon(slot.dataset.icon)).firstChild);

// A menu closes after a choice or a click elsewhere.
document.addEventListener("click", (event) => $$("details.menu[open]").forEach((menu) => { if (!menu.contains(event.target) || event.target.closest(".menu > div")) menu.open = false; }));

run(async () => {
  showTheme();
  Object.assign(app.job, saved.read().job);
  await app.load();
  const names = { ...PROVIDERS, ollama: "Ollama" };
  const markAi = () => { const { ai_provider: ai } = app.status; fill($("#settings-button"), html`<i class="dot ${ai ? "on" : ""}"></i>${ai ? `AI: ${names[ai] || ai}` : "Set up AI"}`); };
  markAi();
  app.listeners.push(markAi);
  await keepBrowserCopy(); // may bring the vault back, so it comes before anything is chosen from it
  await builder.start();
  drawer.start();
  addEventListener("hashchange", showView);
  showView();
});
