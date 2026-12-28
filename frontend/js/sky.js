// The sky behind the page: stars that twinkle by night, clouds and far birds by day.
//
// It is drawn a few times a second and not sixty, only where something changed at night, and not
// at all while the page is hidden, while an answer is being written, or for people who asked
// their device for less motion. Those see the same sky standing still.

import { $, calm } from "./dom.js";

const canvas = $("sky");
const pen = canvas.getContext("2d");
const root = document.documentElement;
const between = (low, high) => low + Math.random() * (high - low);

let width = 0;
let height = 0;
let sky = null; // {start(), step(seconds), pause: seconds until the next step}
let timer = 0;
let last = 0;

// ---- Night ----

function night() {
  const colors = ["#ffffff", "#ffffff", "#dfe4ff", "#f7eecf"];
  const count = Math.min(120, Math.round((width * height) / 7000));
  const stars = Array.from({ length: count }, () => {
    const big = Math.random() < 0.12;
    return {
      x: between(0, width),
      y: height * Math.random() ** 1.7, // more of them high up, fewer near the message box
      size: big ? between(1.2, 1.7) : between(0.5, 1.1),
      light: big ? between(0.6, 0.9) : between(0.28, 0.65),
      color: colors[Math.floor(between(0, colors.length))],
      big,
      wait: between(0.5, 14),
      time: 0, // how long it has been twinkling
      lasts: between(1.4, 3),
      twinkles: big || Math.random() < 0.45,
    };
  });

  function star({ x, y, size, light, color, big }, shine) {
    pen.fillStyle = color;
    pen.globalAlpha = Math.min(1, light + shine * 0.45);
    pen.beginPath();
    pen.arc(x, y, size + shine * 0.35, 0, 7);
    pen.fill();
    if (big && shine > 0.05) { // a small, soft cross of light
      const reach = 2.5 + shine * 4.5;
      pen.globalAlpha = shine * 0.4;
      pen.fillRect(x - reach, y - 0.3, reach * 2, 0.6);
      pen.fillRect(x - 0.3, y - reach, 0.6, reach * 2);
    }
    pen.globalAlpha = 1;
  }

  return {
    start() { stars.forEach((one) => star(one, 0)); },
    step(seconds) {
      let shining = false;
      for (const one of stars) {
        if (!one.twinkles) continue;
        one.wait -= seconds;
        if (one.wait > 0) continue;
        one.time += seconds;
        const done = one.time >= one.lasts;
        pen.clearRect(one.x - 9, one.y - 9, 18, 18);
        star(one, done ? 0 : Math.sin((one.time / one.lasts) * Math.PI) ** 2);
        if (done) Object.assign(one, { wait: between(4, 16), time: 0, lasts: between(1.4, 3) });
        else shining = true;
      }
      return shining ? 0.08 : 0.25;
    },
  };
}

// ---- Day ----

// A cloud is many faint, soft puffs along a flat base, drawn once and then only moved.
function cloud(size) {
  const picture = document.createElement("canvas");
  picture.width = Math.round(size * 1.3);
  picture.height = Math.round(size * 0.5);
  const brush = picture.getContext("2d");
  for (let i = 0; i < 46; i += 1) {
    const along = (Math.random() + Math.random() + Math.random()) / 3; // thicker in the middle
    const lift = 1 - Math.abs(along - 0.5) * 2;
    const radius = size * between(0.05, 0.09) * (0.7 + lift);
    const x = along * picture.width * 0.84 + picture.width * 0.08;
    const y = picture.height * 0.72 - Math.random() * lift * picture.height * 0.42;
    const puff = brush.createRadialGradient(x, y, 0, x, y, radius);
    puff.addColorStop(0, "rgb(255 255 255 / 0.34)");
    puff.addColorStop(0.55, "rgb(255 255 255 / 0.16)");
    puff.addColorStop(1, "rgb(255 255 255 / 0)");
    brush.fillStyle = puff;
    brush.fillRect(x - radius, y - radius, radius * 2, radius * 2);
  }
  return picture;
}

