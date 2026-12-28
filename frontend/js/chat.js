// The chat: writing a message, sending it, and following the answer.

import { api, isFinished } from "./api.js";
import { fileCard, isPicture, MOST_FILES, takeIn } from "./attach.js";
import { $, calm, copyTemplate, findLinks, hostOf, showWhere, toast } from "./dom.js";
import { nextGreeting } from "./greeting.js";
import { drawSelector, setUpSelector } from "./model-selector.js";
import { hasChats, loadChats, openMenu, setCurrent, setUpSide } from "./side.js";
import { runWords, waitWords } from "./steps.js";
import { companyOf, isInstalled, list, problemWith, state, whereText } from "./state.js";
import { makeTurn } from "./turns.js";

let chat = null; // the open chat, or null for a new one
let turns = []; // what is on the page for each turn of it
let stopFollowing = () => {};
let opening = 0; // so that a slow answer from the backend can't replace a newer chat

// For the next message.
let dismissed = new Set(); // links in the text that the reader took off again
let keepPage = true; // go on using the page from the message before
let files = [];
let keepFiles = true; // go on using the files from the message before
let skills = new Set(); // ids of the skills that are turned on in this chat

const busyRun = () => chat?.turns.map((turn) => turn.run).find((run) => run && !isFinished(run));
const say = (text) => { if ($("chat-status").textContent !== text) $("chat-status").textContent = text; };

function showError(text) {
  $("chat-error").textContent = text;
  $("chat-error").hidden = !text;
}

export function drawChat() {
  skills = new Set([...skills].filter((id) => state.skills.some((skill) => skill.id === id)));
  drawAttach();
  drawExtras();
  drawBusy();
  drawSelector();
}

// The start page greets anew for every new chat, and stays as it is while it's open.
export function greet() {
  $("greeting").textContent = nextGreeting(state.profile.name, hasChats());
  $("new-here").hidden = hasChats(); // the manual is always in the list of chats too
}

// ---- Files and skills ----

const MOST_SKILLS = 3;

// With no skills yet, the plus goes straight to picking a file.
function drawAttach() {
  const menu = state.skills.length > 0;
  $("attach").setAttribute("aria-label", menu ? "Add a file or skill" : "Add a photo or file");
  if (menu) $("attach").setAttribute("aria-expanded", String(!$("attach-menu").hidden));
  else $("attach").removeAttribute("aria-expanded");
  $("attach-skills").replaceChildren(...state.skills.map((skill) => {
    const { element, part } = copyTemplate("skill-choice-template");
    const box = element.querySelector("input");
    part("name").textContent = skill.name;
    box.checked = skills.has(skill.id);
    box.addEventListener("change", () => {
      showError("");
      if (box.checked && skills.size >= MOST_SKILLS) {
        box.checked = false;
        return showError(`A message can use up to ${MOST_SKILLS} skills.`);
      }
      if (box.checked) skills.add(skill.id);
      else skills.delete(skill.id);
      drawExtras();
    });
    return element;
  }));
}

function showMenu(open) {
  $("attach-menu").hidden = !open;
  drawAttach();
  if (open) $("attach-file").focus();
}

function attach(picked) {
  showError("");
  for (const file of picked) {
    if (files.length >= MOST_FILES) { showError(`A message can hold up to ${MOST_FILES} files.`); break; }
    let item;
    try {
      item = takeIn(file, drawExtras);
    } catch (problem) {
      showError(problem.message);
      continue;
    }
    files.push(item);
    item.ready.catch((problem) => {
      if (!files.includes(item)) return;
      showError(problem.message.includes(file.name) ? problem.message : `${file.name}: ${problem.message}`);
      files = files.filter((other) => other !== item);
      item.release();
      drawExtras();
    });
  }
  drawExtras();
}

function takeOut(item) {
  files = files.filter((other) => other !== item);
  item.stop();
}

const filesKept = () => (keepFiles && !files.length ? chat?.turns.at(-1)?.run?.files ?? [] : []);

// ---- Links ----

const linksNow = () => findLinks($("chat-text").value).filter((link) => !dismissed.has(link));

// The pages the last reply used, which a follow-up goes on using.
function pagesKept() {
  if (!keepPage || linksNow().length) return [];
  const sources = chat?.turns.at(-1)?.run?.sources ?? [];
  return sources.every((source) => source.status === "done") ? sources : [];
}

