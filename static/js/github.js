// Projects from public GitHub repositories.
import { $, api, app, busy, dialog, fill, html, onAction, plain, run, toast } from "./core.js";

const undo = { action: "Undo", onAction: () => app.undo() };

export function importGitHub() {
  const box = dialog({
    title: "Import from GitHub", wide: true,
    body: html`<div class="row"><label class="field grow"><span>GitHub username</span><input name="username" value="${plain(app.vault.personal_info.github).replace(/^https?:\/\/(www\.)?github\.com\//, "").replace(/\/.*/, "")}"></label><button type="button" data-do="find">Find repositories</button></div>
      <p class="quiet">Only public details are read. Each repository becomes a project with what its description says. Add your results yourself.</p><ul class="records" id="repos"></ul>`,
  });
  const username = () => $("[name=username]", box).value;
  const find = (_, button) => busy(button || $("[data-do=find]", box), "Looking", async () => {
    const { repos } = await api.get(`/api/github/repos?username=${encodeURIComponent(username())}`);
    fill($("#repos", box), repos.length ? repos.map((r) => html`<li class="record"><div class="grow"><h3>${r.name}</h3><p class="sub">${[r.language, r.fork && "fork", r.stars && `${r.stars} stars`, r.updated_at].filter(Boolean).join(", ")}</p><p>${r.description}</p></div>
      <button type="button" class="small" data-do="take" data-repo="${r.name}" ${r.imported ? html`disabled` : ""}>${r.imported ? "In your vault" : "Import"}</button></li>`) : html`<li class="quiet">No public repositories.</li>`);
  });
  onAction(box, {
    find,
    take: async ({ repo }, button) => {
      const project = await busy(button, "Importing", () => api.post("/api/github/import", { username: username(), repo }));
      button.textContent = "In your vault";
      button.disabled = true;
      await app.changed();
      toast(project.bullets.length ? `Imported ${plain(project.title)}.` : `Imported ${plain(project.title)}. It has no description, so add its bullets yourself.`, undo);
    },
  });
  $("form", box).addEventListener("submit", () => run(find));
}
