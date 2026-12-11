const $ = (id) => document.getElementById(id);
const KEY = "dinner-at-seven";
const DAY = 1440;
let offset = 0; // 연습할 때 시계를 앞으로 보낸 분
let data = null;
let cook = null; // { done: {요리: [번호]}, told }
let timer = null;
let voice = false;
let asked = 0;

function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  n.append(...kids.filter((x) => x !== null && x !== undefined && x !== false));
  return n;
}
const toMin = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
const hm = (m) => `${String(Math.floor((((m % DAY) + DAY) % DAY) / 60)).padStart(2, "0")}:${String((((m % DAY) + DAY) % DAY) % 60).padStart(2, "0")}`;
const dur = (m) => (m >= 60 ? `${Math.floor(m / 60)}시간${m % 60 ? ` ${m % 60}분` : ""}` : `${m}분`);
const clockNow = () => { const d = new Date(); return (d.getHours() * 60 + d.getMinutes() + offset) % DAY; };
/** 먹을 시각을 0으로 본 지금(앞이면 음수) */
function rel() {
  let r = clockNow() - toMin(data.eat_at);
  if (r < -DAY / 2) r += DAY;
  if (r > DAY / 2) r -= DAY;
  return r;
}
const picked = () => [...document.querySelectorAll("#menu input:checked")];
const body = () => ({ dishes: picked().map((x) => x.value), eat_at: $("eat").value, burners: +$("burners").value, cooks: +$("cooks").value });

async function ask(payload) {
  const r = await fetch("/api/plan", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error);
  return j;
}
function fail(e) {
  $("error").textContent = e instanceof TypeError ? "서버에 닿지 않아요. 인터넷을 확인하고 다시 골라 주세요." : e.message;
}

/* 고르면 바로 짠다 */
async function refresh() {
  const b = body();
  const q = new URLSearchParams({ m: picked().map((x) => x.dataset.key).join(","), at: b.eat_at.replace(":", ""), b: b.burners, c: b.cooks });
  history.replaceState(null, "", `/t?${q.toString().replaceAll("%2C", ",")}`);
  $("error").textContent = "";
  if (!b.dishes.length || !b.eat_at) {
    $("plan").hidden = true;
    $("error").textContent = b.eat_at ? "요리를 한 가지 이상 골라 주세요." : "먹을 시각을 골라 주세요.";
    return;
  }
  const mine = ++asked;
  try {
    const got = await ask(b);
    if (mine !== asked) return; // 그 사이에 다른 것을 골랐다
    data = got;
    draw();
  } catch (e) {
    if (mine === asked) fail(e);
  }
}

function kind(t) {
  const hand = t.uses.includes("hands");
  const heat = t.uses.some((u) => u !== "hands");
  return hand && heat ? "hb" : hand ? "h" : heat ? "b" : "w";
}
const isDone = (t) => !!cook?.done[t.dish]?.includes(t.step);

function draw() {
  $("plan").hidden = false;
  const r = rel();
  const start = Math.min(...data.todo.map((t) => t.start), -3);
  if (cook) {
    $("big").textContent = `${data.eat_at}에 먹어요`;
    $("sub").textContent = `지금 ${hm(clockNow())}, ${r < 0 ? `${dur(-r)} 남았어요` : "먹을 시각이에요"}`;
  } else {
    $("big").textContent = `${data.start_at}에 시작하면 ${data.eat_at}에 먹어요`;
    const hot = data.dishes.filter((d) => d.serve === "now" && d.wait > 3).sort((a, b) => b.wait - a.wait)[0];
    $("sub").textContent = `모두 ${dur(data.total)} 걸려요.${hot ? ` 바로 먹어야 하는 요리 가운데 먼저 끝나는 ${hot.dish}도 ${hot.wait}분만 기다려요.` : data.dishes.some((d) => d.serve === "now") ? " 바로 먹어야 하는 요리는 상 차리기 직전에 끝나요." : ""}`;
  }
  chart(start, r);
  list();
  nowCard(r);
  buttons(r);
}

