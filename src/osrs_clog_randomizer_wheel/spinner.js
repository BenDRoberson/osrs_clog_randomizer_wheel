// Draws the wheel or the reel. Python has already picked the winner: this file
// only animates to it, then reports the spin's id so the result can be shown.

const SPIN_MS = 4500;
const REDUCED_MOTION_MS = 300;
const EASING = "cubic-bezier(0.12, 0.75, 0.12, 1)";
const SVG = "http://www.w3.org/2000/svg";

const WHEEL_TURNS = 6;
const SLICE_COLORS = ["#7a2e1f", "#2f5d3a", "#2b4c7e", "#80590f", "#5b3a73", "#1c6363"];

// Keep in step with .card in spinner.css.
const CARD_WIDTH = 160;
const CARD_STEP = 168;
const CARDS_EACH_SIDE = 4;

const instances = new WeakMap();

export default function ({ data, parentElement, setTriggerValue }) {
  const stage = parentElement.querySelector(".stage");
  if (!instances.has(parentElement)) instances.set(parentElement, {});
  const state = instances.get(parentElement);
  state.report = (id) => setTriggerValue("landed", id);

  // Streamlit calls this on every rerun, so do nothing unless something changed.
  const { kind, options, label, spin } = data;
  const board = JSON.stringify([kind, options]);
  const spinId = spin ? spin.id : null;
  if (board !== state.board || spinId !== state.spinId) {
    stop(state);
    if (kind !== state.kind) state.position = null;
    Object.assign(state, { board, kind, spinId });
    stage.setAttribute("aria-label", label);
    const show = kind === "wheel" ? showWheel : showReel;
    show(stage, state, options, spin);
  }

  return () => {
    stop(state);
    instances.delete(parentElement);
  };
}

function stop(state) {
  clearTimeout(state.timer);
  if (state.animation) state.animation.cancel();
  state.timer = state.animation = null;
}

function animate(state, element, from, to, spin, markWinner) {
  element.style.transform = to;
  if (spin.landed) {
    markWinner();
    return;
  }
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const duration = reduced ? REDUCED_MOTION_MS : SPIN_MS;
  state.animation = element.animate([{ transform: from }, { transform: to }], {
    duration,
    easing: EASING,
  });
  // A timer, not animation.finished, because that never fires in a hidden tab.
  state.timer = setTimeout(() => {
    state.timer = null;
    markWinner();
    state.report(spin.id);
  }, duration + 50);
}

function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function makeSvg(tag, attributes) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) {
    element.setAttribute(name, value);
  }
  return element;
}

// ---- Wheel ----

function showWheel(stage, state, options, spin) {
  const total = options.reduce((sum, option) => sum + option.weight, 0);
  const wheel = makeSvg("svg", { viewBox: "-100 -100 200 200", class: "wheel" });
  const frame = make("div", "wheel-frame");
  frame.append(wheel, make("div", "wheel-pointer"));
  stage.replaceChildren(frame);

  let start = 0;
  const slices = options.map((option, index) => {
    const sweep = (option.weight / total) * 360;
    const slice = drawSlice(wheel, option.name, start, sweep, sliceColor(index, options.length));
    start += sweep;
    return { ...slice, start: start - sweep, sweep };
  });
  wheel.append(makeSvg("circle", { r: 98.5, class: "wheel-rim" }));
  wheel.append(makeSvg("circle", { r: 9, class: "wheel-hub" }));
  slices.forEach(({ text }) => fitText(text, 80));

  if (!spin) {
    state.position = 0;
    return;
  }
  const winner = slices[spin.index];
  const from = state.position || 0;
  const target = -(winner.start + winner.sweep * spin.offset);
  const to = from + WHEEL_TURNS * 360 + ((((target - from) % 360) + 360) % 360);
  state.position = to % 360;
  animate(state, wheel, `rotate(${from}deg)`, `rotate(${to}deg)`, spin, () => {
    wheel.classList.add("landed");
    winner.group.classList.add("won");
  });
}

function sliceColor(index, count) {
  // The last slice touches the first one, so they must not share a colour.
  const clashes = index > 0 && index === count - 1 && index % SLICE_COLORS.length === 0;
  return SLICE_COLORS[clashes ? 2 : index % SLICE_COLORS.length];
}

function drawSlice(wheel, name, start, sweep, fill) {
  const group = makeSvg("g", { class: "slice" });
  if (sweep >= 359.99) {
    group.append(makeSvg("circle", { r: 98, fill }));
  } else {
    const [x1, y1] = pointAt(start);
    const [x2, y2] = pointAt(start + sweep);
    const large = sweep > 180 ? 1 : 0;
    const d = `M0 0 L${x1} ${y1} A98 98 0 ${large} 1 ${x2} ${y2} Z`;
    group.append(makeSvg("path", { d, fill }));
  }
  // Labels run from the hub out to the rim. Thin slices get smaller text.
  const size = Math.min(8, Math.max(3.2, sweep * 0.62));
  const text = makeSvg("text", {
    x: 93,
    "text-anchor": "end",
    "dominant-baseline": "central",
    "font-size": size,
    transform: `rotate(${start + sweep / 2 - 90})`,
  });
  text.textContent = name;
  group.append(text);
  wheel.append(group);
  return { group, text };
}

function pointAt(degrees) {
  const radians = ((degrees - 90) * Math.PI) / 180;
  return [98 * Math.cos(radians), 98 * Math.sin(radians)];
}

// Shrink a long label a little first, and only then cut it short.
function fitText(text, maxLength) {
  const length = text.getComputedTextLength();
  if (length > maxLength) {
    const size = Number(text.getAttribute("font-size"));
    text.setAttribute("font-size", size * Math.max(0.75, maxLength / length));
  }
  const characters = [...text.textContent];
  while (characters.length > 1 && text.getComputedTextLength() > maxLength) {
    characters.pop();
    text.textContent = `${characters.join("").trimEnd()}…`;
  }
}

// ---- Reel ----

function showReel(stage, state, options, spin) {
  // A new spin starts from the cards already on screen, so nothing jumps.
  const resting = state.position || { cards: options, offset: 0.5 };
  const cards = spin ? [...resting.cards, ...spin.strip] : options;
  const reel = make("div", "reel");
  const track = make("div", "track");
  const elements = cards.map((card) => {
    const element = make("div", "card");
    element.append(make("div", "card-name", card.name), make("div", "card-detail", card.detail));
    return element;
  });
  track.append(...elements);
  reel.append(track, make("div", "reel-pointer"));
  stage.replaceChildren(reel);

  const at = (index, offset) => `translateX(${-(index * CARD_STEP + offset * CARD_WIDTH)}px)`;
  if (!spin) {
    state.position = null;
    track.style.transform = at(CARDS_EACH_SIDE, 0.5);
    return;
  }
  const index = resting.cards.length + spin.index;
  state.position = {
    cards: cards.slice(index - CARDS_EACH_SIDE, index + CARDS_EACH_SIDE + 1),
    offset: spin.offset,
  };
  const from = at(CARDS_EACH_SIDE, resting.offset);
  animate(state, track, from, at(index, spin.offset), spin, () => {
    reel.classList.add("landed");
    elements[index].classList.add("won");
  });
}
