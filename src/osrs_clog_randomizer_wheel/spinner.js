// Draws the wheel or the reel. Python has already picked the winner: this file
// only animates to it, then reports the spin's id so the result can be shown.

const SPIN_MS = 4500;
const REDUCED_MOTION_MS = 300;
const TICK_GAP_MS = 45; // At full speed, slices go by faster than ticks can.
const EASING = "cubic-bezier(0.12, 0.75, 0.12, 1)";
const SVG = "http://www.w3.org/2000/svg";

const WHEEL_TURNS = 6;
const SLICE_COLORS = ["#6e5a3c", "#4c5a38", "#7a3b2a", "#39536a"];
const BLANK_SLICES = 12;
const HUB_RADIUS = 12;
const ICON_WIDTH = 16;
const ICON_RADIUS = 83; // How far from the center the icons sit.
const ICON_RATIO = 32 / 36; // Every item icon is 36 by 32 pixels.

// Keep in step with .card in spinner.css.
const CARD_WIDTH = 160;
const CARD_STEP = 168;
const CARDS_EACH_SIDE = 4;

const instances = new WeakMap();

export default function ({ data, parentElement, setTriggerValue }) {
  const stage = parentElement.querySelector(".stage");
  if (!instances.has(parentElement)) instances.set(parentElement, listen({}));
  const state = instances.get(parentElement);
  state.report = (id) => setTriggerValue("landed", id);
  state.sound = data.sound;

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
    document.removeEventListener("click", state.onClick, true);
    instances.delete(parentElement);
  };
}

function listen(state) {
  state.onClick = ({ target }) => {
    if (!state.sound) return;
    wakeAudio();
    if (target.closest?.(".st-key-remove")) play("remove");
  };
  document.addEventListener("click", state.onClick, true);
  return state;
}

function stop(state) {
  clearTimeout(state.timer);
  cancelAnimationFrame(state.frame);
  if (state.animation) state.animation.cancel();
  state.timer = state.animation = null;
}

// Moves the element between two positions, which are numbers: `transform` turns one
// into CSS, and `under` says which slice or card is at the pointer there.
function animate(state, element, { from, to, transform, under }, spin, markWinner) {
  element.style.transform = transform(to);
  if (spin.landed) {
    markWinner();
    return;
  }
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const duration = reduced ? REDUCED_MOTION_MS : SPIN_MS;
  state.animation = element.animate(
    [{ transform: transform(from) }, { transform: transform(to) }],
    { duration, easing: EASING },
  );
  if (state.sound) play("start");
  tickAlong(state, (progress) => under(from + (to - from) * progress));
  // A timer, not animation.finished, because that never fires in a hidden tab.
  state.timer = setTimeout(() => {
    state.timer = null;
    markWinner();
    if (state.sound) play("land");
    state.report(spin.id);
  }, duration + 50);
}

// Tick whenever something new reaches the pointer.
function tickAlong(state, underAt) {
  let last = underAt(0);
  let ticked = 0;
  const check = (now) => {
    const { progress } = state.animation.effect.getComputedTiming();
    if (progress === null) return; // It has stopped.
    const current = underAt(progress);
    if (current !== last && now - ticked >= TICK_GAP_MS) {
      if (state.sound) play("tick");
      ticked = now;
    }
    last = current;
    state.frame = requestAnimationFrame(check);
  };
  state.frame = requestAnimationFrame(check);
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
  if (!options.length) options = Array(BLANK_SLICES).fill({ name: "", weight: 1 });
  const total = options.reduce((sum, option) => sum + option.weight, 0);
  const wheel = makeSvg("svg", { viewBox: "-100 -100 200 200", class: "wheel" });
  const frame = make("div", "wheel-frame");
  frame.append(wheel, make("div", "pointer"));
  stage.replaceChildren(frame);

  let start = 0;
  const slices = options.map((option, index) => {
    const sweep = (option.weight / total) * 360;
    const slice = drawSlice(wheel, option, start, sweep, sliceColor(index, options.length));
    start += sweep;
    return { ...slice, start: start - sweep, sweep };
  });
  wheel.append(
    makeSvg("circle", { r: 98, class: "wheel-rim" }),
    makeSvg("circle", { r: 97.6, class: "wheel-trim" }),
    makeSvg("circle", { r: HUB_RADIUS, class: "wheel-hub" }),
    makeSvg("circle", { r: HUB_RADIUS - 3, class: "wheel-trim" }),
  );
  const fitAll = () => slices.forEach(fitText);
  fitAll();
  // The first time, the font may still be loading, and it changes every width.
  document.fonts.load(`16px ${getComputedStyle(wheel).fontFamily}`).then(fitAll, () => {});

  if (!spin) {
    state.position = 0;
    return;
  }
  const winner = slices[spin.index];
  const from = state.position || 0;
  const target = -(winner.start + winner.sweep * spin.offset);
  const to = from + WHEEL_TURNS * 360 + ((((target - from) % 360) + 360) % 360);
  state.position = to % 360;
  const transform = (degrees) => `rotate(${degrees}deg)`;
  const under = (degrees) => {
    const turn = Math.floor(-degrees / 360);
    const angle = -degrees - turn * 360;
    return turn * slices.length + slices.findLastIndex((slice) => slice.start <= angle);
  };
  animate(state, wheel, { from, to, transform, under }, spin, () => {
    wheel.classList.add("landed");
    winner.group.classList.add("won");
  });
}

