// Checks the matching and flagging logic against the built-in examples.
// Run with: npm install && npm test
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const dom = new JSDOM(html, { runScripts: 'dangerously', pretendToBeVisual: true });
const T = dom.window.__test;

let failed = 0;
function check(name, got, want) {
  const ok = Math.abs(got - want) < 0.005;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}: got ${got}, expected ${want}`);
  if (!ok) failed++;
}
function run(po, inv) { return T.compare(T.parse(po), T.parse(inv)); }

// 1. Packaging supplier: four problems on the invoice
const pack = run(T.PRESETS.pack.po, T.PRESETS.pack.inv);
check('packaging: amount to question', pack.risk, 90.30);
check('packaging: invoice total', pack.billed, 1024.10);
check('packaging: PO value', pack.poTotal, 933.80);
check('packaging: lines matched', pack.rows.filter(r => r.p).length, 5);

// 2. Bakery order: clean invoice, nothing should be flagged
const bakery = run(T.PRESETS.bakery.po, T.PRESETS.bakery.inv);
check('bakery: amount to question', bakery.risk, 0);
check('bakery: lines matched', bakery.rows.filter(r => r.p).length, 4);

// 3. Emailed bill after the AI step has turned it into a table
const aiTable = `Item                  Qty   Price    Amount
16oz kraft hot cups   30    43.50    1305.00
Lids for 16 oz cups   12    18.50    222.00
Delivery fee          1     25.00    25.00
Total                                1552.00`;
const email = run(T.PRESETS.email.po, aiTable);
check('emailed bill: amount to question', email.risk, 100);
check('emailed bill: PO lines not billed', email.missing.length, 1);

// 4. Free text with no table should produce no line items
check('free text: items found by rules', T.parse(T.PRESETS.email.inv).items.length, 0);

console.log(failed ? `\n${failed} check(s) failed` : '\nAll checks passed');
process.exit(failed ? 1 : 0);
