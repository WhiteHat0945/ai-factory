// The chat. A whole production line answers each message, and any step can be corrected.

import { api, isFinished } from "./api.js";
import { compareTexts } from "./diff.js";
import {
  $, calm, confirmDelete, copyTemplate, copyText, fillSelect, findLinks, hostOf, once, showNotice,
  showWhere, typist,
} from "./dom.js";
import { problemWithFile } from "./skills.js";
import { amountWords, runWords, showStatus, sourceWords, stepWords, waitWords } from "./steps.js";
import { list, modelLabel, problemWith, state, whereText, workerById } from "./state.js";

let chat = null; // the open chat, or null for a new one
let saved = []; // every saved chat: id, title and when it was last used
let turns = []; // what is on the page for each turn of it
let stopFollowing = () => {};
let opening = 0; // so that a slow answer from the backend can't replace a newer chat

// Pages for the next message.
let dismissed = new Set(); // links in the text that the reader took off again
let keepPage = true; // go on using the page from the message before
let files = []; // files for the next message: {name, id, percent, stop}
let keepFiles = true; // go on using the files from the message before
let skills = new Set(); // ids of the skills that are turned on in this chat
let linePicked = false; // the reader chose the line, so it's never changed for them
let lineBefore = null; // the line to go back to when a summary is no longer what is asked

const chosenLine = () => state.lines.find((line) => line.id === $("chat-line").value);
const busyRun = () => chat?.turns.map((turn) => turn.run).find((run) => run && !isFinished(run));
const say = (text) => { if ($("chat-status").textContent !== text) $("chat-status").textContent = text; };

function showError(text) {
  $("chat-error").textContent = text;
  $("chat-error").hidden = !text;
}

// ---- The message box ----

export function drawChat() {
  const before = $("chat-line").value;
  fillSelect($("chat-line"), state.lines.map((line) => [line.id, line.name]));
  const last = chat?.turns.at(-1)?.run?.line_id;
  const wanted = [before, last].find((id) => state.lines.some((line) => line.id === id));
  if (wanted) $("chat-line").value = wanted;

  skills = new Set([...skills].filter((id) => state.skills.some((skill) => skill.id === id)));
  drawAttach();
  drawPicks();
  drawLinks();
  drawBusy();
}

// On an empty chat the lines are laid out to pick from. In a chat, or with more lines than
// fit well, the same choice is the menu in the message box.
function drawPicks() {
  const laidOut = !chat && state.lines.length > 1 && state.lines.length <= 8;
  $("picks").hidden = !laidOut;
  $("chat-line-box").hidden = laidOut || !state.lines.length;
  if (!laidOut) return;
  const focused = $("line-picks").contains(document.activeElement);
  $("line-picks").replaceChildren(...state.lines.map((line) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pill";
    button.textContent = line.name;
    button.setAttribute("aria-pressed", String(line.id === $("chat-line").value));
    button.addEventListener("click", () => {
      $("chat-line").value = line.id;
      pickedByHand();
      $("chat-text").focus();
    });
    return button;
  }));
  if (focused) $("line-picks").querySelector("[aria-pressed=true]")?.focus();
  const names = (chosenLine()?.worker_ids ?? []).map(workerById).filter(Boolean).map((worker) => worker.name);
  $("pick-workers").textContent = names.length > 1
    ? `${list.format(names)} each do a step. You can change any step afterwards.` : "";
}

function pickedByHand() {
  linePicked = true;
  lineBefore = null;
  $("chat-line-note").textContent = "";
  drawPicks();
  drawWhere();
}

// ---- Files and skills ----

const MOST_FILES = 3;
const MOST_SKILLS = 3;

// With no skills yet, the plus goes straight to picking a file.
function drawAttach() {
  const menu = state.skills.length > 0;
  $("attach").setAttribute("aria-label", menu ? "Attach a file or use a skill" : "Attach a file");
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
      drawLinks();
    });
    return element;
  }));
}

function showMenu(open) {
  $("attach-menu").hidden = !open;
  drawAttach();
  if (open) $("attach-file").focus();
}