function day() {
  const count = Math.max(4, Math.min(8, Math.round(width / 210)));
  const clouds = Array.from({ length: count }, (_, i) => {
    const high = i % 2 === 0;
    const size = high ? between(170, 230) : between(200, 340);
    return {
      picture: cloud(size), x: ((i + Math.random()) / count) * (width + 300) - 150,
      // A strip of clear sky stays between the high and the low ones, for the birds.
      y: high ? between(-10, 20) : Math.max(height * 0.3, 195) + height * 0.25 * ((i * 0.37) % 1), speed: size / 75, // the big ones seem nearer
    };
  });
  let birds = [];
  let rest = 1.5; // seconds until the next few birds

  function flock() {
    const right = Math.random() < 0.5;
    const y = Math.max(height * 0.24, 160);
    const speed = between(13, 19) * (right ? 1 : -1);
    birds = Array.from({ length: Math.floor(between(3, 6)) }, (_, i) => ({
      x: (right ? -20 : width + 20) - Math.sign(speed) * (i * between(13, 21)),
      y: y + (i % 2 ? 1 : -1) * i * between(3, 6),
      span: between(3.4, 5), speed, beat: between(0, 6), pace: between(5, 6.5), glide: between(0, 3),
    }));
  }

  function bird({ x, y, span, beat, glide }) {
    const wings = glide < 1.6 ? 0.35 : Math.sin(beat); // a few beats, and then a glide
    pen.beginPath();
    pen.moveTo(x - span, y - wings * span * 0.55);
    pen.quadraticCurveTo(x - span * 0.45, y - span * 0.35, x, y);
    pen.quadraticCurveTo(x + span * 0.45, y - span * 0.35, x + span, y - wings * span * 0.55);
    pen.stroke();
  }

  function draw() {
    pen.clearRect(0, 0, width, height);
    for (const one of clouds) pen.drawImage(one.picture, one.x, one.y);
    pen.strokeStyle = "#4d6170";
    pen.lineWidth = 0.9;
    pen.lineCap = "round";
    pen.globalAlpha = 0.6;
    birds.forEach(bird);
    pen.globalAlpha = 1;
  }

  return {
    start() {
      if (calm()) { flock(); birds.forEach((one, i) => { one.x = width * 0.62 + i * 17; }); }
      draw();
    },
    step(seconds) {
      for (const one of clouds) {
        one.x += one.speed * seconds;
        if (one.x > width + 20) one.x = -one.picture.width - 20;
      }
      for (const one of birds) {
        one.x += one.speed * seconds;
        one.y += Math.sin(one.beat / 5) * seconds * 1.5;
        one.beat += one.pace * seconds;
        one.glide = (one.glide + seconds) % 4;
      }
      if (birds.length && birds.every(({ x, speed }) => (speed > 0 ? x > width + 30 : x < -30))) {
        birds = [];
        rest = between(8, 20);
      }
      if (!birds.length && (rest -= seconds) < 0) flock();
      draw();
      return birds.length ? 0.05 : 0.1;
    },
  };
}

// ---- Running it ----

const resting = () => document.hidden || calm() || "busy" in root.dataset;

function step() {
  timer = 0;
  if (resting()) return;
  const now = performance.now();
  const pause = sky.step(Math.min((now - last) / 1000, 0.5));
  last = now;
  timer = setTimeout(() => requestAnimationFrame(step), pause * 1000);
}

function go() {
  if (timer || !sky || resting()) return;
  last = performance.now();
  timer = setTimeout(() => requestAnimationFrame(step), 80);
}

function build() {
  const box = canvas.getBoundingClientRect();
  if (!box.width || !box.height) return;
  // A keyboard that opens makes the page lower. The sky stays as it is then.
  if (sky && box.width === width && box.height <= height && build.theme === root.dataset.theme) return;
  build.theme = root.dataset.theme;
  width = box.width;
  height = box.height;
  const sharp = Math.min(devicePixelRatio || 1, build.theme === "dark" ? 2 : 1.5);
  canvas.width = Math.round(width * sharp);
  canvas.height = Math.round(height * sharp);
  pen.setTransform(sharp, 0, 0, sharp, 0, 0);
  sky = build.theme === "dark" ? night() : day();
  sky.start();
  go();
}

export function setUpSky() {
  build();
  let settle = 0;
  addEventListener("resize", () => { clearTimeout(settle); settle = setTimeout(build, 200); });
  document.addEventListener("visibilitychange", go);
  new MutationObserver(() => { build(); go(); })
    .observe(root, { attributes: true, attributeFilter: ["data-theme", "data-busy"] });
  matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", () => { sky = null; build(); });
}
