const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '../static/index.html'), 'utf8');
const lines = html.split('\n');

test('index.html scripts still parse (translation strings keep their quotes)', () => {
  const scripts = [...html.matchAll(/<script(?![^>]*\bsrc=)(?![^>]*type="module")[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]).filter(s => s.trim());
  assert.ok(scripts.length > 0);
  for (const code of scripts) new vm.Script(code);
});

test('the spread-count claim is not hard-coded in any language', () => {
  const copy = lines.filter(l => /^\s*(feat2_title|tarot_p4):/.test(l));
  assert.equal(copy.length, 30);                       // 15개 언어 × 2개 문구
  for (const line of copy) assert.doesNotMatch(line, /\b28\b|28[가-힣種种]/, line.slice(0, 80));
});
