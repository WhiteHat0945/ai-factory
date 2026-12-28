// Jobs from before the chat existed. They can be read, copied and deleted.

import { api, isFinished } from "./api.js";
import { $, confirmDelete, copyTemplate, copyText, showNotice } from "./dom.js";

const words = {
  queued: "Waiting", running: "Running now", done: "Done", failed: "Failed", cancelled: "Stopped",
};
const when = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const whenWords = (run) => `${words[run.status]}, ${when.format(run.created * 1000)}`;

let shown = null;

export async function drawJobs() {
  const runs = await api.runs();
  $("jobs-link").hidden = !runs.length;
  $("job-list").replaceChildren(...runs.map((run) => {
    const { element, part } = copyTemplate("item-template");
    part("name").textContent = run.line_name;
    part("about").textContent = run.job;
    part("more").textContent = whenWords(run);
    part("open").addEventListener("click", () => { location.hash = `job/${run.id}`; });
    return element;
  }));
}

export async function openJob(id) {
  shown = await api.run(id);
  const last = shown.steps.at(-1);
  $("job-line").textContent = shown.line_name;
  $("job-when").textContent = whenWords(shown);
  $("job-text").textContent = shown.job;
  $("job-error").textContent = shown.error ?? "";
  $("job-steps").replaceChildren(...shown.steps.filter((step) => step.output).map((step) => {
    const { element, part } = copyTemplate("job-step-template");
    part("name").textContent = step.worker;
    part("output").textContent = step.output;
    element.open = step === last;
    return element;
  }));
  $("job-copy").hidden = last.status !== "done";
  $("job-delete").hidden = !isFinished(shown);
}

export function setUpJobs() {
  $("job-copy").addEventListener("click", (event) =>
    copyText(event.currentTarget, shown.steps.at(-1).output));
  $("job-delete").addEventListener("click", async () => {
    if (!await confirmDelete("Delete this job?", "Its text and results will be gone for good.")) return;
    try {
      await api.deleteRun(shown.id);
      await drawJobs();
      location.hash = $("jobs-link").hidden ? "lines" : "jobs";
    } catch (problem) {
      showNotice(problem);
    }
  });
}
