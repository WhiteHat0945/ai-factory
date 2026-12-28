// Decides how each part of an answer is shown, and keeps it in step while the answer grows.
//
// An answer is Markdown. It is cut into blocks (markdown.js), and each kind of block has a
// component: { draw(block), update(element, block) }. To show something new, write a component
// and add it to `components`. What nobody knows is shown as ordinary text.
//
// The backend says what sort of message was asked (the run's `kind`), so a draft is recognised
// by that and by its marks, not by guessing from its words.

import { calm } from "./dom.js";
import { CodeBlock } from "./code-block.js";
import { blocksOf, components, draw } from "./markdown.js";
import { TableRenderer } from "./table.js";
import { DocumentArtifact, EmailArtifact, takeApart, WritingArtifact } from "./writing.js";

Object.assign(components, {
  code: CodeBlock, table: TableRenderer, writing: WritingArtifact, email: EmailArtifact, document: DocumentArtifact,
});

const WRITTEN = ["email", "write"];
const SHORT = 160; // a shorter reply to "write me..." is more likely a question back
const FENCES = { email: "email", mail: "email", draft: "writing", letter: "writing", message: "writing", markdown: "document", md: "document" };

const fromFence = (block, kind) => {
  if (kind === "document") return { kind, text: block.text };
  const { subject, text } = takeApart(block.text, kind);
  return { kind: subject ? "email" : kind, subject, text };
};

export function partsOf(text, asked, typing = false) {
  const blocks = blocksOf(text).map((block) => {
    const kind = block.kind === "code" && (FENCES[block.language.toLowerCase()]
      ?? (WRITTEN.includes(asked) && ["", "text", "plaintext"].includes(block.language.toLowerCase()) ? "writing" : null));
    return kind ? fromFence(block, kind) : block;
  });
  if (!WRITTEN.includes(asked) || blocks.some((block) => ["code", "writing", "email", "document"].includes(block.kind))) return blocks;
  const { before, after, ...piece } = takeApart(text, asked);
  if (!piece.text || (!typing && !piece.subject && piece.text.length < SHORT && piece.text.split("\n").length < 4)) return blocks;
  const headings = blocks.filter((block) => block.kind === "heading").length;
  return [...blocksOf(before), headings > 1 && !piece.subject ? { kind: "document", text: piece.text } : piece, ...blocksOf(after)];
}

// The place for one answer. Text often arrives in lumps, so it is let out over a few frames, and
// all of it is out within a fifth of a second.
export function answerBox(box) {
  let shown = "";
  let queue = "";
  let frame = 0;
  let asked = "";
  let writing = false;
  let drawn = []; // the blocks on the page

  function show(text) {
    shown = text;
    const blocks = partsOf(text, asked, writing);
    const marks = blocks.map((block) => JSON.stringify(block));
    let same = 0;
    while (same < marks.length && marks[same] === drawn[same]?.mark) same += 1;
    // The block that is growing keeps its place on the page when its component can do that.
    const old = drawn[same];
    if (old && blocks[same] && old.kind === blocks[same].kind && components[old.kind]?.update) {
      components[old.kind].update(box.children[same], blocks[same]);
      same += 1;
    }
    while (box.childNodes.length > same) box.lastChild.remove();
    box.append(...blocks.slice(same).map(draw));
    drawn = blocks.map((block, index) => ({ kind: block.kind, mark: marks[index] }));
  }
  function next() {
    let count = Math.ceil(queue.length / 6);
    if (/[\uD800-\uDBFF]/.test(queue[count - 1])) count += 1; // never half an emoji
    const part = queue.slice(0, count);
    queue = queue.slice(count);
    frame = queue ? requestAnimationFrame(next) : 0; // before drawing, so a failure can't stop the rest
    show(shown + part);
  }
  return {
    add(text) {
      box.classList.add("typing");
      writing = true;
      queue += text;
      if (calm() || document.hidden) {
        const all = queue;
        queue = "";
        show(shown + all);
      } else frame ||= requestAnimationFrame(next);
    },
    // Show exactly this text, now. `kind` is what sort of message was asked.
    set(text, typing = false, kind = "") {
      cancelAnimationFrame(frame);
      frame = 0;
      queue = "";
      const other = kind !== asked || typing !== writing;
      asked = kind;
      writing = typing;
      if (drawn.length !== box.childNodes.length) { box.replaceChildren(); drawn = []; }
      if (shown !== text || other || !drawn.length) show(text);
      box.classList.toggle("typing", typing);
    },
    // Someone else put something in the box, so draw it anew next time.
    forget() { drawn = []; shown = ""; },
  };
}
