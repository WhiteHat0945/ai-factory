// Replies that were made by a line of several workers, in earlier versions of the app: each
// worker's step, and correcting one of them. Then only that step and the later ones run again.

import { api } from "./api.js";
import { calm, copyTemplate, showWhere, typist } from "./dom.js";
import { list, modelLabel, whereText } from "./state.js";
import { showStatus, stepWords } from "./steps.js";

let forms = 0; // so that every form's fields have ids of their own

// The one place to correct a reply: pick a step, then say what to change or edit its text.
export function makeForm(part, getRun, onToggle, change) {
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
export function makeStep(first, index, getRun) {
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
