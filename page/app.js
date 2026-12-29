/* The page: controls, words and tables. All the arithmetic is in engine.js. */
(function () {
"use strict";
const E = window.Engine, m = E.prepare(JSON.parse(document.getElementById("data").textContent));
const $ = id => document.getElementById(id), REPLAYS = m.settings.replays;
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const num = x => Math.round(x).toLocaleString("en-US");
const money = x => (Math.round(x) < 0 ? "-$" : "$") + Math.abs(Math.round(x)).toLocaleString("en-US");
const round = x => Math.abs(x) >= 1000 ? Math.round(x / 100) * 100 : x, about = x => `about ${money(round(x))}`;   // for sentences
const cents = x => (x < 0 ? "-$" : "$") + Math.abs(x).toFixed(2);
const count = (n, one, many) => `${num(n)} ${n === 1 ? one : many || one + "s"}`;
const start = Date.parse(m.today + "T00:00:00Z");
const day = (n, month = "long") => new Date(start + n * 864e5).toLocaleDateString("en-GB", {day: "numeric", month, timeZone: "UTC"});
const by = n => n === 0 ? `today, ${day(0)}` : day(n);
const range = (a, near = x => x) => { const [x, y] = [E.at(a, 0.1), E.at(a, 0.9)].map(x => money(near(x))); return x === y ? "" : `${x} to ${y}`; };
// The ends are kept vague on purpose: score.py shows that very low and very high chances are the least reliable.
const chance = x => x < 0.075 ? "under 10%" : x > 0.925 ? "over 90%" : `about ${Math.round(x * 20) * 5}%`;
const list = a => a.length < 2 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`;
const NAMES = {nothing: "Do nothing", order: "Order more now", second: "Second supplier", faster: "Faster freight", move: "Move stock",
  limit: "Limit per customer", each: "Best choice for each item"};

/* --- Controls --------------------------------------------------------------------------------------------------- */
const suppliers = m.suppliers.map(s => s.name), groups = [...new Set(m.items.map(i => i.group))], lanes = [...new Set(m.suppliers.map(s => s.lane))];
const pct = v => `${v}%`, weeks = v => count(v, "week"), signed = v => v > 0 ? `up ${v}%` : v < 0 ? `down ${-v}%` : "no change";
const lasts = (label, start) => ({f: "weeks", label, low: 1, high: m.weeks, start, step: 1, show: weeks});
const KINDS = {
  late: {name: "A supplier ships late", f: "supplier", of: suppliers, sliders: [{f: "late", label: "How late", low: 1, high: 12, start: 4, step: 1, show: weeks}, lasts("Orders due to leave in the next", 6)]},
  short: {name: "A supplier ships only part", f: "supplier", of: suppliers, sliders: [{f: "percent", label: "Ships only", low: 5, high: 95, start: 50, step: 5, show: pct}, lasts("Orders due to leave in the next", 8)]},
  stop: {name: "A supplier stops", f: "supplier", of: suppliers, sliders: [lasts("Nothing leaves for", 8)]},
  demand: {name: "Demand changes", f: "group", of: ["*", ...groups], sliders: [{f: "percent", label: "Sales go", low: -50, high: 100, start: 30, step: 5, show: signed}, lasts("For the next", 8)]},
  lane: {name: "A port or lane slows down", f: "lane", of: lanes, sliders: [{f: "days", label: "Extra days", low: 1, high: 42, start: 14, step: 1, show: v => count(v, "day")}, lasts("Orders due in the next", 8)]},
  cost: {name: "A supplier's prices rise", f: "supplier", of: suppliers, sliders: [{f: "percent", label: "Price rise", low: 1, high: 50, start: 15, step: 1, show: pct}]},
};
const optionTags = (values, text) => values.map(v => `<option value="${esc(v)}">${esc(text(v))}</option>`).join("");
function drawControls(box, kind) {
  const k = KINDS[kind], n = box.id;
  box.innerHTML = `<label>What if<select data-kind>${optionTags(Object.keys(KINDS), v => KINDS[v].name)}</select></label>
    <label>Which<select data-f="${k.f}">${optionTags(k.of, v => v === "*" ? "Everything" : v)}</select></label>` + k.sliders.map(s =>
    `<label for="${n}-${s.f}">${s.label} <output>${s.show(s.start)}</output><input type="range" id="${n}-${s.f}" data-f="${s.f}" min="${s.low}" max="${s.high}" step="${s.step}" value="${s.start}"></label>`).join("");
  box.querySelector("[data-kind]").value = kind;
}
function readEvent(box) {
  const kind = box.querySelector("[data-kind]").value, e = {type: kind};
  box.querySelectorAll("[data-f]").forEach(c => {
    e[c.dataset.f] = c.type === "range" ? +c.value : c.value;
    if (c.type === "range") {
      const text = KINDS[kind].sliders.find(s => s.f === c.dataset.f).show(+c.value);
      c.previousElementSibling.textContent = text;
      c.setAttribute("aria-valuetext", text);
    }
  });
  return e;
}
const inWords = e => ({
  late: () => `${e.supplier} ships ${weeks(e.late)} late, for orders due to leave in the next ${weeks(e.weeks)}`,
  short: () => `${e.supplier} ships only ${e.percent}% of orders due to leave in the next ${weeks(e.weeks)}`,
  stop: () => `${e.supplier} ships nothing for ${weeks(e.weeks)}`,
  demand: () => `sales of ${e.group === "*" ? "everything" : e.group} go ${signed(e.percent)} for ${weeks(e.weeks)}`.replace("go no change", "don't change"),
  lane: () => `the ${e.lane} lane adds ${count(e.days, "day")} to orders due in the next ${weeks(e.weeks)}`,
  cost: () => `${e.supplier} raises prices ${e.percent}% on orders not yet placed`,
}[e.type]());

/* --- Words for a response --------------------------------------------------------------------------------------- */
function planWords(item, o) {
  const p = o.plan, out = [];
  const units = p.orders.reduce((t, x) => t + x.asked, 0);
  if (units) {
    const x = p.orders[0], source = item.sources.find(s => s.supplier === x.supplier), ship = E.sum(p.orders.map(y => y.units));
    out.push(`order ${num(units)} from ${x.supplier} (${p.orders.map(y => `${num(y.asked)} for ${y.location}`).join(", ")}), arriving ${day(x.day)}`
      + (units > p.short ? `. The shortage is ${num(p.short)}, but their minimum is ${num(source.minimum)}` : "")
      + (ship < units - 0.5 ? `. They'd ship only ${num(ship)}` : ""));
  }
  if (p.switched.length) out.push(`place ${count(p.switched.length, "planned order")} with ${p.switched[0].supplier} instead`);
  p.faster.forEach(k => { const x = m.orders[k]; out.push(`send order ${x.id} to ${x.location} the faster way, ${x.fasterDays} days sooner, at ${cents(x.fasterCost)} a unit`); });
  p.moves.forEach(v => out.push(`move ${num(v.units)} from ${v.from} to ${v.to}, arriving ${day(v.arrives)}`));
  p.limits.forEach(l => out.push(`limit each customer at ${l.location} until ${day(l.to)}, which cuts sales by ${Math.round(l.cut * 100)}%`));
  return out.join("; ");
}
const deadline = d => d.last < 0 ? "It pays only because of the ups and downs, not in the file's own play-out, so there's no firm date." : d.full < 0 || d.full === d.last ? `Decide by ${by(d.last)}. A day later it no longer pays.`
  : `Decide by ${by(d.full)} for all the help it can give. After that each day of waiting loses sales, and after ${day(d.last)} it no longer pays.`;