// Everything that goes along with the message, and a way to take each thing out.
function drawExtras() {
  $("chat-files").replaceChildren(...files.map((item) => {
    const entry = document.createElement("li");
    entry.append(fileCard(item, () => { takeOut(item); drawExtras(); $("chat-text").focus(); }));
    return entry;
  }));
  const chip = (text, label, remove) => {
    const { element, part } = copyTemplate("link-chip-template");
    part("name").textContent = text;
    part("remove").setAttribute("aria-label", `Don't use ${label}`);
    part("remove").addEventListener("click", () => { remove(); drawExtras(); $("chat-text").focus(); });
    return element;
  };
  const kept = pagesKept();
  $("chat-links").replaceChildren(
    ...linksNow().map((link) => chip(link.replace(/^https?:\/\//i, ""), link, () => {
      dismissed.add(link);
    })),
    ...(kept.length ? [chip(
      `Still using: ${kept.map((source) => source.title).join(", ")}`, "the page from before",
      () => { keepPage = false; },
    )] : []),
    ...(filesKept().length ? [chip(
      `Still using: ${filesKept().map((file) => file.name).join(", ")}`, "the files from before",
      () => { keepFiles = false; },
    )] : []),
    ...state.skills.filter((skill) => skills.has(skill.id)).map((skill) =>
      chip(`Skill: ${skill.name}`, `the skill ${skill.name}`, () => { skills.delete(skill.id); drawAttach(); })),
  );
  drawWhere();
}

function forgetExtras() {
  files.forEach((item) => item.release());
  files = [];
  keepFiles = true;
  dismissed = new Set();
  keepPage = true;
}

// ---- What to know before sending ----

let getting = null; // the download of the model that is needed, while it runs
let ticking = 0;

// Say where a message goes, and what has to be done first when the AI isn't ready.
function drawWhere() {
  const model = state.ai.default_model;
  const links = linksNow();
  const pages = links.length + pagesKept().length;
  const sent = files.length || filesKept().length;
  const subject = list.format([
    "Your message",
    ...(sent ? [sent > 1 ? "the files" : "the file"] : []),
    ...(pages ? [pages > 1 ? "the pages' text" : "the page's text"] : []),
    ...(skills.size ? [skills.size > 1 ? "the skills" : "the skill"] : []),
  ]);
  const where = whereText([model], subject, { plural: subject !== "Your message" });
  const opens = links.length ? `Opens ${list.format([...new Set(links.map(hostOf))])} over the internet. ` : "";
  const more = chat && where.outside ? " Earlier messages of this chat go along." : "";
  // On the start page always. In a chat only when something leaves this device.
  $("chat-where").hidden = !model || Boolean(chat && !where.outside && !opens);
  showWhere($("chat-where"), opens + where.text + more, where.outside);

  const about = companyOf(model)?.models.find((found) => found.id === model) ?? state.ai.models.find((found) => found.name === model);
  const blind = files.some(isPicture) && about?.vision === false;
  const problem = model ? problemWith([model]) : null;
  const missing = problem && !companyOf(model) && state.ai.running && !isInstalled(model);
  $("chat-fix").hidden = !problem && !blind;
  $("chat-fix-bar").hidden = !getting;
  $("chat-get").hidden = !missing || Boolean(getting);
  $("chat-fix-link").textContent = blind && !problem ? "Choose another" : missing ? "Other models" : "Set up AI";
  $("chat-fix-text").textContent = getting && missing ? getting.words
    : missing ? `To answer on this ${state.device}, Agentic AI 102 needs an AI model. It's free, and after that it works without internet.`
      : problem ?? (blind ? `${about.name} can't look at pictures. Choose another model beside Send, or take the picture out.` : "");
  if (getting?.percent) $("chat-fix-bar").value = getting.percent;
  else $("chat-fix-bar").removeAttribute("value");
}

// Get the model that is missing, right here, and follow how far it is.
async function getModel() {
  const model = state.ai.default_model;
  getting = { words: "Starting the download", percent: 0 };
  drawWhere();
  try {
    await api.downloadModel(model);
  } catch (problem) {
    getting = null;
    showError(problem.message);
    return drawWhere();
  }
  watchDownload();
}