function chart(start, r) {
  const c = $("chart");
  const pos = (m) => `${((m - start) / -start) * 100}%`;
  const names = [...new Set(data.dishes.map((d) => d.dish))];
  c.replaceChildren(
    ...names.map((n) => {
      const bars = data.todo.filter((t) => t.dish === n);
      const track = el("div", { class: "track" });
      for (const t of bars) {
        const b = el("span", { class: `bar ${kind(t)}${isDone(t) ? " past" : ""}`, title: `${t.at} ${t.do}` });
        b.style.left = pos(t.start);
        b.style.width = `calc(${((t.end - t.start) / -start) * 100}% - 1px)`;
        track.append(b);
      }
      const d = data.dishes.find((x) => x.dish === n);
      return el("div", { class: "row", role: "img", "aria-label": d.finished ? `${n}, 다 됐어요` : `${n}, ${d.ready}에 완성` }, el("b", {}, n), track);
    }),
  );
  const axis = el("div", { class: "track" });
  const first = Math.ceil((start + toMin(data.eat_at)) / 30) * 30 - toMin(data.eat_at);
  for (let m = first; m < -12; m += 30) {
    if ((m - start) / -start < 0.04) continue;
    const i = el("i", {}, hm(toMin(data.eat_at) + m));
    i.style.left = pos(m);
    axis.append(i);
  }
  const eat = el("i", { class: "eat" }, data.eat_at);
  eat.style.left = "100%";
  eat.style.transform = "translateX(-100%)";
  axis.append(eat);
  c.append(el("div", { class: "row axis", "aria-hidden": "true" }, el("span"), axis));
  if (cook && r > start && r < 0) {
    for (const t of c.querySelectorAll(".row:not(.axis) .track")) {
      const p = el("span", { class: "pin" });
      p.style.left = pos(r);
      t.append(p);
    }
  }
}

function list() {
  $("list").replaceChildren(
    ...data.todo.map((t) => el("li", { class: isDone(t) ? "past" : "" }, el("time", {}, t.at), el("span", {}, t.do, el("small", {}, t.dish)), el("span", {}, dur(t.minutes)))),
    el("li", {}, el("time", {}, data.plating?.at ?? data.eat_at), el("span", {}, "상 차리기"), el("span", {}, "3분")),
  );
}

