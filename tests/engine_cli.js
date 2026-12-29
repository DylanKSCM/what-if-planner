/* Runs the page's own engine for the Python tests: cases as JSON on stdin, results as JSON on stdout. */
const E = require("../page/engine.js");
const {cases} = JSON.parse(require("fs").readFileSync(0, "utf8"));
const lines = r => ({lost: r.lost, first: r.first, sales: r.sales, loss: r.money.loss, spend: r.money.spend, stock: r.money.stock});
process.stdout.write(JSON.stringify(cases.map(c => {
  if (c.verdict) return E.verdict(c.verdict);
  const m = E.prepare(c.data), act = c.act || 0, r = E.analyse(m, c.events, act);
  const out = {
    verdict: r.verdict, risk: r.risk, planRisk: r.planRisk,
    single: r.single.map(s => ({key: s.key, items: s.items, net: E.mean(s.net), sales: E.mean(s.sales)})),
    each: {items: r.each.items, net: E.mean(r.each.net)},
    items: r.items.map(it => ({verdict: it.verdict, one: lines(it.one),
      lines: it.lines.map(l => ({location: l.location, chance: l.chance, planChance: l.planChance, first: l.first, planFirst: l.planFirst})),
      options: it.options.map(o => ({key: o.key, plan: o.plan, net: E.mean(o.net), one: o.one && lines(o.one)})),
      refused: Object.fromEntries(Object.entries(it.refused).map(([k, v]) => [k, v.why]))})),
  };
  // Some replays in full, with the draws they used, so another simulation can repeat them.
  out.replays = (c.replays || []).map(n => ({draw: m.draws[n],
    items: m.items.map((item, i) => r.items[i].options.map(o => ({key: o.key, ...lines(E.playItem(m, item, c.events, o.plan, m.draws[n]))})))}));
  // The plan for every possible day of acting, and the two dates.
  if (c.scan) out.scan = m.items.flatMap((item, i) => r.items[i].touched ? E.RESPONSES.map(key => {
    const d = E.decideBy(m, item, c.events, key, r.items[i].one);
    const plans = Array.from({length: m.days}, (_, a) => E.build[key](m, item, c.events, a, r.items[i].one.trace));
    return {item: i, key, full: d.full, last: d.last, plans: plans.map(p => p.why ? null : p)};
  }) : []);
  return out;
})));