/* --- The page ---------------------------------------------------------------------------------------------------- */
let result, act = 0, showAll = false;
const picked = it => it.options.find(o => o.key === it.verdict.best);
const line = (it, l) => `${m.items[it.item].name} at ${l.location}`;
const table = (head, rows, style = "") => `<div class="tw ${style}"><table><thead><tr>${head.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map(r =>
  `<tr${r.top ? ' class="tr-tot"' : ""}>${r.cells.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;

function summary(events) {
  const r = result, all = r.items.flatMap(it => it.lines.map(l => ({it, l}))), out = all.filter(x => x.l.first >= 0).sort((a, b) => a.l.first - b.l.first);
  const worse = out.filter(x => x.l.planFirst < 0 || x.l.lost > x.l.planLost + 0.5), first = worse[0], already = out.filter(x => x.l.planFirst >= 0).length;
  const choices = r.items.filter(it => it.touched && it.verdict.best !== "nothing").map(it => ({it, o: picked(it), d: picked(it).dates()}));
  const due = d => d.full >= 0 ? d.full : d.last;
  choices.sort((a, b) => due(a.d) - due(b.d) || E.mean(b.o.net) - E.mean(a.o.net));
  const shaky = all.filter(x => x.l.first < 0 && x.l.chance >= 0.5).length;
  const watch = shaky ? ` ${count(shaky, "line")} that ${shaky === 1 ? "holds" : "hold"} on paper still ${shaky === 1 ? "has" : "have"} a risk of 50% or more.` : "";
  const hurt = E.mean(r.hurt), gain = E.mean(r.each.net), rows = [];
  if (first) {
    const back = first.l.trace.arrive.findIndex((x, d) => x > 0 && d > first.l.first), n = first.l.dates.length;
    rows.push(["What breaks first", `<b>${esc(line(first.it, first.l))} runs out on ${day(first.l.first)}</b>${back > 0 ? `, ${count(back - first.l.first, "day")} before its next delivery` : ", with no delivery after that"}. `
      + (n ? `In most replays that falls between ${day(E.at(first.l.dates, 0.1))} and ${day(E.at(first.l.dates, 0.9))}. ` : "")
      + `In all, ${count(out.length, "line")} of ${all.length} run out${already ? `, and ${already} of them would anyway` : ""}. A line is one item at one location.${watch}`]);
  } else {
    const top = all.slice().sort((a, b) => b.l.chance - a.l.chance)[0];
    rows.push(["What breaks first", `<b>Nothing runs out${out.length ? " that wouldn't anyway" : ""}</b>, if sales and deliveries go as the file says. The line closest to it is ${esc(line(top.it, top.l))}, with a risk of ${chance(top.l.chance)}.${watch}`]);
  }
  rows.push(["What it costs", Math.abs(hurt) < 1 ? "<b>Nothing</b> compared with the plan." : hurt < 0 ? `<b>Nothing. Profit missed falls by ${about(-hurt)}</b>, because there's more stock than sales.`
    : `<b>A${about(hurt).slice(1)} of profit</b> over the next ${m.weeks} weeks if nothing is done${range(r.hurt, round) ? `, likely between ${range(r.hurt, round).replace(" to ", " and ")}` : ""}.`]);
  if (choices.length) {
    const kinds = {};
    choices.forEach(c => { kinds[c.o.key] = (kinds[c.o.key] || 0) + 1; });
    rows.push(["What looks best", `<b>${esc(list(Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${NAMES[k].toLowerCase()} for ${count(n, "item")}`)))}.</b> `.replace(/^<b>./, x => x.toUpperCase())
      + `Together that's ${about(gain)} better than doing nothing, likely between ${range(r.each.net, round).replace(" to ", " and ") || money(round(gain))}.`]);
    // Some pay only on average over the replays, not in the file's own play-out. Those have no firm date.
    const dated = choices.filter(x => x.d.last >= 0), loose = choices.length - dated.length;
    const c = dated[0], when = c && due(c.d), late = dated.filter(x => due(x.d) < act).length, same = dated.filter(x => due(x.d) === when).length;
    const rest = loose ? ` ${count(loose, "item")} ${loose === 1 ? "pays" : "pay"} only because of the ups and downs, so there's no firm date.` : "";
    if (!c) rows.push(["Decide by", `<b>No firm date.</b> What pays here pays only because of the ups and downs, not in the file's own play-out.`]); else
    rows.push(["Decide by", `<b>${when <= 0 ? `Today, ${day(0)}` : day(when)}</b>, for ${esc(m.items[c.it.item].name)}${same > 1 ? ` and ${count(same - 1, "other item")}` : ""} (${NAMES[c.o.key].toLowerCase()}). `
      + (c.d.full < 0 || c.d.full === c.d.last ? "A day later it no longer pays." : `That's the last day that gets all the help it can give. It stops being worth doing after ${day(c.d.last)}.`) + rest
      + (late ? ` You're looking at acting on ${day(act)}, which is past that point for ${count(late, "item")}.` : "")]);
  } else rows.push(["Decide by", r.items.some(i => i.touched) ? "<b>No decision.</b> Nothing the file allows is worth what it costs." : `<b>No date to give.</b> Nothing runs short if all goes as the file says, so no response is worked out.`]);
  $("short").innerHTML = `<p class="sum">If ${esc(list(events.map(inWords)))}:</p><dl class="say">${rows.map(([t, d]) => `<dt>${t}</dt><dd>${d}</dd>`).join("")}</dl>`;
  return choices;
}