async function attach(file) {
  const problem = files.length >= MOST_FILES ? `A message can hold up to ${MOST_FILES} files.` : problemWithFile(file, 1e6);
  if (problem) return showError(problem);
  const item = { name: file.name, id: null, percent: 0 };
  files.push(item);
  drawLinks();
  const { answer, stop } = api.attachFile(file, (percent) => { item.percent = percent; drawLinks(); });
  item.stop = stop;
  try {
    const saved = await answer;
    Object.assign(item, { id: saved.id, name: saved.name });
    if (!files.includes(item)) api.detachFile(saved.id).catch(() => {}); // taken off meanwhile
  } catch (error) {
    if (files.includes(item)) showError(`${file.name}: ${error.message}`);
    files = files.filter((other) => other !== item);
  }
  drawLinks();
}

function takeOff(item) {
  files = files.filter((other) => other !== item);
  if (item.id) api.detachFile(item.id).catch(() => {});
  else item.stop?.();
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

function drawLinks() {
  const chip = (text, label, remove) => {
    const { element, part } = copyTemplate("link-chip-template");
    part("name").textContent = text;
    part("remove").setAttribute("aria-label", `Don't use ${label}`);
    part("remove").addEventListener("click", () => { remove(); drawLinks(); $("chat-text").focus(); });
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
    ...files.map((item) => chip(item.id ? item.name : `${item.name}, ${item.percent}%`, item.name, () => takeOff(item))),
    ...(filesKept().length ? [chip(
      `Still using: ${filesKept().map((file) => file.name).join(", ")}`, "the files from before",
      () => { keepFiles = false; },
    )] : []),
    ...state.skills.filter((skill) => skills.has(skill.id)).map((skill) =>
      chip(`Skill: ${skill.name}`, `the skill ${skill.name}`, () => { skills.delete(skill.id); drawAttach(); })),
  );
  chooseLine();
  drawWhere();
}

const wantsSummary = /summar|shorten|tl;?dr|(main|key) (point|idea)|gist|buod|resum|résum|zusammenfass|ringkas/i;

// A link or file with nothing else to do is there to be summarized, so take the line for that,
// unless the reader picked a line.
function chooseLine() {
  if (linePicked) return;
  const words = $("chat-text").value.replace(/(?:https?:\/\/|\bwww\.)\S+/gi, "").trim();
  const summarizer = state.lines.find((line) => line.name === "Shorten a long text")
    ?? state.lines.find((line) => workerById(line.worker_ids[0])?.name === "Summarizer");
  const wanted = summarizer && linksNow().length + files.length > 0 && (!words || wantsSummary.test(words));
  if (wanted && lineBefore === null && $("chat-line").value !== summarizer.id) {
    lineBefore = $("chat-line").value;
    $("chat-line").value = summarizer.id;
    $("chat-line-note").textContent = `"${summarizer.name}" will answer, because you want a summary.`;
  } else if (!wanted && lineBefore !== null) {
    if (state.lines.some((line) => line.id === lineBefore)) $("chat-line").value = lineBefore;
    lineBefore = null;
    $("chat-line-note").textContent = "";
  } else return;
  drawPicks();
}

function forgetLinks() {
  files = [];
  keepFiles = true;
  dismissed = new Set();
  keepPage = true;
  linePicked = false;
  lineBefore = null;
  $("chat-line-note").textContent = "";
}

// Say where a message goes before it is sent, how many requests companies will get, and
// what to do first when the line's AI isn't ready.
function drawWhere() {
  const workers = (chosenLine()?.worker_ids ?? []).map(workerById).filter(Boolean);
  const models = workers.map((worker) => worker.model || state.ai.default_model);
  $("chat-where").hidden = !workers.length || !state.ai.default_model;
  const links = linksNow();
  const pages = links.length + pagesKept().length;
  const sent = files.length || filesKept().length;
  const subject = list.format([
    "Your message",
    ...(sent ? [sent > 1 ? "the files" : "the file"] : []),
    ...(pages ? [pages > 1 ? "the pages' text" : "the page's text"] : []),
    ...(skills.size ? [skills.size > 1 ? "the skills" : "the skill"] : []),
  ]);
  const where = whereText(models, subject, { count: true, plural: subject !== "Your message" });
  const opens = links.length ? `Opens ${list.format([...new Set(links.map(hostOf))])} over the internet. ` : "";
  const more = chat && where.outside ? " Up to 1,000 words of this chat go along." : "";
  showWhere($("chat-where"), opens + where.text + more, where.outside);

  // One notice for whatever has to be done first, and the way to it.
  const problem = state.lines.length ? problemWith(models) : "There are no lines yet.";
  $("chat-fix").hidden = !problem;
  $("chat-fix-text").textContent = problem ?? "";
  $("chat-fix-link").textContent = state.lines.length ? "Set up AI" : "Add one";
  $("chat-fix-link").hash = state.lines.length ? "ai" : "lines";
}

function drawBusy() {
  const busy = Boolean(busyRun());
  $("chat-send").hidden = busy;
  $("chat-stop").hidden = !busy;
  // Corrections have to wait until the line is free.
  turns.forEach((turn) => turn.drawActions(busy));
}

async function send(event) {
  event.preventDefault();
  if ($("chat-send").disabled || busyRun()) return;
  const text = $("chat-text").value;
  if (!chosenLine()) return showError("Add a line in Settings first.");
  const links = linksNow();
  if (files.some((file) => !file.id)) return showError("Wait until the file is uploaded.");
  if (!text.trim() && !links.length && !files.length) return showError("Write a message first.");
  showError("");
  $("chat-send").disabled = true;
  const at = opening;
  try {
    const fresh = await api.sendMessage(chat?.id, chosenLine().id, text, {
      links, keepPage, files: files.map((file) => file.id), keepFiles, skills: [...skills],
    });
    if ($("chat-text").value === text) $("chat-text").value = "";
    if (at === opening) forgetLinks();
    if (at !== opening) return await drawLists(); // another chat was opened meanwhile
    const isNew = !chat;
    showChat(fresh);
    // Give the new chat its own address without opening it a second time.
    if (isNew) history.replaceState(null, "", `#chat/${fresh.id}`);
    turns.at(-1).element.scrollIntoView({ block: "start", behavior: calm() ? "auto" : "smooth" });
    await drawLists();
  } catch (problem) {
    showError(problem.message);
  } finally {
    $("chat-send").disabled = false;
  }
}

// ---- Opening and listing chats ----

export async function openChat(id) {
  // Coming back from Settings leaves a half-written message as it was.
  if (opening && (id || null) === (chat?.id ?? null)) return drawLists();
  const mine = ++opening;
  stopFollowing();
  showError("");
  files.forEach(takeOff);
  forgetLinks();
  skills = new Set();
  if (!id) {
    chat = null;
    drawConversation();
  }
  const [found] = await Promise.all([id ? api.chat(id) : null, drawLists()]);
  if (mine !== opening || !id) return;
  showChat(found);
  $("chat-line").value = "";
  // Skills stay on for the whole chat, so take them from its last message.
  skills = new Set((chat.turns.at(-1)?.run?.skills ?? []).map((skill) => skill.skill_id));
  drawChat();
  turns.at(-1)?.element.scrollIntoView({ block: "start" });
}

async function drawLists() {
  saved = await api.chats();
  fillLists();
}

function fillLists() {
  const open = location.hash.split("/")[1];
  const search = $("find-chat");
  $("chat-search").hidden = saved.length < 6;
  const wanted = $("chat-search").hidden ? "" : search.value.trim().toLowerCase();
  const found = saved.filter(({ title }) => title.toLowerCase().includes(wanted));
  if (!found.length) {
    const empty = document.createElement("li");
    empty.className = "hint px-3 py-2";
    empty.textContent = saved.length ? "No chat title has that. Try another word." : "Your chats will be kept here.";
    $("chat-list").replaceChildren(empty);
    return;
  }
  $("chat-list").replaceChildren(...found.map(({ id, title }) => {
    const { element, part } = copyTemplate("chat-row-template");
    const current = id === open || id === chat?.id;
    part("title").textContent = title;
    part("link").href = `#chat/${id}`;
    if (current) part("link").setAttribute("aria-current", "page");
    // Only the open chat can be deleted, so the list stays calm and slips do no harm.
    part("delete").hidden = !current;
    part("delete").setAttribute("aria-label", `Delete ${title}`);
    part("delete").addEventListener("click", () => removeChat(id, title));
    return element;
  }));
}

async function removeChat(id, title) {
  if (!await confirmDelete("Delete this chat?", `"${title}" and every version of its replies will be gone for good.`)) return;
  try {
    await api.deleteChat(id);
    if (chat?.id === id) location.hash = "chat";
    else await drawLists();
  } catch (problem) {
    showNotice(problem);
  }
}

// ---- The conversation ----

function showChat(fresh) {
  stopFollowing();
  const same = chat?.id === fresh.id;
  chat = fresh;
  if (!same) turns = [];
  drawConversation();
  const run = busyRun();
  if (run) follow(run);
}

function drawConversation() {
  $("page-title").textContent = chat?.title ?? "New chat";
  document.title = chat ? `${chat.title} - AI Factory` : "AI Factory";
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
    return makeTurn(turn);
  });
  // Only touch the list when turns were added or removed, so an open step stays open.
  const elements = turns.map((turn) => turn.element);
  const now = [...$("turns").children];
  if (now.length !== elements.length || now.some((element, i) => element !== elements[i])) {
    $("turns").replaceChildren(...elements);
  }
  drawPicks();
  drawLinks();
  drawBusy();
}