async function watchDownload() {
  clearTimeout(ticking);
  const model = state.ai.default_model;
  const item = (await api.downloads().catch(() => null))?.findLast((found) => found.model === model);
  if (item && ["waiting", "downloading", "checking"].includes(item.status)) {
    const gb = (bytes) => (bytes / 1e9).toFixed(1);
    const percent = item.total ? Math.floor((100 * item.done) / item.total) : 0;
    getting = {
      percent,
      words: item.status === "checking" ? "Checking the download"
        : item.total ? `Getting the AI model: ${percent}%, ${gb(item.done)} of ${gb(item.total)} GB` : "Starting the download",
    };
    ticking = setTimeout(watchDownload, 1000);
  } else {
    if (getting && item?.status === "failed") showError(item.error);
    if (getting && item?.status === "done") {
      state.ai = await api.status().catch(() => state.ai);
      toast("The AI is ready");
    }
    getting = null;
  }
  drawWhere();
}

function drawBusy() {
  const busy = Boolean(busyRun());
  $("chat-send").hidden = busy;
  $("chat-stop").hidden = !busy;
  document.documentElement.toggleAttribute("data-busy", busy); // the sky holds still, for a faster answer
  turns.forEach((turn) => turn.drawActions(busy));
}

async function send(event) {
  event.preventDefault();
  if ($("chat-send").disabled || busyRun()) return;
  const text = $("chat-text").value;
  const links = linksNow();
  if (files.some((file) => !file.id)) return showError("Wait until the file is added.");
  if (!text.trim() && !links.length && !files.length) return $("chat-text").focus();
  showError("");
  $("chat-send").disabled = true;
  const at = opening;
  try {
    const fresh = await api.sendMessage(chat?.id, text, {
      links, keepPage, files: files.map((file) => file.id), keepFiles, skills: [...skills],
    });
    if ($("chat-text").value === text) $("chat-text").value = "";
    if (at === opening) forgetExtras();
    if (at !== opening) return await loadChats(); // another chat was opened meanwhile
    const isNew = !chat;
    showChat(fresh);
    // Give the new chat its own address without opening it a second time.
    if (isNew) history.replaceState(null, "", `#chat/${fresh.id}`);
    turns.at(-1).element.scrollIntoView({ block: "start", behavior: calm() ? "auto" : "smooth" });
    await loadChats();
  } catch (problem) {
    showError(problem.message);
  } finally {
    $("chat-send").disabled = false;
  }
}

// ---- Opening a chat ----

export async function openChat(id, turnId) {
  // Coming back from Settings leaves a half-written message as it was.
  if (opening && (id || null) === (chat?.id ?? null)) {
    if (turnId) showTurn(turnId);
    return loadChats();
  }
  const mine = ++opening;
  stopFollowing();
  showError("");
  files.forEach((item) => item.stop());
  files = [];
  forgetExtras();
  skills = new Set();
  if (!id) {
    chat = null;
    greet();
    drawConversation();
  }
  const [found] = await Promise.all([id ? api.chat(id) : null, loadChats()]);
  if (mine !== opening || !id) return;
  // Skills stay on for the whole chat, so take them from its last message.
  skills = new Set((found.turns.at(-1)?.run?.skills ?? []).map((skill) => skill.skill_id));
  showChat(found);
  drawChat();
  if (turnId) showTurn(turnId);
  else turns.at(-1)?.element.scrollIntoView({ block: "start" });
}

// Bring a turn that was searched for into view, and mark it for a moment.
function showTurn(id) {
  const element = turns.find((turn) => turn.id === id)?.element;
  if (!element) return;
  element.scrollIntoView({ block: "start", behavior: calm() ? "auto" : "smooth" });
  element.toggleAttribute("data-found", true);
  setTimeout(() => element.removeAttribute("data-found"), 2200);
}

function showChat(fresh) {
  stopFollowing();
  const same = chat?.id === fresh.id;
  chat = fresh;
  if (!same) turns = [];
  drawConversation();
  const run = busyRun();
  if (run) follow(run);
}

function drawTitle() {
  $("page-title").hidden = !chat;
  $("title-words").textContent = chat?.title ?? "";
  $("page-name").textContent = chat ? "" : "New chat";
  document.title = chat ? `${chat.title} - Agentic AI 102` : "Agentic AI 102";
}

function drawConversation() {
  drawTitle();
  setCurrent(chat);
  $("view-chat").toggleAttribute("data-open", Boolean(chat));
  $("sky").toggleAttribute("data-behind", Boolean(chat));
  $("chat-empty").hidden = Boolean(chat);
  $("chat-space").hidden = Boolean(chat);
  // Coming back from another view returns to this chat.
  $("chat-link").hash = chat ? `chat/${chat.id}` : "chat";
  if (!chat) turns = [];
  turns = (chat?.turns ?? []).map((turn, index) => {
    const shown = turns[index];
    if (shown?.id === turn.id) {
      shown.update(turn);
      return shown;
    }
    return makeTurn(turn, { getChat: () => chat, change, say });
  });
  // Only touch the list when turns were added or removed, so an open step stays open.
  const elements = turns.map((turn) => turn.element);
  const now = [...$("turns").children];
  if (now.length !== elements.length || now.some((element, i) => element !== elements[i])) {
    $("turns").replaceChildren(...elements);
  }
  drawExtras();
  drawBusy();
}

