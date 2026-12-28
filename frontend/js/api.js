// Everything the page says to the Python backend goes through this file.

async function call(method, path, body) {
  let reply;
  try {
    reply = await fetch(`/api${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("The factory's Python backend isn't answering. Start it again with: python start.py");
  }
  if (reply.status === 204) return null;
  const data = await reply.json().catch(() => null);
  if (!reply.ok) throw new Error(data?.detail ?? `The backend answered with error ${reply.status}.`);
  return data;
}

// Send a file as it is. `onProgress` hears how much has left, from 0 to 100. Returns the
// answer, and `stop()` breaks the upload off.
function upload(path, file, onProgress) {
  const request = new XMLHttpRequest();
  const answer = new Promise((resolve, reject) => {
    request.open("POST", `/api${path}?filename=${encodeURIComponent(file.name)}`);
    request.timeout = 60000;
    request.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable && event.total) onProgress(Math.round((100 * event.loaded) / event.total));
    });
    request.addEventListener("load", () => {
      let data = null;
      try { data = JSON.parse(request.responseText); } catch { /* explained below */ }
      if (request.status === 201 && data) resolve(data);
      else reject(new Error(data?.detail ?? `The backend answered with error ${request.status}.`));
    });
    request.addEventListener("error", () => reject(new Error("The upload didn't get through. Check the connection and try again.")));
    request.addEventListener("timeout", () => reject(new Error("The upload took too long. Try again.")));
    request.addEventListener("abort", () => reject(new Error("The upload was stopped.")));
    request.send(file);
  });
  return { answer, stop: () => request.abort() };
}

// Workers and lines are saved the same way: new ones have no id yet.
const save = (path) => (item) =>
  item.id ? call("PUT", `${path}/${item.id}`, item) : call("POST", path, item);

export const api = {
  status: () => call("GET", "/status"),
  companies: (refresh) => call("GET", `/companies${refresh ? "?refresh=true" : ""}`),
  // The key only ever travels this way. The backend never sends one back.
  saveKey: (company, key) => call("PUT", `/companies/${company}/key`, { key }),
  removeKey: (company) => call("DELETE", `/companies/${company}/key`),
  setDefaultModel: (name) => call("PUT", "/settings", { default_model: name }),

  workers: () => call("GET", "/workers"),
  saveWorker: save("/workers"),
  deleteWorker: (id) => call("DELETE", `/workers/${id}`),

  lines: () => call("GET", "/lines"),
  saveLine: save("/lines"),
  deleteLine: (id) => call("DELETE", `/lines/${id}`),

  missingStarters: async () => (await call("GET", "/starters")).missing,
  addStarters: () => call("POST", "/starters"),

  skills: () => call("GET", "/skills"),
  skill: (id) => call("GET", `/skills/${id}`),
  uploadSkill: (file, onProgress) => upload("/skills", file, onProgress),
  saveSkill: ({ id, name, text }) => call("PUT", `/skills/${id}`, { name, text }),
  deleteSkill: (id) => call("DELETE", `/skills/${id}`),
  skillFile: (id) => `/api/skills/${id}/file`,

  attachFile: (file, onProgress) => upload("/files", file, onProgress),
  detachFile: (id) => call("DELETE", `/files/${id}`),

  downloads: () => call("GET", "/models/downloads"),
  downloadModel: (model) => call("POST", "/models/downloads", { model }),
  stopDownload: (id) => call("DELETE", `/models/downloads/${id}`),
  removeModel: (model) => call("POST", "/models/remove", { model }),

  phone: () => call("GET", "/phone"),
  phoneAccess: (on) => call("PUT", `/phone/${on ? "on" : "off"}`),
  phoneCode: () => call("POST", "/phone/code"),
  removePhone: (id) => call("DELETE", `/phone/phones/${id}`),

  chats: () => call("GET", "/chats"),
  chat: (id) => call("GET", `/chats/${encodeURIComponent(id)}`),
  // Without an id, this starts a new chat. Every one of these returns the whole chat.
  // `links` are the pages to open. `keepPage` goes on using the page from the message before.
  // `files` and `skills` are ids. `keepFiles` does the same for the files from before.
  sendMessage: (id, lineId, text, { links = [], keepPage = true, files = [], keepFiles = true, skills = [] } = {}) =>
    call("POST", id ? `/chats/${id}/messages` : "/chats",
      { line_id: lineId, text, links, keep_page: keepPage, files, keep_files: keepFiles, skills }),
  redoStep: (runId, step, action, text = "") =>
    call("POST", `/runs/${runId}/steps/${step}/redo`, { action, text }),
  chooseVersion: (id, turnId, runId) =>
    call("PUT", `/chats/${id}/turns/${turnId}/version`, { run_id: runId }),
  deleteChat: (id) => call("DELETE", `/chats/${id}`),

  runs: () => call("GET", "/runs"),
  run: (id) => call("GET", `/runs/${encodeURIComponent(id)}`),
  cancelRun: (id) => call("POST", `/runs/${id}/cancel`),
  deleteRun: (id) => call("DELETE", `/runs/${id}`),

  // Live updates for one job. Returns a function that stops listening.
  // If the connection drops, the browser reconnects and gets the whole job again.
  follow(id, { onRun, onText, onThinking, onWaiting, onLost }) {
    const source = new EventSource(`/api/runs/${id}/events`);
    source.addEventListener("run", (event) => {
      const run = JSON.parse(event.data);
      if (isFinished(run)) source.close();
      onRun(run);
    });
    source.addEventListener("text", (event) => onText(JSON.parse(event.data)));
    source.addEventListener("thinking", (event) => onThinking(JSON.parse(event.data)));
    source.addEventListener("waiting", (event) => onWaiting(JSON.parse(event.data)));
    source.addEventListener("error", () => onLost());
    return () => source.close();
  },
};

export const isFinished = (run) => ["done", "failed", "cancelled"].includes(run.status);