function responses() {
  const r = result, best = r.verdict, rows = [...r.single, r.each].map(s => {
    const idle = s.key !== "nothing" && !s.items.length;
    return {top: s.key === "each", cells: [NAMES[s.key], s.key === "nothing" ? "" : idle ? "none" : count(s.items.length, "item"), ...(idle ? ["", "", "", ""] :
      [s.key === "nothing" ? "" : money(E.mean(s.sales)), s.key === "nothing" ? "" : money(E.mean(s.spend)),
       s.key === "nothing" ? "" : `<b>${money(E.mean(s.net))}</b><small>${range(s.net)}</small>`, money(E.mean(s.risk))])]};
  });
  const some = r.single.some(s => s.items.length), lead = NAMES[best.best], extra = E.mean(r.each.net) - E.mean(r.single.find(s => s.key === best.best).net);
  const more = extra >= 1 ? ` Choosing item by item is worth ${about(extra)} more.` : "";
  const how = `ahead in ${Math.round(best.wins * 100)}% of the replays`;
  $("verdict").innerHTML = !some ? "<p class='big'>Do nothing. No response pays for itself here.</p>"
    : best.clear ? `<p class="big">With one response for everything, ${lead.toLowerCase()} looks best, by ${about(best.by)}.</p><p class="sum">Next is ${NAMES[best.next].toLowerCase()}. ${lead} was ${how}.${more}</p>`
    : `<p class="big">With one response for everything, it's too close to call between ${lead.toLowerCase()} and ${NAMES[best.next].toLowerCase()}.</p><p class="sum">${lead} is ahead by ${about(best.by)} on average, but only ${how}.${more}</p>`;
  $("table").innerHTML = table(["Response", "Pays for", "Sales protected", "Extra cost", "Better off by", "Sales still missed"], rows, "resp");
}

