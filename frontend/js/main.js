// Starts the page and switches between its views.

import { checkAI, setUpAI, showAI } from "./ai.js";
import { drawChat, openChat, setUpChat } from "./chat.js";
import { $, hideNotice, showNotice } from "./dom.js";
import { drawJobs, openJob, setUpJobs } from "./jobs.js";
import { drawLines, setUpLines } from "./lines.js";
import { checkPhone, setUpPhone, showPhone } from "./phone.js";
import { drawSkills, setUpSkills } from "./skills.js";
import { loadFactory } from "./state.js";
import { drawWorkers, setUpWorkers } from "./workers.js";

const views = ["chat", "lines", "workers", "skills", "ai", "phone", "jobs", "job"];

function drawEverything() {
  drawLines();
  drawWorkers();
  drawSkills();
  drawChat();
}

async function show() {
  const [name, id] = location.hash.slice(1).split("/");
  // "floor" is what the page with the lines was called before.
  const view = name === "floor" ? "lines" : views.includes(name) ? name : "chat";
  const settings = view !== "chat";
  for (const other of views) $(`view-${other}`).hidden = other !== view;
  for (const part of ["settings-nav", "chat-link"]) $(part).hidden = !settings;
  for (const part of ["side-open", "new-chat"]) $(part).hidden = settings;
  for (const link of document.querySelectorAll("#settings-nav a")) {
    if (link.hash === `#${view === "job" ? "jobs" : view}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (settings) {
    $("page-title").textContent = "Settings";
    $("settings-link").setAttribute("aria-current", "page");
    scrollTo(0, 0);
  } else $("settings-link").removeAttribute("aria-current");
  hideNotice();
  showAI(view === "ai");
  showPhone(view === "phone");
  try {
    if (!settings) await openChat(id);
    else await drawJobs();
    if (view === "job") await openJob(id);
  } catch (problem) {
    showNotice(problem);
  }
}

setUpAI({ onChange: drawEverything });
setUpChat();
setUpLines({ onChange: drawEverything });
setUpWorkers({ onChange: drawEverything });
setUpSkills({ onChange: drawEverything });
setUpPhone();
setUpJobs();
$("notice-close").addEventListener("click", hideNotice);

// The side list is a popover on a phone. Close it once something in it was chosen, and
// when the window grows wide enough to show it all the time.
const closeSide = () => { if ($("side").matches(":popover-open")) $("side").hidePopover(); };
$("side").addEventListener("click", (event) => { if (event.target.closest("a")) closeSide(); });
matchMedia("(width >= 64rem)").addEventListener("change", closeSide);

try {
  await Promise.all([loadFactory(), checkPhone()]);
  drawEverything();
  addEventListener("hashchange", show);
  await show();
} catch (problem) {
  $("view-chat").hidden = false;
  showNotice(problem);
}
checkAI({ companies: true });
