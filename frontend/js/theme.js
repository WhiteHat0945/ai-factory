// Light or dark. This runs before the page is drawn, so it never flashes the wrong one.
// The device decides until the reader presses the button. Pressing it back to what the
// device uses forgets the choice, so the page follows the device again.

(() => {
  const device = matchMedia("(prefers-color-scheme: dark)");
  const root = document.documentElement;
  let chosen = null;
  const load = () => {
    try {
      // The Android app remembers it itself, because the page's address there changes.
      chosen = window.FactoryApp?.chosen() || localStorage.getItem("factory-theme");
    } catch { /* storage is blocked */ }
  };
  const save = () => {
    try {
      if (chosen) localStorage.setItem("factory-theme", chosen);
      else localStorage.removeItem("factory-theme");
    } catch { /* storage is blocked, so the choice lasts until the page is closed */ }
  };
  const fromDevice = () => (device.matches ? "dark" : "light");

  function draw() {
    const theme = ["light", "dark"].includes(chosen) ? chosen : fromDevice();
    root.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]').content = theme === "dark" ? "#10131d" : "#d9e8f3";
    document.getElementById("theme-button")?.setAttribute("aria-pressed", String(theme === "dark"));
    // The Android app gives its own bars and its splash screen the same look.
    window.FactoryApp?.look(theme, Boolean(chosen));
  }

  load();
  draw();
  device.addEventListener("change", draw);
  addEventListener("storage", (event) => {
    if (event.key === "factory-theme" || event.key === null) { load(); draw(); }
  });
  document.addEventListener("DOMContentLoaded", () => {
    draw();
    document.getElementById("theme-button").addEventListener("click", () => {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      chosen = next === fromDevice() ? null : next;
      save();
      root.toggleAttribute("data-rise", false);
      requestAnimationFrame(() => root.toggleAttribute("data-rise", true)); // the sun or the moon comes up
      draw();
    });
  });
})();