function strip(l) {
  const week = w => l.trace.missed.slice(w * 7, w * 7 + 7).reduce((a, b) => a + b, 0);
  const cells = Array.from({length: m.weeks}, (_, w) => {
    const missed = week(w), end = l.trace.end[w * 7 + 6], next = l.trace.want.slice(w * 7 + 7, w * 7 + 14).reduce((a, b) => a + b, 0);
    const kind = missed > 0 ? "out" : end < next ? "low" : "ok";
    return `<i class="${kind}" title="Week of ${day(w * 7)}: ${missed > 0 ? `${num(Math.max(1, missed))} missed` : `${num(end)} left at the end`}">${missed > 0 ? "×" : ""}</i>`;
  });
  return `<span class="strip" role="img" aria-label="${l.first < 0 ? "Doesn't run out" : `Runs out on ${day(l.first)}, ${num(l.lost)} units missed`}">${cells.join("")}</span>`;
}

function itemRows() {
  const due = it => Math.min(...it.lines.map(l => l.first < 0 ? 999 : l.first));
  const rows = result.items.filter(it => it.touched).sort((a, b) => due(a) - due(b)), shown = showAll ? rows : rows.slice(0, 8);
  $("items").innerHTML = shown.map(it => {
    const item = m.items[it.item], o = picked(it), v = it.verdict;
    return `<details class="it" data-item="${it.item}"><summary><span class="nm"><b>${esc(item.name)}</b> <small>${esc(item.code)}, from ${esc(item.supplier)}</small></span>`
      + `<span class="pill ${v.best === "nothing" ? "same" : v.clear ? "better" : "unsure"}">${NAMES[v.best]}${v.clear ? "" : ", close call"}</span>`
      + it.lines.map(l => `<span class="ln"><span class="pl">${esc(l.location)}</span>${strip(l)}<span class="wh">${l.first < 0 ? "holds" : `out ${day(l.first, "short")}`}, ${chance(l.chance)} risk</span></span>`).join("")
      + `</summary><div class="how"></div></details>`;
  }).join("") || "<p class='sum'>Nothing runs out, and no order changes price.</p>";
  $("more").hidden = rows.length <= 8;
  $("more").textContent = showAll ? "Show fewer" : `Show all ${rows.length} items`;
}

