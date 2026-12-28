// WritingArtifact and EmailArtifact: text that is ready to use, in a card of its own, apart from
// what the AI says about it. It can be edited in place before copying. An edit stays on the page
// and doesn't change the chat.

import { copyTemplate, copyText } from "./dom.js";
import { blocksOf, draw } from "./markdown.js";

const SUBJECT = /^[\s*_#>-]*(?:subject(?: line)?|paksa|asunto|objet|betreff|oggetto|assunto)[\s*_]*:[\s*_]*(.*?)[\s*_]*$/i;
const BODY = /^[\s*_#]*(?:body|message|email body)[\s*_]*:?[\s*_]*$/i;
const BEFORE = /^(?:(?:sure|certainly|of course|absolutely|okay|ok|great)\b[^\n]*|(?:here(?:'s| is| are)|below is|narito|ito)\b[^\n]*:)$/i;
const AFTER = /^(?:let me know|feel free|would you like|do you want|if you(?:'d| would) like|i can also|\*{0,2}(?:note|tips?)\b)/i;

// The words without Markdown's signs, for a mail or a message that doesn't know them.
export const plain = (text) => text
  .replace(/^ {0,3}#{1,6}\s+/gm, "").replace(/\*\*(?=\S)([\s\S]*?\S)\*\*/g, "$1").replace(/(?<![\w_])__(?=\S)([\s\S]*?\S)__(?!\w)/g, "$1")
  .replace(/(?<![\w*])\*(?=[^\s*])([^*\n]*?[^\s*])\*(?![\w*])/g, "$1").trim();

// Take an answer apart: what is said before, the text itself, and what is said after it.
export function takeApart(text, kind) {
  const parts = text.trim().split(/\n{2,}/);
  const before = [];
  const after = [];
  while (parts.length > 1 && (BEFORE.test(parts[0].trim()) || /^-{3,}$/.test(parts[0].trim()))) before.push(parts.shift());
  while (parts.length > 1 && (AFTER.test(parts.at(-1).trim()) || /^-{3,}$/.test(parts.at(-1).trim()))) after.unshift(parts.pop());
  const rows = parts.join("\n\n").split("\n");
  const at = rows.slice(0, 6).findIndex((row) => SUBJECT.test(row));
  let subject = "";
  if (at >= 0) {
    subject = rows[at].match(SUBJECT)[1];
    rows.splice(at, 1);
    if (rows.find((row) => row.trim()) && BODY.test(rows.find((row) => row.trim()))) rows.splice(rows.findIndex((row) => row.trim()), 1);
  }
  const spoken = (list) => list.filter((part) => !/^-{3,}$/.test(part.trim())).join("\n\n");
  return { before: spoken(before), kind: subject || kind === "email" ? "email" : "writing", subject, text: rows.join("\n").trim(), after: spoken(after) };
}

function make(label) {
  return {
    draw(block) {
      const { element, part } = copyTemplate("writing-template");
      part("label").textContent = label;
      part("copy-subject").addEventListener("click", (event) => copyText(event.currentTarget, part("subject").textContent));
      part("copy").addEventListener("click", (event) => copyText(event.currentTarget, element.edited ?? plain(element.block.text)));
      part("edit").addEventListener("click", () => {
        const editing = part("field").hidden;
        if (editing) {
          part("field").value = element.edited ?? plain(element.block.text);
        } else {
          element.edited = part("field").value;
          part("body").replaceChildren(...blocksOf(element.edited).map(draw));
          part("changed").hidden = element.edited === plain(element.block.text);
        }
        part("field").hidden = !editing;
        part("body").hidden = editing;
        part("edit").textContent = editing ? "Done" : "Edit";
        if (editing) part("field").focus();
      });
      this.update(element, block);
      return element;
    },
    update(element, block) {
      element.block = block;
      const find = (name) => element.querySelector(`[data-${name}]`);
      find("subject-row").hidden = !block.subject;
      find("subject").textContent = plain(block.subject ?? "");
      if (element.edited === undefined) find("body").replaceChildren(...blocksOf(block.text).map(draw));
    },
  };
}
export const WritingArtifact = make("Draft");
export const EmailArtifact = make("Email");

// A longer text with headings, or one the AI marked as Markdown: shown as a page, copied as Markdown.
export const DocumentArtifact = {
  draw(block) {
    const { element, part } = copyTemplate("document-template");
    part("copy").addEventListener("click", (event) => copyText(event.currentTarget, element.block.text));
    this.update(element, block);
    return element;
  },
  update(element, block) {
    element.block = block;
    element.querySelector("[data-body]").replaceChildren(...blocksOf(block.text).map(draw));
  },
};