/* 요리하는 동안 */
const left = () => data.todo.filter((t) => !isDone(t));
const isHand = (t) => t.uses.includes("hands");
function mark(t) {
  (cook.done[t.dish] ??= []).push(t.step);
}
function sweep(r) {
  // 손이 안 가는 일은 시간이 되면 끝난 것으로 친다
  for (const t of left()) if (!isHand(t) && t.start + t.need <= r && ready(t)) mark(t);
}
function say(text) {
  if (!voice || !("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "ko-KR";
  speechSynthesis.speak(u);
}

function nowCard(r) {
  const box = $("now");
  box.hidden = !cook;
  if (!cook) return;
  const hands = left().filter(isHand);
  const going = left().filter((t) => !isHand(t) && t.start <= r && ready(t));
  const t = hands[0];
  const told = cook.told && el("p", { class: "told", role: "status" }, cook.told);
  const goingList = going.length > 0 && el("ul", { "aria-label": "올려 둔 것" }, ...going.map((g) => el("li", {}, el("span", {}, `${g.dish}, ${g.do}`), el("span", {}, `${Math.max(0, g.start + g.need - r)}분 남음`))));
  const sound = el("button", { type: "button", "aria-pressed": String(voice), onclick: () => { voice = !voice; draw(); if (voice && t) say(`${t.dish}, ${t.do}`); else if (!voice) speechSynthesis?.cancel(); } }, voice ? "그만 읽기" : "소리로 듣기");
  if (!t) {
    box.replaceChildren(...[told, el("p", { class: "do" }, going.length ? "불에 올린 것만 기다리면 돼요" : "상을 차리세요"), goingList].filter(Boolean));
    return;
  }
  const early = t.start - r;
  const next = hands[1];
  box.replaceChildren(
    ...[
      told,
      el("p", { class: "who" }, early > 0 ? `${early}분 뒤, ${t.dish}` : `지금 할 일, ${t.dish}`),
      el("p", { class: "do" }, t.do),
      el("p", {}, `${dur(t.minutes)} 걸려요.${next ? ` 다음은 ${next.dish}, ${next.do}.` : ""}`),
      goingList,
      el("div", { class: "btns" }, el("button", { type: "button", class: "first", onclick: () => finish(t) }, "했어요"), sound),
    ].filter(Boolean),
  );
}

function finish(t) {
  mark(t);
  cook.told = "";
  keep();
  draw();
  const n = left().filter(isHand)[0];
  say(n ? `다음은 ${n.dish}, ${n.do}` : "손으로 할 일은 끝났어요");
  $("now").querySelector(".first")?.focus();
}

async function tick() {
  if (!cook || !data) return;
  const r = rel();
  sweep(r);
  const late = left().filter((t) => isHand(t) && t.end + 2 < r);
  if (late.length && !cook.busy) await again();
  else draw();
}

/** 밀린 만큼 남은 일을 다시 짠다 */
async function again() {
  const r = rel();
  cook.busy = true;
  const names = data.dishes.map((d) => d.dish);
  const progress = names.map((n) => {
    const done = cook.done[n] ?? [];
    const g = data.todo.find((t) => t.dish === n && !isHand(t) && !done.includes(t.step) && t.start < r && t.start + t.need > r && ready(t));
    return { dish: n, done, ...(g ? { doing: g.step, minutes_left: g.start + g.need - r } : {}) };
  });
  const was = data.eat_at;
  try {
    const got = await ask({ ...cook.ask, eat_at: cook.eat, now: hm(clockNow()), progress });
    data = got;
    cook.told = got.late ? `순서를 다시 짰어요. 가장 이르게 먹을 수 있는 시각은 ${got.eat_at}이에요.${got.drop?.length && !got.drop[0].late ? ` ${got.drop[0].drop} 하나를 빼면 ${was}에 먹을 수 있어요.` : ""}` : got.eat_at === was ? `순서를 다시 짰어요. 그대로 ${got.eat_at}에 먹어요.` : `순서를 다시 짰어요. ${got.eat_at}에 먹어요.`;
    say(cook.told);
  } catch (e) {
    cook.told = e instanceof TypeError ? "서버에 닿지 않아 전에 짠 순서를 그대로 보여 드려요." : e.message;
  }
  cook.busy = false;
  keep();
  draw();
}
/** 앞 단계를 실제로 끝냈을 때만 올려 둔 것으로 본다 */
function ready(t) {
  const before = data.todo.filter((x) => x.dish === t.dish && x.end <= t.start);
  return t.going || before.every(isDone);
}

function buttons(r) {
  const go = $("go");
  $("set").hidden = !!cook;
  if (!cook) {
    go.replaceChildren(el("button", { type: "button", class: "first", onclick: begin }, "요리 시작하기"));
    return;
  }
  go.replaceChildren(
    el("button", { type: "button", onclick: () => { offset += 10; tick(); } }, "연습: 10분이 그냥 지났다면"),
    el("button", { type: "button", onclick: stop }, "그만하기"),
  );
}
async function begin() {
  cook = { done: {}, told: "", ask: body(), eat: data.eat_at, busy: false };
  if (rel() > -data.total) await again(); // 시작할 시각이 이미 지났으면 지금부터 다시 짠다
  else {
    cook.told = "";
    draw();
  }
  keep();
  timer ??= setInterval(tick, 15000);
  scrollTo({ top: 0 });
}
function stop() {
  cook = null;
  offset = 0;
  clearInterval(timer);
  timer = null;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  forget();
  refresh();
}
function keep() {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ data, cook, offset }));
  } catch {
    /* 저장이 막혀도 화면은 그대로 쓴다 */
  }
}
function forget() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* 위와 같음 */
  }
}

async function start() {
  const q = new URLSearchParams(location.search);
  const want = (q.get("m") ?? "bap,doenjang,hobakjeon,bulgogi,sigeumchi").split(",");
  const at = q.get("at");
  $("eat").value = /^\d{4}$/.test(at ?? "") ? `${at.slice(0, 2)}:${at.slice(2)}` : "19:00";
  $("burners").value = ["1", "2", "3", "4"].includes(q.get("b")) ? q.get("b") : "2";
  $("cooks").value = q.get("c") === "2" ? "2" : "1";
  let dishes;
  try {
    dishes = await (await fetch("/api/dishes")).json();
  } catch {
    $("menu").replaceChildren(el("p", {}, "요리 목록을 가져오지 못했어요."), el("button", { type: "button", onclick: start }, "다시 가져오기"));
    return;
  }
  $("menu").replaceChildren(...dishes.map((d) => el("label", { class: "dish" }, el("input", { type: "checkbox", value: d.name, "data-key": d.key, ...(want.includes(d.key) ? { checked: "" } : {}) }), el("span", {}, d.name))));
  let saved = null;
  try {
    saved = JSON.parse(sessionStorage.getItem(KEY));
  } catch {
    saved = null;
  }
  if (saved?.cook && saved.data) {
    ({ data, cook, offset } = saved);
    cook.busy = false;
    timer ??= setInterval(tick, 15000);
    tick();
  } else refresh();
}
$("form").addEventListener("change", refresh);
$("form").addEventListener("submit", (e) => e.preventDefault());
start();
