// Applies the chosen look before the page is drawn, so it does not flash. Dark unless the person picks another.
(function () {
  const light = matchMedia("(prefers-color-scheme: light)");
  const read = () => { try { return localStorage.getItem("jstmyrb-theme") || "dark"; } catch { return "dark"; } };
  const apply = () => { const choice = read(); document.documentElement.dataset.theme = choice === "auto" ? (light.matches ? "light" : "dark") : choice; };
  window.theme = { read, set(choice) { try { localStorage.setItem("jstmyrb-theme", choice); } catch { /* private window */ } apply(); } };
  light.addEventListener("change", apply);
  apply();
})();