function sliceColor(index, count) {
  // The last slice touches the first one, so they must not share a colour.
  const clashes = index > 0 && index === count - 1 && index % SLICE_COLORS.length === 0;
  return SLICE_COLORS[clashes ? 2 : index % SLICE_COLORS.length];
}

function drawSlice(wheel, { name, icon }, start, sweep, fill) {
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
  const middle = start + sweep / 2;
  // The icon sits by the rim, if the slice is wide enough for it.
  const room = 2 * ICON_RADIUS * Math.sin((Math.min(sweep, 180) / 2) * (Math.PI / 180));
  const width = Math.min(ICON_WIDTH, room * 0.75);
  const hasIcon = Boolean(icon) && width >= ICON_WIDTH / 2;
  if (hasIcon) {
    const height = width * ICON_RATIO;
    group.append(
      makeSvg("image", {
        href: icon,
        x: -width / 2,
        y: -ICON_RADIUS - height / 2,
        width,
        height,
        transform: `rotate(${middle})`,
      }),
    );
  }
  // Labels run from the hub out to the icon or rim. Thin slices get smaller text.
  const end = hasIcon ? 72 : 92;
  const size = Math.min(8, Math.max(3.2, sweep * 0.62));
  const text = makeSvg("text", {
    x: end,
    "text-anchor": "end",
    "dominant-baseline": "central",
    transform: `rotate(${middle - 90})`,
  });
  group.append(text);
  wheel.append(group);
  return { group, text, name, size, maxLength: end - HUB_RADIUS - 3 };
}

function pointAt(degrees) {
  const radians = ((degrees - 90) * Math.PI) / 180;
  return [98 * Math.cos(radians), 98 * Math.sin(radians)];
}

// Shrink a long label first, and only then cut it short.
function fitText({ text, name, size, maxLength }) {
  text.textContent = name;
  text.setAttribute("font-size", size);
  const length = text.getComputedTextLength();
  if (length > maxLength) {
    text.setAttribute("font-size", size * Math.max(0.6, maxLength / length));
  }
  const characters = [...name];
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
  const reel = make("div", cards.some((card) => card.icon) ? "reel with-icons" : "reel");
  const track = make("div", "track");
  const elements = cards.map((card) => {
    const element = make("div", "card");
    if (card.icon) {
      const image = make("img", "card-icon");
      image.src = card.icon;
      image.alt = "";
      element.append(image);
    }
    element.append(make("div", "card-name", card.name), make("div", "card-detail", card.detail));
    return element;
  });
  track.append(...elements);
  reel.append(track, make("div", "pointer"), make("div", "pointer up"));
  stage.replaceChildren(reel);

  const at = (index, offset) => index * CARD_STEP + offset * CARD_WIDTH;
  const transform = (pixels) => `translateX(${-pixels}px)`;
  const under = (pixels) => Math.floor(pixels / CARD_STEP);
  if (!spin) {
    state.position = null;
    track.style.transform = transform(at(CARDS_EACH_SIDE, 0.5));
    return;
  }
  const index = resting.cards.length + spin.index;
  state.position = {
    cards: cards.slice(index - CARDS_EACH_SIDE, index + CARDS_EACH_SIDE + 1),
    offset: spin.offset,
  };
  const from = at(CARDS_EACH_SIDE, resting.offset);
  const to = at(index, spin.offset);
  animate(state, track, { from, to, transform, under }, spin, () => {
    reel.classList.add("landed");
    elements[index].classList.add("won");
  });
}