function follow(run) {
  const turn = turns.find((shown) => shown.runId() === run.id);
  const data = chat.turns.find((t) => t.run.id === run.id);
  stopFollowing = api.follow(run.id, {
    onRun(fresh) {
      data.run = fresh;
      turn.drawRun(fresh);
      say(isFinished(fresh) ? (fresh.error ?? (fresh.kind ? "The answer is ready" : runWords(fresh)))
        : fresh.kind ? "Answering" : runWords(fresh));
      if (isFinished(fresh)) {
        drawBusy();
        drawExtras();
        loadChats().catch(() => {}); // the list moves, and a title may be on its way
      }
    },
    onText: turn.addText,
    onThinking: ({ step }) => turn.setState(step, "Thinking"),
    onWaiting: (wait) => turn.setState(wait.step, waitWords(wait)),
    onLost: () => say("Connection lost. Trying again"),
  });
}

// Do something that changes the open chat, and show what came of it.
async function change(action) {
  showError("");
  const at = opening;
  try {
    const fresh = await action();
    if (at === opening) showChat(fresh);
    return true;
  } catch (problem) {
    showError(problem.message);
    return false;
  }
}

export function setUpChat() {
  setUpSelector({ chat: () => chat });
  setUpSide({
    onChange({ renamed, deleted }) {
      if (deleted) location.hash = "chat";
      else if (chat && renamed) { chat.title = renamed.title; drawTitle(); }
    },
  });
  $("page-title").addEventListener("click", () => openMenu($("page-title"), chat));
  $("chat-form").addEventListener("submit", send);
  $("chat-get").addEventListener("click", getModel);
  watchDownload(); // one may still be running from before
  $("chat-text").addEventListener("input", () => { showError(""); drawExtras(); });
  $("chat-text").addEventListener("keydown", (event) => {
    // Enter sends on a computer. On a phone it starts a new line. While a word is still
    // being composed, as in Japanese, Enter belongs to the keyboard (229 is for Safari).
    if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
    if (matchMedia("(pointer: coarse)").matches) return;
    event.preventDefault();
    $("chat-form").requestSubmit();
  });
  $("attach").addEventListener("click", () => {
    if (state.skills.length) showMenu($("attach-menu").hidden);
    else $("attach-input").click();
  });
  $("attach-file").addEventListener("click", () => { showMenu(false); $("attach-input").click(); });
  $("attach-input").addEventListener("change", () => {
    const picked = [...$("attach-input").files];
    $("attach-input").value = ""; // so that the same file can be picked again
    attach(picked);
    $("chat-text").focus();
  });
  // Files can also be pasted, or dropped anywhere on the chat.
  $("chat-text").addEventListener("paste", (event) => {
    const pasted = [...event.clipboardData.files];
    if (!pasted.length) return;
    event.preventDefault();
    attach(pasted);
  });
  const view = $("view-chat");
  view.addEventListener("dragover", (event) => {
    if (event.dataTransfer.types.includes("Files")) event.preventDefault();
  });
  view.addEventListener("drop", (event) => {
    if (!event.dataTransfer.files.length) return;
    event.preventDefault();
    attach([...event.dataTransfer.files]);
  });
  // Close the menu with Escape or a press anywhere else.
  $("attach-box").addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("attach-menu").hidden) { showMenu(false); $("attach").focus(); }
  });
  document.addEventListener("click", (event) => {
    if (!$("attach-menu").hidden && !event.composedPath().includes($("attach-box"))) showMenu(false);
  });
  $("chat-stop").addEventListener("click", async () => {
    const run = busyRun();
    if (run) await change(async () => { await api.cancelRun(run.id); return api.chat(chat.id); });
  });
  for (const button of document.querySelectorAll("[data-new-chat]")) {
    button.addEventListener("click", () => {
      if (!chat) greet();
      if (location.hash === "#chat" || !location.hash) openChat();
      else location.hash = "chat";
      $("chat-text").focus();
    });
  }
}