/* The arithmetic behind one item, all from the play-out where everything goes as the file says. */
function how(it, events) {
  const item = m.items[it.item], none = it.one, margin = item.price - item.cost, each = margin + item.empty;
  const lostBefore = E.sum(none.lost), parts = [];
  const changed = item.orders.map(o => ({o, late: E.delay(m, events, o.supplier, o.ships, o.due), share: E.shareShipped(events, o.supplier, o.ships)})).filter(x => x.late || x.share < 1);
  if (changed.length) parts.push(`<h3>What changes</h3><ul class="notes">${changed.map(({o, late, share}) => `<li>Order ${esc(o.id)} to ${esc(o.location)}, ${num(o.units)} units due ${day(o.due)}: `
    + `${share === 0 ? "never comes" : list([...(late ? [`comes ${day(o.due + late)}`] : []), ...(share < 1 ? [`only ${num(o.units * share)} units come`] : [])])}.</li>`).join("")}</ul>`);
  parts.push(`<h3>The choices</h3><p class="sum">A missed sale costs ${cents(each)}: price ${cents(item.price)} less usual cost ${cents(item.cost)}${item.empty ? `, plus ${cents(item.empty)} for an empty shelf` : ""}. Doing nothing misses ${num(lostBefore)} units.</p>`);
  const shown = it.options.filter(o => o.key !== "nothing").sort((a, b) => E.mean(b.net) - E.mean(a.net));
  parts.push(`<ul class="list">${shown.map(o => {
    const one = o.one, saved = lostBefore - E.sum(one.lost), spend = one.money.spend - none.money.spend, stock = one.money.stock - none.money.stock, net = none.money.total - one.money.total, text = planWords(item, o);
    const sums = [`${num(saved)} fewer missed × ${cents(each)} = ${money(saved * each)}`];
    if (one.trimmed) sums.push(`less ${num(one.trimmed)} sales turned away × ${cents(margin)} = ${money(one.trimmed * margin)}`);
    if (Math.abs(spend) >= 0.5) sums.push(`${spend > 0 ? "less" : "plus"} ${money(Math.abs(spend))} ${{order: "for the price difference", second: "for the price difference", faster: "for freight", move: "for moving it"}[o.key]}`);
    if (Math.abs(stock) >= 0.5) sums.push(`${stock > 0 ? "less" : "plus"} ${money(Math.abs(stock))} for ${stock > 0 ? "extra" : "lower"} holding and leftovers`);
    return `<li><span class="do">${NAMES[o.key]}: ${esc(text)}.</span><span class="worth">${money(E.mean(o.net))}</span><span class="why">${sums.join(", ")}. That makes ${money(net)} if all goes as the file says. `
      + `Over ${REPLAYS} replays it averages ${money(E.mean(o.net))}${range(o.net) ? ` (${range(o.net)})` : ""}. ${deadline(o.dates())}</span></li>`;
  }).join("")}${Object.entries(it.refused).map(([k, x]) => {
    const d = x.dates();
    return `<li><span class="do off">${NAMES[k]}: not possible</span><span></span><span class="why">On ${day(act)}, ${esc(x.why)}.${d.last >= 0 ? ` It could still help if done by ${day(d.last)}.`.replace(d.last < act ? "could still help" : "\u0000", "would have helped") : ""}</span></li>`;
  }).join("")}</ul>`);
  parts.push(`<h3>Week by week, doing nothing</h3>` + it.lines.map(l => {
    const mine = item.lines.find(x => x.location === l.location), off = Math.round((mine.ran - 1) * 100);
    let open = mine.stock;
    const part = (a, w) => a.slice(w * 7, w * 7 + 7).reduce((x, y) => x + y, 0);
    return `<p class="cap">${esc(l.location)}: ${chance(l.chance)} chance of running out in ${m.weeks} weeks, ${chance(l.planChance)} without this what-if</p>${Math.abs(off) >= 10 ? `<p class="sum">Check the plan: past sales here ran ${Math.abs(off)}% ${off > 0 ? "above" : "below"} what was expected. The replays centre on your file's figures.</p>` : ""}` + table(["Week of", "Start", "Arrives", "Wanted", "Sold", "Missed", "End"], Array.from({length: m.weeks}, (_, w) => {
      const t = l.trace, end = t.end[w * 7 + 6], row = {cells: [day(w * 7, "short"), num(open), num(part(t.arrive, w)), num(part(t.want, w)), num(part(t.sold, w)), part(t.missed, w) > 0 ? `<b class="miss">${num(Math.max(1, part(t.missed, w)))}</b>` : "0", num(end)]};
      open = end;
      return row;
    }), "weeks");
  }).join(""));
  return parts.join("");
}

