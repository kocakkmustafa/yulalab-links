/* WEB-181: JavaScript-off Links output and Istanbul day boundary. No browser, no network. */
const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(path.resolve(__dirname, '../../index.html'), 'utf8');
const noscript = html.match(/<noscript>([\s\S]*?)<\/noscript>/)[1];
const hub = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).find(s => s.includes('const L10N = '));
const fn = name => hub.match(new RegExp('function ' + name + '\\([^)]*\\)\\{[\\s\\S]*?\\n\\}'))[0];
const { siteDate, currentDateWindow } = new Function(fn('canonicalDate') + fn('siteDate') + fn('currentDateWindow') +
  'return {siteDate,currentDateWindow};')();

test('noscript output is usable with JavaScript off: 14 languages, product + support + privacy links', () => {
  const blocks = noscript.match(/<details class="noscript-language"/g) || [];
  assert.equal(blocks.length, 14);
  assert.equal((noscript.match(/https:\/\/yulalab\.com(?:\/[\w-]+)?\/projects\/[a-z]+/g) || []).length, 14 * 7);
  assert.equal((noscript.match(/mailto:support@yulalab\.com/g) || []).length, 14);
  assert.ok(!/<script|onclick=|javascript:/i.test(noscript));
});

test('noscript output holds no time-relative content, so it stays correct after the Istanbul day turns', () => {
  // Only fixed ISO dates (the saved-registry verification date) and no store surfaces whose window can lapse.
  assert.ok(!/apps\.apple\.com|play\.google\.com|bugün|today|expires|expiresAt/i.test(noscript));
  const dates = noscript.match(/\d{4}-\d{2}-\d{2}/g) || [];
  assert.equal(dates.length, 14);
  assert.equal(new Set(dates).size, 1);
  // It is the date of the registry copy, and that day has begun in Istanbul (YL-038).
  assert.equal(dates[0], JSON.parse(fs.readFileSync(path.join(__dirname, 'portfolio-registry.json'), 'utf8')).asOf);
  assert.ok(dates[0] <= siteDate(new Date()), dates[0]);
  assert.ok(!/\bnew Date|Date\.now/.test(noscript));
});

test('Istanbul day boundary: the site date flips at 21:00Z (UTC+3), not at UTC midnight', () => {
  assert.equal(siteDate(new Date('2026-12-11T20:59:59Z')), '2026-12-11');
  assert.equal(siteDate(new Date('2026-12-11T21:00:00Z')), '2026-12-12');
  assert.equal(siteDate(new Date('2026-12-11T23:59:59Z')), '2026-12-12');
  assert.equal(siteDate(new Date('2026-12-12T00:00:00Z')), '2026-12-12');
});

test('a surface window closes exactly when the Istanbul day passes expiresAt (fail-safe, no rebuild needed)', () => {
  const inWindow = now => currentDateWindow('2026-12-01', '2026-12-11', siteDate(new Date(now)));
  assert.equal(inWindow('2026-12-11T20:59:59Z'), true);
  assert.equal(inWindow('2026-12-11T21:00:00Z'), false);
});

test('embedded fallback registry never reports a lapsed surface as current (code path is date-driven at runtime)', () => {
  assert.ok(/normaliseRegistry\(data, new Date\(\)\)/.test(hub));
  // The device date decides; only a clock before the day of the copy is lifted to that day.
  assert.ok(/const deviceDate = siteDate\(now\);\n  const asOf = deviceDate < FALLBACK_REGISTRY_META\.verifiedAt \? FALLBACK_REGISTRY_META\.verifiedAt : deviceDate;/.test(hub));
});
