// ChatMessage: one message and its reply, with everything that can be done with them.

import { api, isFinished } from "./api.js";
import { fileCard } from "./attach.js";
import { makeForm, makeStep } from "./correct.js";
import { compareTexts } from "./diff.js";
import { copyTemplate, copyText, findLinks, once } from "./dom.js";
import { answerBox } from "./render.js";
import { state } from "./state.js";
import { amountWords, runWords, sourceWords, waitWords } from "./steps.js";

const changeWords = {
  edit: (worker) => `You edited ${worker}'s text`,
  ask: (worker) => `You asked ${worker} for a change`,
  again: () => "Another answer",
  message: () => "You changed your message",
};
const SLOW = 9000; // milliseconds without a word, before the page says why

// `getChat` gives the open chat, and `change` does something to it and shows what came of it.
export function makeTurn(turn, { getChat, change, say }) {
  const { element, part } = copyTemplate("turn-template");
  let run = null;
  let steps = [];
  let comparing = false;
  let busy = false;
  let slow = 0;
  const answer = answerBox(part("answer-text"));
  const form = makeForm(part, () => run, () => drawActions(busy), change);
  const byLine = () => !run.kind; // made by a line of workers, not by the assistant

  const place = () => turn.versions.findIndex((version) => version.id === turn.run.id);
  const isLast = () => getChat()?.turns.at(-1)?.id === turn.id;

  function update(fresh) {
    if (turn.run.id !== fresh.run.id) comparing = false;
    turn = fresh;
    part("text").textContent = turn.text;
    part("files").replaceChildren(...(turn.run.files ?? []).filter((file) => !file.kept).map((file) => {
      const item = document.createElement("li");
      item.append(fileCard(file));
      return item;
    }));
    const used = (turn.run.skills ?? []).map((skill) => `Skill: ${skill.name}`);
    part("with").hidden = !used.length;
    part("with").textContent = used.join(", ");
    closeEditor();
    drawRun(turn.run);
    const what = turn.versions[place()]?.change;
    part("versions").hidden = turn.versions.length < 2;
    part("version").textContent = `${place() + 1} of ${turn.versions.length}`;
    part("version").title = what ? changeWords[what.action](what.worker) : "The first answer";
  }

  function drawRun(fresh) {
    const before = run?.id === fresh.id ? run.status : null;
    if (run?.id !== fresh.id) {
      steps = fresh.kind ? [] : fresh.steps.map((step, index) => makeStep(step, index, () => run));
      part("steps").replaceChildren(...steps.map((step) => step.element));
      form.close();
    }
    run = fresh;
    const finished = isFinished(run);
    if (run.status === "done" && before === "running") once(element, "data-just-finished");
    part("work").hidden = !byLine();
    if (byLine()) {
      if (!finished && before === null) part("work").open = true;
      if (finished && before && before !== run.status) part("work").open = run.status !== "done";
      part("status").textContent = runWords(run);
      run.steps.forEach((step, index) => steps[index].draw(step));
    }
    part("line").textContent = byLine() ? `Reply from ${run.line_name}` : "Answer";
    drawWaiting();
    drawSources();

    const stopped = run.steps.findIndex((step) => step.status !== "done");
    part("problem").hidden = run.status !== "failed";
    part("problem").textContent = run.error ?? "";
    part("stopped").hidden = run.status !== "cancelled" || byLine();
    part("again").hidden = !["failed", "cancelled"].includes(run.status);
    part("again").textContent = byLine() && stopped >= 0 ? `Run again from ${run.steps[stopped].worker}` : "Try again";
    const notes = finished ? [
      ...(byLine() ? [] : run.steps.map((step) => step.note)),
      run.history_cut && "This chat is long, so the oldest messages were left out of this answer.",
    ].filter(Boolean) : [];
    part("notes").hidden = !notes.length;
    part("notes").textContent = notes.join(" ");
    drawAnswer();
  }

  // What is going on before the first word is there.
  function drawWaiting(words) {
    const last = run.steps.at(-1);
    const quiet = !isFinished(run) && !byLine() && !last.output;
    part("waiting").hidden = !quiet;
    clearTimeout(slow);
    if (!quiet) return;
    const reading = run.sources?.find((source) => !["done", "waiting"].includes(source.status));
    const own = run.files?.filter((file) => !file.kept) ?? [];
    part("doing").textContent = words ?? (run.status === "queued" ? "Waiting for another answer to finish"
      : reading ? sourceWords(reading)
        : last.waiting ? waitWords(last.waiting)
          : own.some((file) => file.kind === "picture") ? "Looking at the picture"
            : own.length ? "Reading the file" : "Thinking");
    if (run.status === "running" && !words && !reading) {
      slow = setTimeout(() => {
        if (!run.steps.at(-1).output) part("doing").textContent += `. The first words take a while on this ${state.device}`;
      }, SLOW);
    }
  }

  // The pages: what is being done with them now, and once the answer is there, what it used.
  function drawSources() {
    const sources = run.sources ?? [];
    part("sources").hidden = !byLine() || !sources.length;
    part("sources").replaceChildren(...(byLine() ? sources : []).map((source) => {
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

  // The last step's text is the answer, and shows in the open while it's being written.
  function drawAnswer() {
    const last = run.steps.at(-1);
    const done = last.status === "done";
    const stoppedHalfway = !byLine() && run.status === "cancelled" && last.output;
    part("answer").hidden = !last.output || !(done || stoppedHalfway || last.status === "running");
    part("copy").hidden = !(done || stoppedHalfway);
    part("compare").hidden = !done || place() < 1 || !isFinished(run);
    part("compare").setAttribute("aria-pressed", String(comparing));
    part("compare").textContent = comparing ? "Hide changes" : "Show changes";
    if (comparing) return;
    part("compared").hidden = true;
    answer.set(last.output, last.status === "running" && Boolean(last.output), run.kind);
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
    answer.forget();
    const text = document.createElement("p");
    text.className = "whitespace-pre-wrap";
    text.append(...parts.map(({ kind, text: words }) => {
      if (kind === "same") return document.createTextNode(words);
      const mark = document.createElement(kind === "added" ? "ins" : "del");
      mark.textContent = words;
      return mark;
    }));
    part("answer-text").replaceChildren(text);
  }

  // Nothing else can start while a reply is being written.
  function drawActions(isBusy) {
    busy = isBusy;
    const at = place();
    const finished = isFinished(run);
    part("again").disabled = busy;
    part("earlier").disabled = busy || at <= 0;
    part("later").disabled = busy || at >= turn.versions.length - 1;
    part("change").hidden = !byLine() || busy || form.isOpen() || !finished || !run.steps.some((step) => step.output);
    part("submit").disabled = busy;
    part("edit").disabled = busy;
    part("send-edit").disabled = busy;
    part("regenerate").hidden = !finished || run.status !== "done";
    part("regenerate").disabled = busy;
    part("tools").hidden = !finished;
  }

  // ---- Editing the message ----

  function closeEditor() {
    part("editor").hidden = true;
    part("message").hidden = false;
  }

  part("edit").addEventListener("click", () => {
    part("message").hidden = true;
    part("editor").hidden = false;
    part("edit-hint").hidden = isLast();
    part("edit-text").value = turn.text;
    part("edit-text").focus();
  });
  part("cancel-edit").addEventListener("click", () => { closeEditor(); part("edit").focus(); });
  part("edit-text").addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); closeEditor(); part("edit").focus(); }
  });
  part("editor").addEventListener("submit", async (event) => {
    event.preventDefault();
    const text = part("edit-text").value.trim();
    if (!text || part("send-edit").disabled) return;
    if (text === turn.text) return closeEditor();
    part("send-edit").disabled = true;
    // The links it had stay, unless they were taken out of the text.
    const links = findLinks(text);
    if (!await change(() => api.editMessage(getChat().id, turn.id, text, links))) part("send-edit").disabled = false;
  });

  const move = (by) => async () => {
    if (await change(() => api.chooseVersion(getChat().id, turn.id, turn.versions[place() + by].id))) {
      say(`Version ${part("version").textContent}. ${part("version").title}`);
    }
  };
  const another = () => change(() => api.answerAgain(getChat().id, turn.id));
  part("earlier").addEventListener("click", move(-1));
  part("later").addEventListener("click", move(1));
  part("compare").addEventListener("click", toggleCompare);
  part("copy").addEventListener("click", (event) => copyText(event.currentTarget, run.steps.at(-1).output));
  part("copy-message").addEventListener("click", (event) => copyText(event.currentTarget, turn.text));
  part("regenerate").addEventListener("click", another);
  part("again").addEventListener("click", () => (byLine()
    ? change(() => api.redoStep(run.id, run.steps.findIndex((step) => step.status !== "done"), "again"))
    : another()));

  update(turn);
  return {
    id: turn.id,
    element,
    update,
    drawRun,
    drawActions,
    runId: () => run.id,
    setState(index, text) {
      if (byLine()) steps[index].setState(text);
      else drawWaiting(text);
    },
    addText({ step: index, text }) {
      run.steps[index].output += text;
      steps[index]?.addText(text);
      if (index === run.steps.length - 1) {
        clearTimeout(slow);
        part("waiting").hidden = true;
        part("answer").hidden = false;
        answer.add(text);
      }
    },
  };
}
