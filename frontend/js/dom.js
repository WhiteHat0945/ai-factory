// Small helpers shared by the other files.

export const $ = (id) => document.getElementById(id);

// Copy a <template> and return its element plus the parts marked with data-*.
export function copyTemplate(id) {
  const element = $(id).content.firstElementChild.cloneNode(true);
  return { element, part: (name) => element.querySelector(`[data-${name}]`) };
}

export function showNotice(problem) {
  $("notice-text").textContent = problem.message ?? problem;
  $("notice").hidden = false;
}
export const hideNotice = () => { $("notice").hidden = true; };

// options: [value, label] pairs, or { group, options } for a titled group of them.
export function fillSelect(select, options, chosen) {
  const build = (item) => {
    if (Array.isArray(item)) return new Option(item[1], item[0]);
    const group = document.createElement("optgroup");
    group.label = item.group;
    group.append(...item.options.map(build));
    return group;
  };
  select.replaceChildren(...options.map(build));
  if (chosen !== undefined) select.value = chosen;
}

// Say where the text goes, with a yellow edge when it leaves this computer.
export function showWhere(element, text, outside) {
  if (element.textContent !== text) element.textContent = text;
  element.toggleAttribute("data-outside", outside);
}

export function confirmDelete(title, text, action = "Delete", keep = "Keep it") {
  const dialog = $("confirm-dialog");
  $("confirm-title").textContent = title;
  $("confirm-text").textContent = text;
  $("confirm-yes").textContent = action;
  $("confirm-no").textContent = keep;
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "yes"), { once: true });
  });
}

// Behaviour of an editor in a dialog: show errors inside it,
// stay open until saving works, and don't lose typed text on a stray Esc or Back.
export function setUpEditor(dialog, { onSave, onDelete }) {
  const form = dialog.querySelector("form");
  const message = dialog.querySelector("[data-message]");
  const remove = dialog.querySelector("[data-delete]");
  let changed = false;
  let warned = false;

  const say = (text) => { message.textContent = text; };
  const attempt = async (action) => {
    say("");
    try {
      if (await action() !== false) dialog.close();
    } catch (problem) {
      say(problem.message);
    }
  };
  const leave = (event) => {
    if (!changed || warned) return dialog.close();
    event.preventDefault();
    warned = true;
    say("Your changes aren't saved. Cancel again to lose them.");
  };

  form.addEventListener("input", () => { changed = true; warned = false; say(""); });
  form.addEventListener("submit", (event) => { event.preventDefault(); attempt(onSave); });
  dialog.querySelector("[data-cancel]").addEventListener("click", leave);
  dialog.addEventListener("cancel", leave);
  remove.addEventListener("click", () => attempt(onDelete));

  return {
    open(canDelete) {
      changed = false;
      warned = false;
      say("");
      remove.hidden = !canDelete;
      dialog.showModal();
      dialog.scrollTop = 0;
    },
    markChanged() { changed = true; warned = false; say(""); },
  };
}

function copyOldWay(text) {
  const box = document.createElement("textarea");
  box.value = text;
  box.className = "sr-only";
  document.body.append(box);
  box.select();
  const copied = document.execCommand("copy");
  box.remove();
  if (!copied) throw new Error("Not copied");
}

// Copy text, and show a check mark on the button for a moment.
export async function copyText(button, text) {
  try {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      copyOldWay(text); // some browsers inside apps only allow this
    }
    button.toggleAttribute("data-copied", true);
    clearTimeout(button.copied);
    button.copied = setTimeout(() => button.removeAttribute("data-copied"), 2000);
    toast("Copied");
  } catch {
    showNotice("The browser didn't allow copying. Select the text and copy it yourself.");
  }
}

// A short word at the bottom of the page that something is done. It goes away by itself.
let toasting = 0;
export function toast(text) {
  $("toast").textContent = text;
  $("toast").toggleAttribute("data-shown", true);
  clearTimeout(toasting);
  toasting = setTimeout(() => $("toast").removeAttribute("data-shown"), 2000);
}

export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// Shows streamed text as if it were typed. Text often arrives in lumps, so it is let out
// over a few frames, and all of it is out within about a fifth of a second: the AI sets the
// pace, not the animation. `scrolls` keeps the newest line in view inside the box, unless
// the reader has scrolled up.
export function typist(box, { scrolls = false } = {}) {
  let queue = "";
  let frame = 0;

  function put(text) {
    const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
    const last = box.lastChild;
    if (last?.nodeType === Node.TEXT_NODE) last.appendData(text);
    else box.append(text);
    if (scrolls && atEnd) box.scrollTop = box.scrollHeight;
  }
  function next() {
    // Whole characters only, so that an emoji is never cut in half.
    let count = Math.ceil(queue.length / 6);
    if (/[\uD800-\uDBFF]/.test(queue[count - 1])) count += 1;
    put(queue.slice(0, count));
    queue = queue.slice(count);
    frame = queue ? requestAnimationFrame(next) : 0;
  }
  return {
    add(text) {
      box.classList.add("typing");
      if (calm() || document.hidden) {
        put(queue + text);
        queue = "";
        return;
      }
      queue += text;
      frame ||= requestAnimationFrame(next);
    },
    // Show exactly this text, now.
    set(text, typing = false) {
      cancelAnimationFrame(frame);
      frame = 0;
      queue = "";
      if (box.textContent !== text || box.childElementCount) box.textContent = text;
      box.classList.toggle("typing", typing && Boolean(text));
    },
  };
}

// Mark something for one short animation.
export function once(element, name) {
  element.toggleAttribute(name, true);
  setTimeout(() => element.removeAttribute(name), 1000);
}

// ---- Links ----

// The web addresses in a text, found the same way as backend/links.py does. One that starts
// with www. counts too.
export function findLinks(text) {
  const pairs = { ")": "(", "]": "[", "}": "{" };
  const count = (link, letter) => link.split(letter).length;
  const trim = (link) => link.replace(/[.,;:!?*_]+$/, "");
  return [...new Set((text.match(/(?:https?:\/\/|\bwww\.)[^\s<>"'`]+/gi) ?? []).map((found) => {
    let link = trim(found);
    while (pairs[link.at(-1)] && count(link, link.at(-1)) > count(link, pairs[link.at(-1)])) {
      link = trim(link.slice(0, -1));
    }
    return /^www\./i.test(link) ? `https://${link}` : link;
  }))];
}

export function hostOf(link) {
  try {
    return new URL(link.includes("://") ? link : `https://${link}`).hostname || link;
  } catch {
    return link;
  }
}