function follow(run) {
  const turn = turns.find((shown) => shown.runId() === run.id);
  const data = chat.turns.find((t) => t.run.id === run.id);
  stopFollowing = api.follow(run.id, {
    onRun(fresh) {
      data.run = fresh;
      turn.drawRun(fresh);
      say(isFinished(fresh) ? (fresh.error ?? runWords(fresh)) : runWords(fresh));
      if (isFinished(fresh)) { drawBusy(); drawLinks(); }
    },
    onText: turn.addText,
    onThinking: ({ step }) => turn.setState(step, "Thinking"),
    onWaiting: (wait) => turn.setState(wait.step, waitWords(wait)),
    onLost: () => say("Connection lost. Trying again"),
  });
}

const changeWords = {
  edit: (worker) => `You edited ${worker}'s text`,
  ask: (worker) => `You asked ${worker} for a change`,
  again: (worker) => `Run again from ${worker}`,
};

// One message and the line's reply to it.
function makeTurn(turn) {
  const { element, part } = copyTemplate("turn-template");
  let run = null;
  let steps = [];
  let comparing = false;
  let busy = false;
  const answer = typist(part("answer-text"));
  const form = makeForm(part, () => run, () => drawActions(busy));

  const place = () => turn.versions.findIndex((version) => version.id === turn.run.id);

  function update(fresh) {
    if (turn.run.id !== fresh.run.id) comparing = false;
    turn = fresh;
    part("text").textContent = turn.text;
    const used = [
      ...(turn.run.files ?? []).filter((file) => !file.kept).map((file) => file.name),
      ...(turn.run.skills ?? []).map((skill) => `Skill: ${skill.name}`),
    ];
    part("with").hidden = !used.length;
    part("with").textContent = used.join(", ");
    drawRun(turn.run);
    const change = turn.versions[place()]?.change;
    part("versions").hidden = turn.versions.length < 2;
    part("version").textContent = `Version ${place() + 1} of ${turn.versions.length}`;
    part("version").title = change ? changeWords[change.action](change.worker) : "The first answer";
  }

  function drawRun(fresh) {
    const before = run?.id === fresh.id ? run.status : null;
    if (run?.id !== fresh.id) {
      steps = fresh.steps.map((step, index) => makeStep(step, index, () => run));
      part("steps").replaceChildren(...steps.map((step) => step.element));
      form.close();
    }
    run = fresh;
    const finished = isFinished(run);
    if (run.status === "done" && before === "running") once(element, "data-just-finished");
    // The steps are open while there is something to watch, and fold away after that.
    if (!finished && before === null) part("work").open = true;
    if (finished && before && before !== run.status) part("work").open = run.status !== "done";
    drawSources();
    part("line").textContent = `Reply from ${run.line_name}`;
    part("status").textContent = runWords(run)
      + (run.history_cut ? ". Older parts of this chat were left out" : "");
    run.steps.forEach((step, index) => steps[index].draw(step));

    const stopped = run.steps.findIndex((step) => step.status !== "done");
    part("problem").hidden = run.status !== "failed";
    part("problem").textContent = run.error ?? "";
    part("again").hidden = !["failed", "cancelled"].includes(run.status);
    if (stopped >= 0) part("again").textContent = `Run again from ${run.steps[stopped].worker}`;
    drawAnswer();
  }

  // The pages: what is being done with them now, and once the answer is there, what it used.
  function drawSources() {
    const sources = run.sources ?? [];
    part("sources").hidden = !sources.length;
    part("sources").replaceChildren(...sources.map((source) => {
      const { element: row, part: piece } = copyTemplate("source-template");
      row.dataset.source = source.status;
      piece("state").textContent = sourceWords(source);
      piece("address").textContent = source.title ? `${source.title}, ${source.url}` : source.url;
      return row;
    }));
    part("used").hidden = !sources.length || run.status !== "done";
    if (part("used").hidden) return;
    part("used").replaceChildren(...sources.map((source) => {
      const { element: row, part: piece } = copyTemplate("used-template");
      piece("link").textContent = source.title;
      if (/^https?:\/\//i.test(source.url)) piece("link").href = source.url;
      piece("address").textContent = `${source.url}, ${amountWords(source)} read`;
      return row;
    }));
  }

  // The last worker's text is the answer, and shows in the open while it's being written.
  function drawAnswer() {
    const last = run.steps.at(-1);
    const done = last.status === "done";
    part("answer").hidden = !last.output || !(done || last.status === "running");
    part("copy").hidden = !done;
    part("compare").hidden = !done || place() < 1;
    part("compare").setAttribute("aria-pressed", String(comparing));
    part("compare").textContent = comparing ? "Hide changes" : "Show changes";
    if (comparing) return;
    part("compared").hidden = true;
    answer.set(last.output, last.status === "running");
  }

  // Mark what is new and what is gone compared with the version before this one.
  async function toggleCompare() {
    comparing = !comparing;
    drawAnswer();
    if (!comparing) return;
    const shown = run.id;
    const before = await api.run(turn.versions[place() - 1].id).catch(() => null);
    if (!comparing || run.id !== shown) return;
    const old = before?.steps.at(-1).output;
    const parts = before?.status === "done" ? compareTexts(old, run.steps.at(-1).output) : null;
    part("compared").hidden = false;
    part("compared").textContent = !before ? "The earlier version couldn't be opened."
      : before.status !== "done" ? "The version before this one wasn't finished, so there is nothing to compare."
        : !parts ? "These two versions are too long to compare."
          : parts.every(({ kind }) => kind === "same") ? "Both versions have the same answer."
            : `Compared with version ${place()}: underlined is new, crossed out is gone.`;
    if (!parts) return;
    part("answer-text").replaceChildren(...parts.map(({ kind, text }) => {
      if (kind === "same") return document.createTextNode(text);
      const mark = document.createElement(kind === "added" ? "ins" : "del");
      mark.textContent = text;
      return mark;
    }));
  }

  // Corrections have to wait until the line is free.
  function drawActions(isBusy) {
    busy = isBusy;
    const at = place();
    part("again").disabled = busy;
    part("earlier").disabled = busy || at <= 0;
    part("later").disabled = busy || at >= turn.versions.length - 1;
    part("change").hidden = busy || form.isOpen() || !isFinished(run) || !run.steps.some((step) => step.output);
    part("submit").disabled = busy;
  }

  const move = (by) => async () => {
    await change(() => api.chooseVersion(chat.id, turn.id, turn.versions[place() + by].id));
    say(`${part("version").textContent}. ${part("version").title}`);
  };
  part("earlier").addEventListener("click", move(-1));
  part("later").addEventListener("click", move(1));
  part("compare").addEventListener("click", toggleCompare);
  part("copy").addEventListener("click", (event) =>
    copyText(event.currentTarget, run.steps.at(-1).output));
  part("again").addEventListener("click", () =>
    change(() => api.redoStep(run.id, run.steps.findIndex((step) => step.status !== "done"), "again")));

  update(turn);
  return {
    id: turn.id,
    element,
    update,
    drawRun,
    drawActions,
    runId: () => run.id,
    setState: (index, text) => steps[index].setState(text),
    addText({ step: index, text }) {
      run.steps[index].output += text;
      steps[index].addText(text);
      if (index === run.steps.length - 1) {
        part("answer").hidden = false;
        answer.add(text);
      }
    },
  };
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

let forms = 0; // so that every form's fields have ids of their own

// The one place to correct a reply: pick a step, then say what to change or edit its text.
function makeForm(part, getRun, onToggle) {
  const id = `fix-${++forms}`;
  const form = part("form");
  const field = part("field");
  let index = 0;
  let action = "ask";
  field.id = id;
  part("label").htmlFor = id;
  part("next").id = `${id}-next`;
  field.setAttribute("aria-describedby", part("next").id);

  function draw() {
    const run = getRun();
    const step = run.steps[index];
    const later = run.steps.slice(index + 1);
    const again = action === "ask" ? [step, ...later] : later;
    part("label").textContent = action === "ask" ? `What should ${step.worker} change?` : `${step.worker}'s text`;
    field.classList.toggle("field-short", action === "ask");
    part("submit").textContent = action === "ask" ? "Change it" : "Use my text";
    part("switch").textContent = action === "ask" ? "Edit the text myself" : `Tell ${step.worker} what to change`;
    const lost = later.filter((s) => s.edited).map((s) => s.worker);
    const where = whereText(again.map((s) => s.model),
      list.format(["The text", ...(run.sources?.length ? ["the page"] : []), ...(run.files?.length ? ["the files"] : [])]),
      { count: true, plural: Boolean(run.sources?.length || run.files?.length) });
    showWhere(part("next"), again.length
      ? `Runs again: ${list.format(again.map((s) => s.worker))}. ${where.text}`
        + (lost.length ? ` Your own edit of ${list.format(lost)} is replaced in the new version.` : "")
      : "No worker has to run again.", again.length > 0 && where.outside);
  }

  function close() {
    form.hidden = true;
    field.value = "";
  }

  part("change").addEventListener("click", () => {
    const { steps } = getRun();
    action = "ask";
    index = steps.findLastIndex((step) => step.output);
    part("choices").replaceChildren(...steps.flatMap((step, at) => {
      if (!step.output) return [];
      const { element, part: piece } = copyTemplate("choice-template");
      const radio = element.querySelector("input");
      piece("name").textContent = step.worker;
      radio.name = `${id}-step`;
      radio.checked = at === index;
      radio.addEventListener("change", () => {
        index = at;
        if (action === "edit") field.value = steps[index].output;
        draw();
      });
      return [element];
    }));
    form.hidden = false;
    draw();
    onToggle();
    field.focus({ preventScroll: true });
    form.scrollIntoView({ block: "nearest", behavior: calm() ? "auto" : "smooth" });
  });
  part("switch").addEventListener("click", () => {
    action = action === "ask" ? "edit" : "ask";
    field.value = action === "edit" ? getRun().steps[index].output : "";
    draw();
    field.focus();
  });
  part("cancel").addEventListener("click", () => { close(); onToggle(); part("change").focus(); });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (part("submit").disabled || !field.value.trim()) return;
    part("submit").disabled = true;
    if (!await change(() => api.redoStep(getRun().id, index, action, field.value))) onToggle();
  });
  return { close, isOpen: () => !form.hidden };
}

