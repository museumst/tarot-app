const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../static/share.js'), 'utf8');

function makeScope(readingText) {
  const drawn = [];
  const ctx = {
    measureText: text => ({ width: text.length * 20 }),
    createRadialGradient: () => ({ addColorStop() {} }),
    fillRect() {}, beginPath() {}, arc() {}, fill() {}, drawImage() {},
    fillText: text => drawn.push(text),
  };
  const canvas = { getContext: () => ctx };
  const scope = { document: { createElement: () => canvas }, Image: function () {} };
  vm.runInNewContext(source, scope);
  return { scope, canvas, drawn };
}

test('shared image grows to include the full reading without a promo tagline', async () => {
  const { scope, canvas, drawn } = makeScope();
  const reading = Array.from({ length: 120 }, (_, i) => `Paragraph ${i}: a complete tarot interpretation.`).join('\n') + '\nLAST_LINE';
  const result = await scope.UltraShare.buildCanvas({ question: 'Which option should I choose?', cards: [], body: reading });

  assert.equal(result, canvas);
  assert.ok(canvas.height > 1350);
  assert.ok(drawn.includes('LAST_LINE'));
  assert.ok(drawn.includes('ultratarot.com'));
  assert.ok(!drawn.some(text => String(text).includes('무료 2회')));
});

test('extra blank lines in the reading text are collapsed and card names are drawn', async () => {
  const { scope, canvas, drawn } = makeScope();
  // 카드 이미지는 로드하지 않는다(테스트 환경에 Image 로더가 없으므로 이미지 없는 카드로 이름만 확인)
  scope.Image = function () { const im = this; setTimeout(() => im.onerror && im.onerror(), 0); };
  await scope.UltraShare.buildCanvas({
    question: '',
    cards: [{ image_file: 'a.webp', name: '운명의 바퀴' }, { image_file: 'b.webp', name: 'A Very Long Card Name Here' }],
    body: 'first\n\n\n\nsecond',
  });
  assert.ok(drawn.includes('운명의 바퀴'));
  assert.ok(drawn.includes('A Very Lo…'));                       // 10자 초과는 줄임표
  assert.ok(drawn.indexOf('first') + 2 === drawn.indexOf('second'));   // 빈 줄은 한 줄만 남는다
  assert.ok(canvas.height >= 1350);
});

test('both pages load the shared share script', () => {
  for (const file of ['index.html', 'saved-readings.html']) {
    const html = fs.readFileSync(path.join(__dirname, '../static', file), 'utf8');
    assert.match(html, /<script src="\/static\/share\.js\?v=\d+"><\/script>/, file);
  }
});

test('saved image file name carries the local date and time (YYMMDD_HHMM)', () => {
  const { scope } = makeScope();
  assert.equal(scope.UltraShare.fileName(new Date(2026, 11, 14, 17, 33)), 'ultratarot_261214_1733.jpg');
  assert.equal(scope.UltraShare.fileName(new Date(2027, 0, 5, 9, 7)), 'ultratarot_270105_0907.jpg');
});
