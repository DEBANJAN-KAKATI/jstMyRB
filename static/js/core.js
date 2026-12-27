// Shared helpers: safe HTML, API calls, dialogs and messages.

const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const escape = (value) => String(value).replace(/[&<>"']/g, (c) => ENTITIES[c]);

class Markup {
  constructor(text) { this.text = text; }
  toString() { return this.text; }
}
const show = (value) => {
  if (value === null || value === undefined || value === false) return "";
  if (value instanceof Markup) return value.text;
  return Array.isArray(value) ? value.map(show).join("") : escape(value);
};
/** Template tag: every value is escaped unless it is itself html`...`. */
export const html = (parts, ...values) => new Markup(parts.reduce((out, part, i) => out + show(values[i - 1]) + part));
/** Markup, or a function making it, shown only if the condition holds. */
export const when = (condition, markup) => (condition ? (typeof markup === "function" ? markup() : markup) : "");

/** Vault text without tags, entities decoded. */
export const plain = (value) => new DOMParser().parseFromString(String(value ?? "").replace(/<(?!\/?(?:b|strong|i|em|u|br)\b)/gi, "&lt;"), "text/html").body.textContent.trim();
/** Vault text in which only bold survives. */
export const rich = (value) => {
  let bold = false;
  return String(value ?? "").split(/(<\/?(?:b|strong)\s*>)/i).map((piece) => {
    if (/^<\/?(?:b|strong)\s*>$/i.test(piece)) { bold = piece[1] !== "/"; return ""; }
    const text = piece.replace(/\s+/g, " ");
    const clean = `${/^ /.test(text) ? " " : ""}${plain(text)}${/. $/.test(text) ? " " : ""}`;
    return bold ? html`<b>${clean}</b>` : clean;
  });
};

const ICONS = {
  up: "M8 12V4M4.5 7.5 8 4l3.5 3.5", down: "M8 4v8M4.5 8.5 8 12l3.5-3.5", close: "M4 4l8 8M12 4l-8 8", plus: "M8 3v10M3 8h10",
  copy: "M5.5 5.5v-3h8v8h-3M2.5 5.5h8v8h-8z", eye: "M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8zM8 6.2v3.6M6.2 8h3.6",
  edit: "M10.5 3.5l2 2L6 12l-2.8.8L4 10z", download: "M8 3v7M5 7.5 8 10.5l3-3M3.5 13h9",
};
export const icon = (name) => html`<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="${ICONS[name]}"/></svg>`;

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
export const fill = (element, markup) => { element.innerHTML = show(markup); return element; };

/** One click listener per area. Buttons name their handler in data-do. */
export function onAction(root, handlers) {
  root.addEventListener("click", (event) => {
    const target = event.target.closest("[data-do]");
    const handler = target && root.contains(target) && handlers[target.dataset.do];
    if (handler) run(() => handler(target.dataset, target));
  });
}

/** Runs something that may fail and shows the reason if it does. */
export async function run(task) {
  try { return await task(); } catch (error) { toast(error.message, { bad: true }); return undefined; }
}

/** Shows that a button is working and blocks a second click. */
export async function busy(button, label, task) {
  const before = button.innerHTML;
  button.disabled = true;
  button.textContent = label;
  try { return await task(); } finally { button.disabled = false; button.innerHTML = before; }
}

async function request(path, method, body) {
  let response;
  try {
    response = await fetch(path, { method, ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }) });
  } catch { throw new Error("The app is not answering. Check that it is still running."); }
  if (response.ok) return response;
  const { detail } = await response.json().catch(() => ({}));
  throw new Error(typeof detail === "string" ? detail : `That did not work (error ${response.status}).`);
}
const json = (method) => async (path, body) => (await request(path, method, body)).json();
export const api = { get: json("GET"), post: json("POST"), put: json("PUT"), patch: json("PATCH"), del: json("DELETE") };

export async function download(path, body) {
  const response = await request(path, "POST", body);
  const name = /filename="?([^"]+)"?/.exec(response.headers.get("Content-Disposition"))?.[1] || "resume";
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await response.blob()), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  return name;
}

export function toast(message, { bad = false, action, onAction: act } = {}) {
  const box = fill(document.createElement("div"), html`<span>${message}</span>${when(action, html`<button type="button">${action}</button>`)}<button type="button" class="square" aria-label="Dismiss">${icon("close")}</button>`);
  box.className = bad ? "toast bad" : "toast";
  const close = () => box.remove();
  const [first, last] = [$("button", box), $(".square", box)];
  last.onclick = close;
  if (action) first.onclick = () => { close(); run(act); };
  if (!bad) $$(".toast:not(.bad)").forEach((old) => old.remove()); // one piece of news at a time
  ($(".drawer[open]") || document.body).append($("#toasts")); // an open panel covers everything outside it
  $("#toasts").append(box);
  while ($("#toasts").children.length > 2) $("#toasts").firstChild.remove();
  setTimeout(close, bad || action ? 9000 : 4500);
}

