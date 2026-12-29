/* The play-out. This is the only copy of the calculation: the page runs it in the browser, the tests run it in Node.

   Day 0 is today. Each day: deliveries arrive, stock being moved leaves, then customers buy. A sale that can't be
   filled is lost, not made up later. Every item is worked out on its own. */
(function (root) {
"use strict";

const BLOCK = 4, SPELL = 13;                 // weeks of the past taken at a time, and for the shift that lasts
const PLAIN = [];                            // no what-if
const RESPONSES = ["order", "second", "faster", "move", "limit"];
const NOTHING = {orders: [], faster: [], moves: [], limits: [], switched: []};
const sum = a => a.reduce((x, y) => x + y, 0);
const mean = a => a.length ? sum(a) / a.length : 0;
const at = (a, share) => a.slice().sort((x, y) => x - y)[Math.min(a.length - 1, Math.floor(share * a.length))];
const wholeUp = x => Math.ceil(x - 1e-6), wholeDown = x => Math.floor(x + 1e-6);

function random(seed) {                      // mulberry32: the same seed always gives the same replays
  return () => {
    seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

/* How sales swung around the plan. The replays centre on the file's plan, so the past average is divided out and kept in
   `ran` as a warning. `spell` is how the 13 weeks from each past week compare with the whole: 1.1 is 10% above. */
function swings(line) {
  const n = line.ratios.length, ran = mean(line.ratios), past = line.ratios.map(x => x / (ran || 1));
  return {...line, ran, past, spell: past.map((_, i) => mean(Array.from({length: SPELL}, (_, k) => past[(i + k) % n])))};
}

/* Read the data once and draw the replays. A replay takes past weeks in blocks of four, the same weeks for every item so
   that busy spells stay together, and one past lateness for each order. Plans can also be off for months on end, which
   short blocks miss, so each replay is also shifted from start to end by one past 13-week spell. */
function prepare(data) {
  const m = {...data, days: data.weeks * 7, supplier: {}, draws: []};
  data.suppliers.forEach(s => { m.supplier[s.name] = s; });
  m.items = data.items.map((item, i) => ({...item, index: i,
    cost: item.sources.find(s => s.supplier === item.supplier).cost,
    lines: item.lines.map(swings),
    orders: data.orders.map((o, k) => ({...o, index: k})).filter(o => o.item === i)}));
  const rnd = random(data.settings.seed), past = Math.max(...data.items.flatMap(i => i.lines.map(l => l.ratios.length)));
  const lateDays = s => m.supplier[s].lates[Math.floor(rnd() * m.supplier[s].lates.length)];
  const ids = new Map(data.orders.map(o => [o.id, o.supplier]));
  for (let r = 0; r < data.settings.replays; r++) {
    const draw = {spell: Math.floor(rnd() * past), weeks: [], late: {}, fresh: {}};
    for (let w = 0, start = 0; w < data.weeks; w++) {
      if (w % BLOCK === 0) start = Math.floor(rnd() * past);
      draw.weeks.push(start + w % BLOCK);
    }
    for (const [id, s] of ids) draw.late[id] = lateDays(s);
    for (const s of data.suppliers) draw.fresh[s.name] = lateDays(s.name);
    m.draws.push(draw);
  }
  return m;
}

/* --- What a what-if does to an order, to demand and to a price ------------------------------------------------ */
/* `weeks` is how long the trouble lasts: a supplier's trouble hits orders due to leave in that time, a lane's trouble
   hits orders due to arrive in it. What has already left (ships before day 0) is only touched by the lane. */
function delay(m, events, supplier, ships, due) {
  return sum(events.map(e => e.type === "late" && e.supplier === supplier && ships >= 0 && ships < e.weeks * 7 ? e.late * 7
    : e.type === "lane" && e.lane === m.supplier[supplier].lane && due < e.weeks * 7 ? e.days : 0));
}
function shareShipped(events, supplier, ships) {
  return events.reduce((share, e) => (e.type === "short" || e.type === "stop") && e.supplier === supplier
    && ships >= 0 && ships < e.weeks * 7 ? share * (e.type === "stop" ? 0 : e.percent / 100) : share, 1);
}
function demandTimes(events, group, week) {
  return events.reduce((t, e) => e.type === "demand" && (e.group === group || e.group === "*") && week < e.weeks
    ? t * (1 + e.percent / 100) : t, 1);
}
function rise(events, supplier) {
  return events.reduce((t, e) => e.type === "cost" && e.supplier === supplier ? t * (1 + e.percent / 100) : t, 1) - 1;
}

/* One item at one location. `arrive` and `want` are units by day. */
function play(stock, arrive, want, leave, trace) {
  let lost = 0, first = -1, held = 0, moved = 0;
  for (let d = 0; d < want.length; d++) {
    stock += arrive[d];
    if (leave && leave.day === d) { moved = Math.min(stock, leave.units); stock -= moved; }
    const sold = Math.min(stock, want[d]), missed = want[d] - sold;
    stock -= sold;
    if (missed > 1e-9) { lost += missed; if (first < 0) first = d; }
    held += stock;
    if (trace) { trace.sold.push(sold); trace.missed.push(missed > 1e-9 ? missed : 0); trace.end.push(stock); }
  }
  return {lost, first, held, moved, left: stock};
}

/* One item everywhere, under a what-if and a response. No draw = sales and deliveries go exactly as the file says. */
function playItem(m, item, events, plan, draw, traced) {
  const n = m.locations.length, days = m.days;
  const arrive = item.lines.map(() => new Float64Array(days)), money = {loss: 0, spend: 0, stock: 0};
  const out = {lost: [], first: [], trimmed: 0, sales: 0, money, trace: []};
  const land = (location, day, units) => {
    day = Math.max(0, day);
    const k = item.lines.findIndex(l => l.location === location);
    if (day < days && k >= 0) arrive[k][day] += units;
  };
  for (const o of item.orders) {
    const source = item.sources.find(s => s.supplier === o.supplier), swap = plan.switched.find(s => s.order === o.index);
    if (swap) {
      land(o.location, o.due + (draw ? draw.fresh[swap.supplier] : 0), o.units);
      money.spend += o.units * (swap.cost - source.cost);
      continue;
    }
    const units = o.units * shareShipped(events, o.supplier, o.ships), quick = plan.faster.includes(o.index);
    land(o.location, o.due + delay(m, events, o.supplier, o.ships, o.due) - (quick ? o.fasterDays : 0) + (draw ? draw.late[o.id] : 0), units);
    if (quick) money.spend += units * o.fasterCost;
    if (o.status === "planned") money.spend += units * source.cost * rise(events, o.supplier);
  }
  for (const o of plan.orders) {
    land(o.location, o.day + (draw ? draw.fresh[o.supplier] : 0), o.units);
    money.spend += o.units * (o.cost - item.cost);
  }
  // Locations that give stock away go first, so what arrives is what really left.
  const giving = l => plan.moves.some(v => v.from === l.location);
  const turn = item.lines.map((l, k) => k).sort((a, b) => giving(item.lines[b]) - giving(item.lines[a]));
  for (const k of turn) {
    const line = item.lines[k], want = new Float64Array(days), limit = plan.limits.find(l => l.location === line.location);
    for (let w = 0; w < m.weeks; w++) {
      const ratio = draw ? line.past[draw.weeks[w] % line.past.length] * line.spell[draw.spell % line.past.length] : 1;
      want.fill(line.expected[w] / 7 * ratio * demandTimes(events, item.group, w), w * 7, w * 7 + 7);
    }
    if (limit) for (let d = limit.from; d <= limit.to; d++) { out.trimmed += want[d] * limit.cut; want[d] *= 1 - limit.cut; }
    const going = plan.moves.filter(v => v.from === line.location);
    const trace = traced ? {arrive: Array.from(arrive[k]), want: Array.from(want), sold: [], missed: [], end: []} : null;
    const r = play(line.stock, arrive[k], want, going.length ? {day: going[0].leaves, units: sum(going.map(v => v.units))} : null, trace);
    let moved = r.moved;
    for (const v of going) {
      const units = Math.min(moved, v.units);
      moved -= units;
      land(v.to, v.arrives, units);
      money.spend += units * v.cost;
    }
    if (trace) trace.moved = r.moved;
    out.lost[k] = r.lost; out.first[k] = r.first; out.trace[k] = trace;
    money.loss += r.lost * (item.price - item.cost + item.empty);
    money.stock += r.held * item.cost * m.settings.holding / 365 + r.left * item.cost * m.settings.leftover;
  }
  money.loss += out.trimmed * (item.price - item.cost);
  out.sales = (sum(out.lost) + out.trimmed) * item.price;     // sales missed, at the selling price
  money.total = money.loss + money.spend + money.stock;
  return out;
}

/* --- Responses. Each is sized from the play-out where everything goes as the file says -------------------------- */
const no = why => ({why});
const after = (trace, day) => sum(trace.missed.slice(Math.max(0, day)));

function extraOrder(m, item, events, act, source, traces) {
  const ships = act + source.lead - m.supplier[source.supplier].transit;
  const share = shareShipped(events, source.supplier, ships);
  const day = act + source.lead + delay(m, events, source.supplier, ships, act + source.lead);
  if (!share) return no(`${source.supplier} isn't shipping then`);
  if (day >= m.days) return no("it would arrive after the last week in the file");
  const need = traces.map(t => wholeUp(after(t, day))), total = sum(need);
  if (!total) return no("it would arrive after the shortage is over");
  if (total < source.minimum) need[need.indexOf(Math.max(...need))] += source.minimum - total;
  const orders = item.lines.map((l, k) => ({location: l.location, supplier: source.supplier, asked: need[k], units: need[k] * share,
    placed: act, day, cost: source.cost * (1 + rise(events, source.supplier))})).filter(o => o.asked);
  return {...NOTHING, orders, short: total};
}

const BUILD = {
  order(m, item, events, act, traces) {
    return extraOrder(m, item, events, act, item.sources.find(s => s.supplier === item.supplier), traces);
  },
  second(m, item, events, act, traces) {
    const others = item.sources.filter(s => s.supplier !== item.supplier);
    if (!others.length) return no("the file has no second supplier for it");
    let best = null, why = "";
    for (const s of others) {
      // After a price rise, planned orders can move too, if the other supplier is cheaper and can still be on time.
      const cost = s.cost * (1 + rise(events, s.supplier)), transit = m.supplier[s.supplier].transit;
      const switched = item.orders.filter(o => o.status === "planned" && o.supplier !== s.supplier && rise(events, o.supplier) > 0
        && o.units >= s.minimum && shareShipped(events, s.supplier, o.due - transit) === 1
        && cost < item.sources.find(x => x.supplier === o.supplier).cost * (1 + rise(events, o.supplier))
        && act + s.lead + delay(m, events, s.supplier, o.due - transit, o.due) <= o.due)
        .map(o => ({order: o.index, supplier: s.supplier, cost}));
      const base = switched.length ? {...NOTHING, switched} : NOTHING;
      const extra = extraOrder(m, item, events, act, s, switched.length ? playItem(m, item, events, base, null, true).trace : traces);
      why = why || extra.why;
      for (const plan of [switched.length ? base : null, extra.why ? null : {...extra, switched}]) {
        if (!plan) continue;
        const total = playItem(m, item, events, plan).money.total;
        if (!best || total < best.total) best = {plan, total};
      }
    }
    return best ? best.plan : no(why);
  },
  faster(m, item, events, act, traces) {
    if (!traces.some(t => after(t, 0) > 0)) return no("nothing runs short");
    const can = item.orders.filter(o => o.status === "placed" && o.fasterDays > 0 && shareShipped(events, o.supplier, o.ships) > 0);
    if (!can.length) return no("the file has no faster freight for its placed orders");
    const open = can.filter(o => act <= askBy(m, events, o)).sort((a, b) => a.due - b.due);
    if (!open.length) return no("it's too late to change the freight");
    let plan = NOTHING, total = playItem(m, item, events, plan).money.total;
    for (const o of open) {                      // each order in turn, kept only if it pays
      const next = {...NOTHING, faster: [...plan.faster, o.index]}, t = playItem(m, item, events, next).money.total;
      if (t < total) { plan = next; total = t; }
    }
    return plan.faster.length ? plan : no("the freight would cost more than it saves");
  },
  move(m, item, events, act, traces) {
    const spare = item.lines.map((l, k) => after(traces[k], act) > 0 ? 0 : Math.min(...traces[k].end.slice(act)));
    const moves = [];
    let routes = 0;
    item.lines.forEach((line, k) => {
      let got = 0;
      if (!after(traces[k], act)) return;
      for (const v of m.moves.filter(v => v.to === line.location).sort((a, b) => a.days - b.days || a.cost - b.cost)) {
        const from = item.lines.findIndex(l => l.location === v.from);
        if (from < 0) continue;
        routes++;
        const units = wholeDown(Math.min(spare[from], wholeUp(after(traces[k], act + v.days) - got)));
        if (units <= 0) continue;
        spare[from] -= units; got += units;
        moves.push({from: v.from, to: v.to, units, leaves: act, arrives: act + v.days, cost: v.cost});
      }
    });
    return moves.length ? {...NOTHING, moves} : no(routes ? "no other location has stock to spare in time" : "the file has no route to move it");
  },
  limit(m, item, events, act, traces) {
    if (!item.limit) return no("the file doesn't allow a limit on it");
    const limits = item.lines.map((l, k) => ({location: l.location, from: act, cut: item.limit,
      to: traces[k].missed.reduce((last, x, d) => x > 0 ? d : last, -1)})).filter(l => l.to >= act);
    return limits.length ? {...NOTHING, limits} : no("nothing runs short");
  },
};

/* The last day faster freight can be asked for: before the order leaves, or while there's still that much time to save. */
function askBy(m, events, o) {
  const late = delay(m, events, o.supplier, o.ships, o.due);
  return o.ships >= 0 ? o.ships + late : o.due + late - o.fasterDays;
}

/* Try acting on every day. `full`: the last day that saves as much as any other. `last`: the last day it still pays. */
function decideBy(m, item, events, response, nothing) {
  const saved = [], net = [];
  for (let act = 0; act < m.days; act++) {
    const plan = BUILD[response](m, item, events, act, nothing.trace);
    if (plan.why) { saved.push(0); net.push(0); continue; }
    const r = playItem(m, item, events, plan).money, z = nothing.money;
    saved.push(z.loss + z.spend - r.loss - r.spend);
    net.push(z.total - r.total);
  }
  const most = Math.max(...saved), lastDay = test => saved.reduce((last, _, d) => test(d) ? d : last, -1);
  return {full: most > 0 ? lastDay(d => saved[d] >= most - 1 && net[d] > 0) : -1, last: lastDay(d => net[d] > 0.005), saved, net};
}

/* Which option is ahead, and is it clear? Clear = by at least a tenth of its own gain, and ahead in two thirds of replays. */
function verdict(options) {
  const order = options.slice().sort((a, b) => mean(b.net) - mean(a.net)), [best, next] = order;
  if (!next) return {best: best.key, clear: true};
  const by = mean(best.net) - mean(next.net), wins = best.net.filter((x, r) => x > next.net[r]).length / best.net.length;
  return {best: best.key, next: next.key, by, wins, clear: by > 0 && by >= mean(best.net) / 10 && wins >= 2 / 3};
}

function analyse(m, events, act = 0) {
  const replays = m.draws, zero = () => replays.map(() => 0), add = (a, b) => a.map((x, i) => x + b[i]);
  if (!m.asPlanned) m.asPlanned = m.items.map(item => ({
    one: playItem(m, item, PLAIN, NOTHING, null, true), many: replays.map(d => playItem(m, item, PLAIN, NOTHING, d))}));
  const items = m.items.map((item, i) => {
    const plan = m.asPlanned[i], one = playItem(m, item, events, NOTHING, null, true);
    const many = replays.map(d => playItem(m, item, events, NOTHING, d));
    const lines = item.lines.map((l, k) => ({location: l.location, first: one.first[k], lost: one.lost[k], trace: one.trace[k],
      planFirst: plan.one.first[k], planLost: plan.one.lost[k],
      chance: mean(many.map(r => +(r.first[k] >= 0))), planChance: mean(plan.many.map(r => +(r.first[k] >= 0))),
      dates: many.map(r => r.first[k]).filter(d => d >= 0)}));
    const options = [{key: "nothing", plan: NOTHING, net: zero(), sales: zero(), spend: zero(), risk: many.map(r => r.sales)}];
    const touched = one.lost.some(x => x > 0) || item.orders.some(o => o.status === "planned" && rise(events, o.supplier) > 0);
    const refused = {};
    for (const key of touched ? RESPONSES : []) {
      const built = BUILD[key](m, item, events, act, one.trace);
      let known = null;
      const dates = () => known || (known = decideBy(m, item, events, key, one));    // worked out only when asked for
      if (built.why) { refused[key] = {why: built.why, dates}; continue; }
      const played = replays.map(d => playItem(m, item, events, built, d)), alone = playItem(m, item, events, built, null, true);
      options.push({key, plan: built, dates, one: alone, risk: played.map(r => r.sales),
        net: played.map((r, j) => many[j].money.total - r.money.total),
        sales: played.map((r, j) => many[j].sales - r.sales),
        spend: played.map((r, j) => r.money.spend + r.money.stock - many[j].money.spend - many[j].money.stock)});
    }
    return {item: i, lines, one, options, refused, touched, verdict: verdict(options),
      hurt: many.map((r, j) => r.money.loss + r.money.spend - plan.many[j].money.loss - plan.many[j].money.spend),
      risk: many.map(r => r.sales), planRisk: plan.many.map(r => r.sales)};
  });
  // One response for everything, used only on the items where it pays on average. Then the best choice for each item.
  const total = (key, choose) => {
    const t = {key, items: [], net: zero(), sales: zero(), spend: zero(), risk: zero()};
    items.forEach(it => {
      const o = choose(it), use = o && o.key !== "nothing" && mean(o.net) > 0 ? o : it.options[0];
      if (use.key !== "nothing") t.items.push(it.item);
      for (const f of ["net", "sales", "spend", "risk"]) t[f] = add(t[f], use[f]);
    });
    return t;
  };
  const single = ["nothing", ...RESPONSES].map(key => total(key, it => it.options.find(o => o.key === key)));
  const each = total("each", it => it.options.find(o => o.key === it.verdict.best));
  return {items, single, each, verdict: verdict(single),
    hurt: items.reduce((a, it) => add(a, it.hurt), zero()), risk: items.reduce((a, it) => add(a, it.risk), zero()),
    planRisk: items.reduce((a, it) => add(a, it.planRisk), zero())};
}

const api = {RESPONSES, NOTHING, prepare, play, playItem, analyse, decideBy, build: BUILD, verdict, mean, at, sum,
  delay, shareShipped, demandTimes, rise, askBy};
if (typeof module !== "undefined") module.exports = api; else root.Engine = api;
})(this);
