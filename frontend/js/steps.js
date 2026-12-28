// The words and the motion for a line at work. Only says what the backend really did.

import { once } from "./dom.js";
import { list } from "./state.js";

export const waitWords = ({ company, seconds }) =>
  `Waiting ${seconds} s, because ${company} limits how fast you can ask`;

export function stepWords(step) {
  if (step.edited) return "Edited by you";
  if (step.kept) return "Kept";
  if (step.status === "running") return step.waiting ? waitWords(step.waiting) : "Working";
  return { waiting: "", done: `${step.seconds} s`, failed: "Stopped with a problem", cancelled: "Stopped" }[step.status];
}

const number = new Intl.NumberFormat();

export const amountWords = ({ part, words, words_read: read }) =>
  (part ? `the first ${number.format(read)} of ${number.format(words)} words` : `${number.format(words)} words`);

export const sourceWords = (source) => ({
  waiting: () => "Next page to open",
  opening: () => "Opening the page",
  reading: () => "Reading the page",
  failed: () => "This page wasn't read",
  done: () => (source.kept ? "Already read earlier" : `Read ${amountWords(source)}`),
})[source.status]();

export function runWords(run) {
  if (run.status === "queued") return "Waiting for another answer to finish";
  if (run.status === "done") return `Made by ${list.format(run.steps.map((step) => step.worker))}`;
  if (run.status === "cancelled") return "You stopped this reply";
  if (run.status === "failed") return "The line stopped";
  const reading = run.sources?.find((source) => source.status !== "done");
  if (reading) return sourceWords(reading);
  const at = run.steps.findIndex((step) => step.status === "running");
  if (at < 0) return "Starting";
  const page = run.sources?.length ? " from the page" : "";
  return `Step ${at + 1} of ${run.steps.length}: ${run.steps[at].worker} is working${page}`;
}

// The colors and the motion of a step: the work arriving, being done, and landing.
export function showStatus(element, step, before, index) {
  element.dataset.status = step.status;
  element.toggleAttribute("data-quiet", step.status === "running" && !step.output);
  if (step.status === "running" && before === "waiting" && index > 0) once(element, "data-handover");
  if (step.status === "done" && before === "running") once(element, "data-just-done");
}
