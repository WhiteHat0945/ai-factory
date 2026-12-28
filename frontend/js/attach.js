// Files for the next message: picking, checking, sending and showing them.

import { api } from "./api.js";
import { copyTemplate } from "./dom.js";
import { companyOf, state } from "./state.js";

export const MOST_FILES = 4;
const TEXTS = /\.(txt|md|markdown|csv|tsv|jsonl?|ya?ml|toml|ini|cfg|conf|log|xml|html?|css|m?js|[jt]sx?|py|java|kts?|c|h|cpp|hpp|cs|go|rs|rb|php|swift|sh|bat|ps1|sql|r|lua|dart|gradle|properties|srt|vtt|tex|rst)$/i;
const PICTURE = /^image\//;
const kinds = { pdf: "PDF", docx: "Word", md: "Markdown", txt: "Text", csv: "Table", json: "JSON" };

export const isPicture = (item) => item.kind === "picture";

// "PDF, 12 pages", for a file on its card.
export function aboutFile(item) {
  const kind = kinds[item.type] ?? (item.type ?? "").toUpperCase();
  if (item.pages) return `${kind}, ${item.pages} ${item.pages === 1 ? "page" : "pages"}`;
  return item.words ? `${kind}, ${new Intl.NumberFormat().format(item.words)} words` : kind;
}

// Refused here first, before anything is sent. The backend looks at the contents and decides.
function problemWith(file) {
  const picture = PICTURE.test(file.type);
  const document = /\.(pdf|docx)$/i.test(file.name) || file.type === "application/pdf";
  if (!picture && !document && !TEXTS.test(file.name) && !file.type.startsWith("text/")) {
    return `${file.name} can't be used. Pictures, PDFs, Word files (.docx) and text files can.`;
  }
  if (!file.size) return `${file.name} is empty.`;
  const most = picture ? 40 : document ? 10 : 1;
  return file.size > most * 1e6 ? `${file.name} is too big. The limit is ${most} MB.` : null;
}

// A photo from a phone has far more dots than a model looks at. Fewer dots are read much sooner,
// and drawing it again also leaves out where the photo was taken.
async function smaller(file) {
  let picture;
  try {
    picture = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new Error("This picture can't be opened here. Save it as JPEG or PNG, and try that.");
  }
  const most = companyOf(state.ai.default_model) ? 1568 : state.device === "phone" ? 768 : 1024;
  const scale = Math.min(1, most / Math.max(picture.width, picture.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(picture.width * scale));
  canvas.height = Math.max(1, Math.round(picture.height * scale));
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#fff"; // behind see-through parts
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.imageSmoothingQuality = "high";
  pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
  picture.close();
  const blob = await new Promise((done) => { canvas.toBlob(done, "image/jpeg", 0.88); });
  if (!blob) throw new Error("This picture couldn't be made ready. Try another one.");
  return new File([blob], `${file.name.replace(/\.\w+$/, "") || "Picture"}.jpg`, { type: "image/jpeg" });
}

// Take a file in. `item` changes as it goes: {name, kind, percent, id}. Throws when it can't be used.
export function takeIn(file, onChange) {
  const problem = problemWith(file);
  if (problem) throw new Error(problem);
  const item = { name: file.name, kind: PICTURE.test(file.type) ? "picture" : "document", percent: 0, id: null };
  item.type = file.name.split(".").at(-1).toLowerCase();
  if (isPicture(item)) item.preview = URL.createObjectURL(file);
  let gone = false;
  item.release = () => { if (item.preview) URL.revokeObjectURL(item.preview); }; // once it isn't shown any more
  item.stop = () => { gone = true; item.release(); };
  item.ready = (async () => {
    const send = isPicture(item) ? await smaller(file) : file;
    if (gone) return;
    const { answer, stop } = api.attachFile(send, (percent) => { item.percent = percent; onChange(); });
    const free = item.stop;
    item.stop = () => { free(); stop(); };
    const saved = await answer;
    if (gone) return void api.detachFile(saved.id).catch(() => {}); // taken off meanwhile
    Object.assign(item, saved, { stop: () => { free(); api.detachFile(saved.id).catch(() => {}); } });
    onChange();
  })();
  return item;
}

// A file as a small card: a picture as itself, and anything else with its name and kind.
export function fileCard(item, onRemove) {
  const { element, part } = copyTemplate("file-card-template");
  const picture = isPicture(item);
  element.dataset.kind = picture ? "picture" : "document";
  part("picture").hidden = !picture;
  part("words").hidden = picture;
  part("icon").toggleAttribute("hidden", picture);
  if (picture) {
    part("picture").src = item.preview ?? api.pictureOf(item.id);
    part("picture").alt = item.name;
  }
  part("name").textContent = item.name;
  const loading = onRemove && !item.id;
  part("about").textContent = !loading ? aboutFile(item) : item.percent < 100 ? `Adding, ${item.percent}%` : "Reading it";
  part("bar").hidden = !loading;
  if (loading) {
    part("bar").setAttribute("aria-label", `Adding ${item.name}`);
    if (item.percent < 100) part("bar").value = item.percent;
    else part("bar").removeAttribute("value");
  }
  part("remove").hidden = !onRemove;
  if (onRemove) {
    part("remove").setAttribute("aria-label", `Take out ${item.name}`);
    part("remove").addEventListener("click", onRemove);
  }
  return element;
}
