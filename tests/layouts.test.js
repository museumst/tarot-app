const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '../static/index.html'), 'utf8');
const start = html.indexOf('const CHOICE_LAYOUT');
const end = html.indexOf('function initDrawnRow(', start);
assert.ok(start > 0 && end > start);
const scope = {
  selectedSpread: null, cardCount: 3, SPREAD_LAYOUTS: { 3: 'three', 7: 'seven' },
  document: { documentElement: {} },
  getComputedStyle: () => ({ getPropertyValue: (name) => (name === '--card-w' ? '80px' : '138px') }),   // 모바일 카드 80×138
};
vm.runInNewContext(`${html.slice(start, end)}\nthis.currentLayout = currentLayout; this.HORSESHOE_LAYOUT = HORSESHOE_LAYOUT; this.CHOICE_LAYOUT = CHOICE_LAYOUT; this.layoutMetrics = layoutMetrics;`, scope);

test('each spread picks its own layout', () => {
  scope.selectedSpread = { layout: 'horseshoe' };
  scope.cardCount = 7;
  assert.equal(scope.currentLayout(), scope.HORSESHOE_LAYOUT);
  scope.selectedSpread = { layout: 'choice' };
  assert.equal(scope.currentLayout(), scope.CHOICE_LAYOUT);
  scope.selectedSpread = { name: '일반' };
  assert.equal(scope.currentLayout(), 'seven');
});

test('horseshoe has seven separate cells in five columns and keeps reading order left to right', () => {
  const layout = scope.HORSESHOE_LAYOUT;
  assert.equal(layout.length, 7);
  assert.equal(Math.max(...layout.map(([c]) => c)) + 1, 5);
  for (let i = 0; i < layout.length; i++) {
    for (let j = i + 1; j < layout.length; j++) {
      const [c1, r1] = layout[i];
      const [c2, r2] = layout[j];
      const overlap = c1 === c2 && Math.abs(r1 - r2) < 1;      // 같은 칸 세로로 한 칸 이상 떨어져야 겹치지 않는다
      assert.equal(overlap, false, `cards ${i + 1} and ${j + 1} overlap`);
    }
  }
  const cols = Array.from(layout, ([c]) => c);
  assert.deepEqual(cols, cols.slice().sort((a, b) => a - b));
});

test('layoutMetrics shrinks cards only when the layout is wider than the screen', () => {
  const four = [[0, 0], [1, 0], [2, 0], [3, 0]];
  const three = [[0, 0], [1, 0], [2, 0]];
  const wide = scope.layoutMetrics(four, 800);
  assert.equal(wide.compact, false);
  assert.equal(wide.cardW, 80);

  const narrow = scope.layoutMetrics(four, 327);              // 375px 폰: 4칸은 그대로면 넘친다
  assert.equal(narrow.compact, true);
  assert.ok(4 * narrow.unitX <= 327, `4 columns need ${4 * narrow.unitX}px`);
  assert.equal(narrow.cardH, Math.round(narrow.cardW * 190 / 110));
  assert.ok(narrow.cardW < 80);

  assert.equal(scope.layoutMetrics(three, 327).compact, false);
  assert.equal(scope.layoutMetrics(three, 0).compact, false);  // 폭을 모르면 줄이지 않는다
});
