// Starts the page and switches between its views.

import { checkAI, setUpAI, showAI } from "./ai.js";
import { drawChat, greet, openChat, setUpChat } from "./chat.js";
import { $, hideNotice, showNotice } from "./dom.js";
import { drawJobs, openJob, setUpJobs } from "./jobs.js";
import { showManual } from "./manual.js";
import { checkPhone, setUpPhone, showPhone } from "./phone.js";
import { setUpSky } from "./sky.js";
import { loadChats } from "./side.js";
import { drawSkills, setUpSkills } from "./skills.js";
import { loadFactory, state } from "./state.js";
import { drawProfile, setUpWelcome, welcome } from "./welcome.js";

const views = ["chat", "general", "ai", "skills", "phone", "jobs", "job", "manual"];

function drawEverything() {
  drawSkills();
  drawProfile();
  drawChat();
}

async function show() {
  const [name, id, turn] = location.hash.slice(1).split("/");
  const view = views.includes(name) ? name : "chat";
  const settings = !["chat", "manual"].includes(view);
  const chat = view === "chat";
  for (const other of views) $(`view-${other}`).hidden = other !== view;
  $("settings-nav").hidden = !settings;
  $("chat-link").hidden = chat;
  $("sky").toggleAttribute("data-behind", !chat || Boolean(id)); // paler behind anything to read
  for (const part of ["side-open", "new-chat"]) $(part).hidden = !chat;
  for (const link of document.querySelectorAll("#settings-nav a")) {
    if (link.hash === `#${view === "job" ? "jobs" : view}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $("page-name").classList.toggle("sr-only", chat);
  for (const [link, here] of [["settings-link", settings], ["manual-link", view === "manual"]]) {
    if (here) $(link).setAttribute("aria-current", "page");
    else $(link).removeAttribute("aria-current");
  }
  if (!chat) {
    $("page-title").hidden = true;
    $("page-name").textContent = settings ? "Settings" : "Manual";
    scrollTo(0, 0);
  }
  hideNotice();
  showAI(view === "ai");
  showPhone(view === "phone");
  try {
    if (chat) await openChat(id, turn);
    else if (settings) await drawJobs();
    else await showManual();
    if (view === "job") await openJob(id);
  } catch (problem) {
    showNotice(problem);
  }
}

setUpAI({ onChange: drawEverything });
setUpChat();
setUpSkills({ onChange: drawEverything });
setUpPhone();
setUpJobs();
setUpSky();
setUpWelcome({ onChange: greet });
$("notice-close").addEventListener("click", hideNotice);

// The side list is a popover on a phone. Close it once something in it was chosen, and
// when the window grows wide enough to show it all the time.
const closeSide = () => { if ($("side").matches(":popover-open")) $("side").hidePopover(); };
$("side").addEventListener("click", (event) => { if (event.target.closest("a")) closeSide(); });
matchMedia("(width >= 64rem)").addEventListener("change", closeSide);

// For Back in the Android app: close what lies over the page, and say whether there was anything.
window.factoryBack = () => {
  const dialog = document.querySelector("dialog[open]");
  const menu = document.querySelector("#chat-menu:popover-open, #model-menu:popover-open");
  if (dialog) dialog.querySelector("[data-cancel], #rename-cancel, #confirm-no").click();
  else if (menu) menu.hidePopover();
  else if ($("side").matches(":popover-open")) closeSide();
  else if (!$("attach-menu").hidden) document.body.click();
  else if (!$("chat-link").hidden) location.hash = $("chat-link").hash;
  else return false;
  return true;
};

try {
  await Promise.all([checkPhone(), loadFactory(), loadChats()]);
  drawEverything();
  addEventListener("hashchange", show);
  await show();
  if (!state.profile.welcomed) welcome();
} catch (problem) {
  $("view-chat").hidden = false;
  showNotice(problem);
}
checkAI({ companies: true });
document.documentElement.removeAttribute("data-starting"); // the Android app looks at this
document.documentElement.toggleAttribute("data-ready", true);
window.FactoryApp?.ready(); // the Android app takes its splash screen away now