// One worker's step inside a reply: who, how it's going, and what it wrote.
function makeStep(first, index, getRun) {
  const { element, part } = copyTemplate("chat-step-template");
  const output = typist(part("output"), { scrolls: true });
  part("number").textContent = index + 1;
  part("name").textContent = first.worker;
  part("model").textContent = modelLabel(first.model);
  part("output").setAttribute("aria-label", `${first.worker}'s text`);

  return {
    element,
    draw(step) {
      const before = element.dataset.status;
      showStatus(element, step, before, index);
      part("state").textContent = stepWords(step);
      part("requests").hidden = !step.requests?.length;
      part("requests").textContent = `You asked: ${(step.requests ?? []).join("\nThen: ")}`;
      part("note").hidden = !step.note;
      part("note").textContent = step.note ?? "";
      output.set(step.output, step.status === "running");
      // Open a step while it writes. The last one writes into the answer below instead.
      const isLast = index === getRun().steps.length - 1;
      if (step.status === "running" && before !== "running" && !isLast) part("details").open = true;
      if (step.status === "done" && before === "running") part("details").open = false;
    },
    setState: (text) => { part("state").textContent = text; },
    addText(text) {
      part("state").textContent = "Working";
      element.removeAttribute("data-quiet");
      output.add(text);
    },
  };
}

export function setUpChat() {
  $("chat-form").addEventListener("submit", send);
  $("chat-line").addEventListener("change", pickedByHand);
  $("find-chat").addEventListener("input", fillLists);
  $("chat-text").addEventListener("input", () => { showError(""); drawLinks(); });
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
    showError("");
    picked.forEach(attach);
    $("chat-text").focus();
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
      if (location.hash === "#chat" || !location.hash) openChat();
      else location.hash = "chat";
      $("chat-text").focus();
    });
  }
}