/**
 * Opens a dialog. `submit` is the main button's label and `onSubmit(form values, dialog)` its handler; the dialog closes
 * when that succeeds and shows the reason when it fails.
 */
export function dialog({ title, body, submit, onSubmit, wide = false, extra = "" }) {
  const box = document.createElement("dialog");
  if (wide) box.className = "roomy";
  box.setAttribute("aria-label", title);
  fill(box, html`<form novalidate>
    <header><h2>${title}</h2><button type="button" class="square" data-close aria-label="Close">${icon("close")}</button></header>
    <div class="content">${body}</div>
    <p class="problem" role="alert" hidden></p>
    <footer>${extra}<span class="grow"></span><button type="button" data-close>${submit ? "Cancel" : "Close"}</button>${when(submit, html`<button class="main">${submit}</button>`)}</footer>
  </form>`);
  const form = $("form", box);
  box.addEventListener("click", (event) => { if (event.target.closest("[data-close]")) box.close(); });
  // Close on a click outside, but not when a text selection ends there.
  let pressedOutside = false;
  box.addEventListener("pointerdown", (event) => { pressedOutside = event.target === box; });
  box.addEventListener("click", (event) => { if (event.target === box && pressedOutside && !submit) box.close(); });
  box.addEventListener("close", () => box.remove());
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!onSubmit) return;
    const button = $("footer .main", box), problem = $(".problem", box);
    problem.hidden = true;
    button.disabled = true;
    try {
      await onSubmit(Object.fromEntries(new FormData(form)), box);
      box.close();
    } catch (error) {
      problem.textContent = error.message;
      problem.hidden = false;
    } finally { button.disabled = false; }
  });
  document.body.append(box);
  box.showModal();
  return box;
}

export const field = (label, name, value = "", options = {}) => {
  const { rows, hint, type = "text", required, ...attributes } = options;
  const extra = Object.entries({ ...attributes, ...(required ? { required: "" } : {}) }).map(([k, v]) => html` ${k}="${v}"`);
  return html`<label class="field"><span>${label}${when(required, html` <small>required</small>`)}</span>${rows
    ? html`<textarea name="${name}" rows="${rows}"${extra}>${value}</textarea>`
    : html`<input name="${name}" type="${type}" value="${value}"${extra}>`}${when(hint, html`<small>${hint}</small>`)}</label>`;
};

/** Things every view reads: the vault, server status, and the job being applied for. */
export const app = {
  vault: null,
  status: null,
  job: { company: "", role: "", text: "" },
  listeners: [],
  async load() {
    [this.vault, this.status] = await Promise.all([api.get("/api/profile"), api.get("/api/status")]);
    $("#sample-banner").hidden = !this.status.is_sample;
  },
  workListeners: [],
  /** An application or saved resume changed. */
  workChanged() { this.workListeners.forEach((listener) => listener()); },
  /** Reload after the vault changed and let every view redraw. */
  async changed() {
    await this.load();
    this.listeners.forEach((listener) => listener());
  },
  async undo() {
    const [latest] = await api.get("/api/profile/versions");
    if (latest) await api.post(`/api/profile/versions/${latest.id}/restore`);
    await this.changed();
  },
};

const STORE = "jstmyrb";
export const saved = {
  read() { try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch { return {}; } },
  write(changes) { try { localStorage.setItem(STORE, JSON.stringify({ ...this.read(), ...changes })); } catch { /* private window */ } },
};
export const readBase64 = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
  reader.onerror = () => reject(new Error("That file could not be read."));
  reader.readAsDataURL(file);
});
export function saveFile(name, content, type) {
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([content], { type })), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
/** Asks once more on the same button before something is lost. */
export function sure(button, question, task) {
  if (button.dataset.sure) return task();
  const before = button.innerHTML;
  button.dataset.sure = "1";
  button.textContent = question;
  button.classList.add("asking");
  setTimeout(() => { delete button.dataset.sure; button.innerHTML = before; button.classList.remove("asking"); }, 4000);
  return undefined;
}
export const copy = (value) => JSON.parse(JSON.stringify(value));
export const debounce = (task, wait) => { let timer; return (...args) => { clearTimeout(timer); timer = setTimeout(() => task(...args), wait); }; };

/** Scales a page preview to the space it has. Returns a function that lays it out again. */
export function sheet(frame, holder, getHeight) {
  /** Returns the scale used, so it can be shown as a percentage. */
  const layout = (zoom = 1) => {
    const doc = frame.contentDocument;
    const page = doc && $(".page", doc);
    if (!page || !holder.clientWidth) return 0;
    const width = page.offsetWidth, height = Math.max(getHeight(page), 1);
    const scale = Math.min(1.35, (holder.clientWidth - 2) / width) * zoom;
    Object.assign(frame.style, { width: `${width}px`, height: `${height}px`, transform: `scale(${scale})` });
    Object.assign(frame.parentElement.style, { width: `${width * scale}px`, height: `${height * scale}px` });
    frame.parentElement.style.setProperty("--scale", scale);
    return scale;
  };
  return layout;
}
