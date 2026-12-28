// The list of saved chats: finding, renaming and deleting them, and the menu for that.

import { api } from "./api.js";
import { $, confirmDelete, copyTemplate, showNotice, toast } from "./dom.js";

let saved = []; // every saved chat: id, title, when it was last used, whether it's being named
let current = null; // {id, title} of the open chat
let wanted = ""; // what is being searched for
let results = null; // what was found, or null when nobody is searching
let looking = 0; // so that a slow answer can't replace a newer one
let timer = 0;
let tellChat = () => {};

// ---- The list ----

const DAY = 86400000;
const when = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });

function group(updated) {
  const midnight = new Date().setHours(0, 0, 0, 0);
  const time = updated * 1000;
  if (time >= midnight) return "Today";
  if (time >= midnight - DAY) return "Yesterday";
  if (time >= midnight - 7 * DAY) return "Last 7 days";
  if (time >= midnight - 30 * DAY) return "Last 30 days";
  return "Older";
}

function row(chat, title, hash) {
  const { element, part } = copyTemplate("chat-row-template");
  part("title").append(...title);
  part("link").href = hash;
  if (chat.id === current?.id) part("link").setAttribute("aria-current", "page");
  const words = part("title").textContent;
  part("more").setAttribute("aria-label", `Rename or delete ${words}`);
  part("more").addEventListener("click", (event) => openMenu(event.currentTarget, { id: chat.id, title: words }));
  return { element, part };
}

const marked = (pieces) => pieces.map(([text, hit]) => {
  if (!hit) return text;
  const mark = document.createElement("mark");
  mark.textContent = text;
  return mark;
});

function say(text) {
  const element = document.createElement("li");
  element.className = "hint px-3 py-2";
  element.textContent = text;
  return element;
}

function draw() {
  $("chat-search").hidden = !saved.length;
  if (results) {
    $("chat-list").replaceChildren(...(results.length ? results.map((found) => {
      const { element, part } = row(found, marked(found.title), `#chat/${found.id}${found.turn ? `/${found.turn}` : ""}`);
      part("text").hidden = !found.text.some(([, hit]) => hit);
      part("text").append(...marked(found.text));
      part("when").hidden = false;
      part("when").textContent = when.format(found.updated * 1000);
      return element;
    }) : [say(`No chat has "${wanted}". Try fewer or other words.`)]));
    $("find-status").textContent = results.length === 1 ? "1 chat found" : `${results.length} chats found`;
    return;
  }
  $("find-status").textContent = "";
  let last = "";
  $("chat-list").replaceChildren(...(saved.length ? saved.flatMap((chat) => {
    const name = group(chat.updated);
    const head = name === last ? [] : [document.createElement("li")];
    if (head.length) {
      head[0].className = "side-group";
      head[0].textContent = name;
    }
    last = name;
    return [...head, row(chat, [chat.title], `#chat/${chat.id}`).element];
  }) : [say("Your chats will be kept here.")]));
}

// Which chat is open, for the mark in the list.
export function setCurrent(chat) {
  current = chat && { id: chat.id, title: chat.title };
  draw();
}

export const hasChats = () => saved.length > 0;

export async function loadChats() {
  clearTimeout(timer);
  saved = await api.chats();
  const open = saved.find((chat) => chat.id === current?.id);
  if (open && open.title !== current.title) {
    current.title = open.title;
    tellChat({ renamed: open });
  }
  draw();
  // A title is on its way, so look again in a moment.
  if (saved.some((chat) => chat.naming)) timer = setTimeout(() => loadChats().catch(() => {}), 1200);
}

// ---- Search ----

async function search() {
  wanted = $("find-chat").value.trim();
  const mine = ++looking;
  if (!wanted) {
    results = null;
    return draw();
  }
  try {
    const found = await api.search(wanted);
    if (mine !== looking) return;
    results = found;
  } catch (problem) {
    if (mine === looking) $("chat-list").replaceChildren(say(problem.message));
    return;
  }
  draw();
}

// ---- Renaming and deleting ----

let chosen = null; // the chat the menu is about
let opener = null;

function closeMenu(refocus) {
  const menu = $("chat-menu");
  if (!menu.matches(":popover-open")) return;
  menu.hidePopover();
  opener?.setAttribute("aria-expanded", "false");
  if (refocus) opener?.focus();
}

export function openMenu(button, chat) {
  const menu = $("chat-menu");
  const again = menu.matches(":popover-open") && opener === button;
  closeMenu();
  if (again) return;
  chosen = chat;
  opener = button;
  menu.showPopover();
  button.setAttribute("aria-expanded", "true");
  const place = button.getBoundingClientRect();
  const size = menu.getBoundingClientRect();
  const below = place.bottom + 4 + size.height < innerHeight;
  menu.style.top = `${below ? place.bottom + 4 : Math.max(8, place.top - size.height - 4)}px`;
  menu.style.left = `${Math.max(8, Math.min(place.left, innerWidth - size.width - 8))}px`;
  $("chat-rename").focus({ preventScroll: true });
}

function rename() {
  const { id, title } = chosen;
  closeMenu();
  const dialog = $("rename-dialog");
  $("rename-title").value = title;
  $("rename-problem").textContent = "";
  dialog.returnValue = "";
  dialog.showModal();
  $("rename-title").select();
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const words = $("rename-title").value.trim();
    if (!words) { $("rename-problem").textContent = "Write a title first."; return; }
    try {
      const fresh = await api.renameChat(id, words);
      dialog.close();
      if (current?.id === id) { current.title = fresh.title; tellChat({ renamed: fresh }); }
      await loadChats();
      if (results) await search();
      toast("Chat renamed");
    } catch (problem) {
      $("rename-problem").textContent = problem.message;
    }
  };
}

async function remove() {
  const { id, title } = chosen;
  closeMenu();
  if (!await confirmDelete("Delete this chat?", `"${title}" and everything in it will be gone for good.`)) return;
  try {
    await api.deleteChat(id);
    if (current?.id === id) tellChat({ deleted: id });
    await loadChats();
    if (results) await search();
    toast("Chat deleted");
  } catch (problem) {
    showNotice(problem);
  }
}

export function setUpSide({ onChange }) {
  tellChat = onChange;
  let typing = 0;
  $("find-chat").addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(search, 180); });
  $("find-chat").addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !$("find-chat").value) return;
    event.preventDefault(); // clears the search first, and only then closes the list
    $("find-chat").value = "";
    search();
  });
  $("chat-rename").addEventListener("click", rename);
  $("chat-delete").addEventListener("click", remove);
  $("rename-cancel").addEventListener("click", () => $("rename-dialog").close());
  $("chat-menu").addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); closeMenu(true); }
    if (["ArrowDown", "ArrowUp"].includes(event.key)) {
      event.preventDefault();
      (document.activeElement === $("chat-rename") ? $("chat-delete") : $("chat-rename")).focus();
    }
  });
  document.addEventListener("pointerdown", (event) => {
    if (!$("chat-menu").contains(event.target) && !opener?.contains(event.target)) closeMenu();
  });
  addEventListener("scroll", () => closeMenu(), { capture: true, passive: true });
  addEventListener("resize", () => closeMenu());
}