function update() {
  const boxes = [$("one"), ...($("two").hidden ? [] : [$("two")])], events = boxes.map(readEvent);
  act = +$("act").value;
  $("actday").textContent = by(act);
  $("act").setAttribute("aria-valuetext", by(act));
  result = E.analyse(m, events, act);
  const open = new Set([...document.querySelectorAll(".it[open]")].map(d => d.dataset.item)), choices = summary(events);
  responses();
  itemRows();
  document.querySelectorAll(".it").forEach(d => {
    d.addEventListener("toggle", () => { const box = d.querySelector(".how"); if (d.open && !box.innerHTML) box.innerHTML = how(result.items[+d.dataset.item], events); });
    if (open.has(d.dataset.item)) d.open = true;
  });
  document.body.dataset.ready = choices.length;
}
let waiting;
const soon = () => { clearTimeout(waiting); waiting = setTimeout(update, 80); };
[["one", "late"], ["two", "demand"]].forEach(([id, kind]) => {
  drawControls($(id), kind);
  $(id).addEventListener("input", e => { if (e.target.matches("[data-kind]")) drawControls($(id), e.target.value); readEvent($(id)); soon(); });
});
$("act").addEventListener("input", () => { $("actday").textContent = by(+$("act").value); soon(); });
$("add").onclick = () => { $("two").hidden = !$("two").hidden; $("add").textContent = $("two").hidden ? "Add a second what-if" : "Remove the second"; update(); };
$("more").onclick = () => { showAll = !showAll; update(); };
$("ends").innerHTML = `<span>${day(0, "short")}</span><span>${day(m.days - 7, "short")}</span>`;
const root = document.documentElement, theme = t => { root.dataset.theme = t; $("theme").textContent = t === "dark" ? "Light theme" : "Dark theme"; };
$("theme").onclick = () => theme(root.dataset.theme === "dark" ? "light" : "dark");
theme(matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
update();
DashMotion.init();
})();
