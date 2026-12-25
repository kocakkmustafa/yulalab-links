/* YL-023: Links contract. Real inline hub script in an isolated VM; no browser, no network, no provider.
   (1) an unknown, removed, malformed or odd link ends on a working hub page or a real product page, never elsewhere;
   (2) a bad registry answer keeps the safe snapshot;
   (3) a store button exists only for a verified, current store surface, for every product and platform. */
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

const repo = path.resolve(__dirname, '../..');
const html = fs.readFileSync(path.join(repo, 'index.html'), 'utf8');
const registry = JSON.parse(fs.readFileSync(path.join(__dirname, 'portfolio-registry.json'), 'utf8'));
const inline = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).find(s => s.includes('const L10N = '));
const PAGE = {holding: 'pg-holding', braavolabs: 'pg-bl', bl: 'pg-bl', lifeos: 'pg-lo', lo: 'pg-lo', lissom: 'pg-lissom', li: 'pg-lissom',
  jablab: 'pg-jablab', jb: 'pg-jablab', gravita: 'pg-gravita', gr: 'pg-gravita', ostinato: 'pg-ostinato', os: 'pg-ostinato',
  choreia: 'pg-choreia', ch: 'pg-choreia', yulalab: 'pg-holding'};
const ORIGIN = 'https://links.yulalab.com';
// The clock follows the vendored registry, so a renewed copy needs no edit here: the day it was generated for,
// and the day after its last surface or claim expires.
const day = (date, n) => new Date(Date.parse(date + 'T09:00:00Z') + n * 864e5).toISOString().slice(0, 10);
const TODAY = registry.asOf, LAST = registry.products.flatMap(p => [...p.surfaces, ...p.claims]).map(i => i.expiresAt).sort().at(-1);
const IN_WINDOW = `${TODAY}T09:00:00Z`, AFTER_EXPIRY = `${day(LAST, 1)}T09:00:00Z`;

function boot({search = '', hash = '', clock = IN_WINDOW} = {}) {
  const pages = new Map(), writes = [], windowListeners = {};
  let location = new URL(ORIGIN + '/' + search + hash);
  const app = {id: 'app', text: '', focus() {}, querySelector() { return {textContent: ''}; },
    set innerHTML(value) {
      this.text = value; pages.clear();
      for (const m of value.matchAll(/<section id="pg-([^"]+)"[\s\S]*?(?=<section id="pg-|$)/g)) {
        const page = {id: 'pg-' + m[1], html: m[0], active: false, contains: () => false, querySelectorAll: () => [],
          classList: {add() { page.active = true; }, remove() { page.active = false; }}};
        pages.set(page.id, page);
      }
    },
    get innerHTML() { return this.text; }};
  const doc = {documentElement: {lang: 'tr', dir: 'ltr', dataset: {}, style: {}, classList: {toggle() {}}}, title: '', activeElement: null,
    getElementById: id => id === 'app' ? app : pages.get(id) || null,
    querySelector: s => s === '.page.active' ? [...pages.values()].find(p => p.active) || null : {content: ''},
    querySelectorAll: s => s === '.page' ? [...pages.values()] : [], addEventListener() {}};
  const history = {pushState(s, t, url) { writes.push(String(url)); location = new URL(url, location); },
    replaceState(s, t, url) { writes.push(String(url)); location = new URL(url, location); }};
  const window = {get location() { return location; }, scrollX: 0, scrollY: 0, scrollTo() {},
    matchMedia: () => ({matches: false, addEventListener() {}}), addEventListener(n, f) { (windowListeners[n] ||= []).push(f); }};
  class FixedDate extends Date { constructor(...a) { super(...(a.length ? a : [clock])); } static now() { return Date.parse(clock); } }
  let resolveFetch; const fetchResult = new Promise(r => { resolveFetch = r; });
  const ctx = {window, document: doc, history, localStorage: {getItem: () => null, setItem() {}}, sessionStorage: {getItem: () => null, setItem() {}},
    URL, URLSearchParams, Intl, Date: FixedDate, Set, Map, TextEncoder, Uint8Array, Blob, crypto: {getRandomValues: b => b.fill(17)},
    matchMedia: window.matchMedia, navigator: {languages: ['tr'], language: 'tr', sendBeacon: () => true},
    AbortSignal: {timeout: () => ({})}, fetch: () => fetchResult, console};
  const code = inline.replace(/\}\)\(\);\s*$/, 'globalThis.hub={get models(){return PRODUCT_MODELS;},get state(){return registrySyncState;},FALLBACK_REGISTRY};})();');
  vm.createContext(ctx); vm.runInContext(code, ctx, {timeout: 1500});
  const response = (data, {type = 'application/json', ok = true} = {}) => resolveFetch({ok, status: ok ? 200 : 503,
    headers: {get: () => type}, text: () => Promise.resolve(typeof data === 'string' ? data : JSON.stringify(data))});
  return {hub: ctx.hub, app, pages, writes, response, windowListeners,
    get location() { return location; }, setHash(h) { location = new URL(ORIGIN + '/' + search + h); for (const f of windowListeners.hashchange || []) f(); },
    active: () => [...pages.values()].filter(p => p.active).map(p => p.id)};
}
const flush = () => new Promise(r => setImmediate(r));
const clone = () => JSON.parse(JSON.stringify(registry));
const hrefs = text => [...text.matchAll(/href="([^"]*)"/g)].map(m => m[1].replace(/&amp;/g, '&'));
const STORE = /^https:\/\/(?:apps\.apple\.com|play\.google\.com)\//;

/* ---------- 1. routing: nothing leads away or to a wrong product ---------- */
const hashes = ['', '#', '#holding', '#unknown', '#burunfarki', '#bf', '#burunfark', '#constructor', '#__proto__', '#toString', '#hasOwnProperty', '#valueOf',
  '#LIFEOS', '#LifeOS', '#Lo', '#lifeos/', '#lifeos?x=1', '#lifeos%20', '#%6Cifeos', '#%E0%A4%A', '#lifeos#braavolabs', '#/lifeos',
  '#//evil.example', '#https://evil.example', '#https%3A%2F%2Fevil.example', '#javascript:alert(1)', '#data:text/html,x', '#..%2F..%2Fetc',
  '#' + 'a'.repeat(5000), '#lifeos\u0000', '#‮lifeos', '#holding/../lifeos'];
for (const hash of hashes) {
  test(`hash ${JSON.stringify(hash.slice(0, 40))}: exactly one working page, no navigation away`, () => {
    const b = boot({hash});
    const known = b.location.hash.slice(1).toLowerCase(); // the URL parser's own normal form
    const want = Object.hasOwn(PAGE, known) ? PAGE[known] : 'pg-holding';
    assert.deepEqual(b.active(), [want]);
    assert.equal(b.location.origin, ORIGIN);
    assert.equal(b.location.pathname, '/');
    assert.ok(b.writes.length === 0 || b.writes.every(w => !/^(?:[a-z]+:)?\/\//i.test(w)), 'no absolute history target');
    for (const [target, page] of [['#unknown', 'pg-holding'], ['#constructor', 'pg-holding'], ['#BF', 'pg-holding'], ['#lifeos', 'pg-lo'], ['#OS', 'pg-ostinato']]) {
      b.setHash(target);
      assert.deepEqual(b.active(), [page], `${target}: the expected page, and only it, stays visible`);
    }
  });
}

test('no anchor or script can send a visitor off the hub except to an allowlisted https host', () => {
  const b = boot({hash: '#lifeos'});
  const allowed = new Set(['yulalab.com', 'braavolabs.com', 'apps.apple.com', 'play.google.com', 'x.com', 'instagram.com', 'www.instagram.com']);
  for (const href of hrefs(b.app.innerHTML)) {
    if (href.startsWith('#') || href === 'mailto:support@yulalab.com') continue;
    const u = new URL(href);
    assert.equal(u.protocol, 'https:', href);
    assert.ok(allowed.has(u.hostname), `unlisted host ${u.hostname}`);
  }
  assert.ok(!/window\.open\(|location\s*\.\s*(?:href|assign|replace)\s*=|location\.(?:assign|replace)\(|http-equiv="refresh"/i.test(inline + html.replace(/<script>[\s\S]*?<\/script>/g, '')));
});

const queries = ['?lang=zz', '?lang=//evil.example', '?lang=https://evil.example', '?lang=EN', '?lang=en&lang=de', '?next=https://evil.example', '?redirect=//evil.example',
  '?url=%2F%2Fevil.example', '?returnTo=javascript:alert(1)', '?lang=%E0%A4%A', '?utm_source=%3Cscript%3E', '?' + 'q=1&'.repeat(500)];
for (const search of queries) {
  test(`query ${JSON.stringify(search.slice(0, 40))}: never reflected into a link, never a redirect`, () => {
    const b = boot({search, hash: '#lifeos'});
    assert.deepEqual(b.active(), ['pg-lo']);
    assert.equal(b.location.origin, ORIGIN);
    assert.ok(!/evil\.example/.test(b.app.innerHTML), 'query value must not appear in markup');
    assert.ok(hrefs(b.app.innerHTML).every(h => !/evil\.example/.test(h)));
    assert.equal(b.location.pathname, '/');
  });
}

/* Static short links: the hosting rules (exact match, local target) are already pinned by url-matrix-contract.py;
   here the hub side of every target and the nested/encoded/case variants of the rule table. */
test('every short-link target resolves to its own product page, and variants never match a rule', () => {
  const rules = Object.fromEntries(fs.readFileSync(path.join(repo, '_redirects'), 'utf8').trim().split('\n').map(l => l.split(/\s+/)).map(([s, d]) => [s, d]));
  assert.equal(Object.keys(rules).length, 16);
  for (const [source, dest] of Object.entries(rules)) {
    assert.match(dest, /^\/#[a-z]+$/);
    const b = boot({hash: dest.slice(1)});
    assert.deepEqual(b.active(), [PAGE[source.slice(1)]], source);
    for (const variant of [source.toUpperCase(), source + '/', source + '//', '/' + source, source + '/x', source + '%2F', source.replace('/', '/%2e%2e/'),
      source + '?next=//evil.example', '//' + source.slice(1), source + '.html', source + '%00']) {
      assert.ok(!Object.hasOwn(rules, variant), `${variant} is not a literal rule (what the host does with such a variant is a live read, not proven here)`);
    }
  }
  for (const gone of ['/burunfarki', '/burunfark', '/bf']) assert.ok(!Object.hasOwn(rules, gone));
});

/* ---------- 2. bad registry answers keep the safe snapshot ---------- */
const badAnswers = {
  'malformed JSON': ['{"products":', {}],
  'HTML challenge page': ['<!doctype html><title>x</title>', {}],
  'wrong content type': [registry, {type: 'text/html'}],
  'HTTP error': [registry, {ok: false}],
  'products missing': [{}, {}],
  'product set incomplete': [Object.assign(clone(), {products: clone().products.slice(1)}), {}],
};
for (const [name, [data, options]] of Object.entries(badAnswers)) {
  test(`registry ${name}: stays on the embedded snapshot`, async () => {
    const b = boot({hash: '#lifeos'}); b.response(data, options); await flush();
    assert.equal(b.hub.state, 'fallback');
    assert.deepEqual(b.active(), ['pg-lo']);
    assert.equal(b.hub.models.length, 7);
  });
}
test('registry with a foreign or non-https store URL is refused as a whole (fail closed)', async () => {
  for (const [slug, kind, url] of [['lifeos', 'ios', 'https://evil.example/app/id1'], ['lifeos', 'ios', 'http://apps.apple.com/app/id6771527233'],
    ['lifeos', 'ios', 'https://user:pw@apps.apple.com/app/id6771527233'], ['ostinato', 'ios', 'javascript:alert(1)'], ['lifeos', 'android', 'https://apps.apple.com/app/id1']]) {
    const data = clone(), p = data.products.find(x => x.slug === slug);
    p.surfaces.find(s => s.kind === kind).url = url; p.surfaces.find(s => s.kind === kind).status = 'live';
    const b = boot({hash: '#lifeos'}); b.response(data); await flush();
    assert.equal(b.hub.state, 'fallback', url);
    assert.ok(!b.app.innerHTML.includes('evil.example'));
  }
});

// A store address carries the number of the app. The right store with the number of another app is a wrong product.
test('a store address with the number of another app is refused as a whole, whoever that app belongs to', async () => {
  for (const [slug, kind, url] of [
    ['lifeos', 'ios', 'https://apps.apple.com/app/id1'], ['lifeos', 'ios', 'https://apps.apple.com/app/id6794717868'],
    ['lifeos', 'ios', 'https://apps.apple.com/app/id67715272331'], ['lifeos', 'ios', 'https://apps.apple.com/developer/id6771527233'],
    ['lifeos', 'ios', 'https://apps.apple.com/app/id1?x=/app/id6771527233'], ['lifeos', 'ios', 'https://apps.apple.com/'],
    ['lifeos', 'ios', 'https://apps.apple.com:8443/app/id6771527233'],
    ['ostinato', 'ios', 'https://apps.apple.com/app/id6771527233'], ['braavolabs', 'ios', 'https://apps.apple.com/us/app/braavolabs/id6771527233'],
    ['lifeos', 'android', 'https://play.google.com/store/apps/details?id=com.example.other'],
    ['lifeos', 'android', 'https://play.google.com/store/apps/details?id=com.example.other&id=com.mustafakaankocak.lifeos'],
    ['lifeos', 'android', 'https://play.google.com/store/apps/developer?id=com.mustafakaankocak.lifeos']]) {
    const data = clone(), s = data.products.find(x => x.slug === slug).surfaces.find(x => x.kind === kind);
    s.url = url; s.status = 'live';
    const b = boot(); b.response(data); await flush();
    assert.equal(b.hub.state, 'fallback', url);
    assert.deepEqual(renderedStores(b.hub), expectedStores(registry, TODAY), url);
  }
});

test('a closed test of the Play store never becomes a public store link', async () => {
  const data = clone(), s = data.products.find(x => x.slug === 'lifeos').surfaces.find(x => x.kind === 'android');
  Object.assign(s, {url: 'https://play.google.com/apps/testing/com.mustafakaankocak.lifeos', status: 'live', verifiedAt: TODAY, expiresAt: day(TODAY, 30)});
  const b = boot(); b.response(data); await flush();
  assert.equal(b.hub.state, 'fallback');
  assert.ok(!Object.values(renderedStores(b.hub)).some(url => /testing/.test(url || '')));
});

test('the same app under another country, name or language of the store is still accepted', async () => {
  for (const [slug, kind, url] of [['lifeos', 'ios', 'https://apps.apple.com/tr/app/lifeos-personal-life-tracker/id6771527233'],
    ['lifeos', 'ios', 'https://apps.apple.com/app/id6771527233?l=tr'], ['ostinato', 'ios', 'https://apps.apple.com/de/app/id6794717868'],
    ['lifeos', 'ios', 'https://apps.apple.com/US/app/id6771527233/'],
    ['lifeos', 'android', 'https://play.google.com/store/apps/details?id=com.mustafakaankocak.lifeos&hl=tr']]) {
    const data = clone(), s = data.products.find(x => x.slug === slug).surfaces.find(x => x.kind === kind);
    Object.assign(s, {url, status: 'live', verifiedAt: TODAY, expiresAt: day(TODAY, 30)});
    const b = boot(); b.response(data); await flush();
    assert.equal(b.hub.state, 'network', url);
    assert.equal(renderedStores(b.hub)[`${slug}/${kind}`], url);
  }
});

/* ---------- a wrong clock, a product that is gone ---------- */
test('a device clock before the day of the copy still opens the page, with the same store links as on that day', async () => {
  for (const clock of [`${day(TODAY, -1)}T09:00:00Z`, '2026-12-03T09:00:00Z', '2020-01-01T00:00:00Z', '1970-01-01T00:00:00Z']) {
    const b = boot({clock, hash: '#lifeos'});
    assert.deepEqual(b.active(), ['pg-lo'], clock);
    assert.deepEqual(renderedStores(b.hub), expectedStores(registry, TODAY), clock);
    b.response(clone()); await flush();
    assert.equal(b.hub.state, 'network', clock);
    assert.deepEqual(b.active(), ['pg-lo'], clock);
  }
});

test('with a clock that stands too early, the day of the read registry decides what has expired and what is new', async () => {
  const late = day(LAST, 9);
  for (const clock of ['2020-01-01T00:00:00Z', IN_WINDOW]) {
    // Everything in it ended before its own day: no store link is shown as current any more.
    const old = boot({clock}); old.response({...clone(), asOf: late}); await flush();
    assert.equal(old.hub.state, 'network', clock);
    assert.deepEqual(Object.values(renderedStores(old.hub)).filter(Boolean), [], clock);
    // An entry newer than the copy is taken, so a store link that was withdrawn goes away.
    const data = {...clone(), asOf: day(TODAY, 3)}, p = data.products.find(x => x.slug === 'ostinato');
    p.updatedAt = data.asOf; p.surfaces = p.surfaces.filter(s => s.kind !== 'ios');
    const b = boot({clock}); b.response(data); await flush();
    assert.equal(b.hub.state, 'network', clock);
    assert.ok(!renderedStores(b.hub)['ostinato/ios'], clock);
  }
});

test('going back to a product that was archived meanwhile ends on the hub, address and page agree', async () => {
  const data = clone(); data.products.find(p => p.slug === 'choreia').lifecycle = 'archived';
  const b = boot({hash: '#ostinato'}); b.response(data); await flush();
  assert.equal(b.hub.state, 'network');
  assert.deepEqual(b.active(), ['pg-ostinato']);
  b.setHash('#choreia');
  assert.deepEqual(b.active(), ['pg-holding']);
  assert.equal(b.location.hash, '');
});

/* ---------- 3. no fake store button ---------- */
// The clock above follows the registry, so a wrong date in it must be caught here: no verification lasts longer than 60 days.
test('every surface was verified by asOf, is still valid the day after, and lasts at most 60 days', () => {
  for (const p of registry.products) for (const s of p.surfaces) {
    assert.ok(s.verifiedAt <= TODAY && s.expiresAt > day(TODAY, 1), `${p.slug}/${s.kind}: ${s.verifiedAt} to ${s.expiresAt}`);
    assert.ok(s.expiresAt <= day(s.verifiedAt, 60), `${p.slug}/${s.kind}: window longer than 60 days`);
  }
});

const PLATFORMS = ['ios', 'android'];
const expectedStores = (data, today) => {
  const out = {};
  for (const p of data.products) for (const kind of PLATFORMS) {
    const s = p.surfaces.find(x => x.kind === kind);
    const current = s && (s.status === 'live' || s.status === 'beta') && s.url && s.verifiedAt <= today && today <= s.expiresAt;
    out[`${p.slug}/${kind}`] = current ? s.url : null;
  }
  return out;
};
const renderedStores = hub => Object.fromEntries(hub.models.flatMap(m => PLATFORMS.map(k => [`${m.slug}/${k}`, m.stores[k]])));

test('every product x platform: the rendered store link equals the verified registry surface, or is absent', () => {
  const b = boot();
  const want = expectedStores(registry, TODAY);
  assert.equal(Object.keys(want).length, 14);
  assert.deepEqual(renderedStores(b.hub), want);
  const shown = hrefs(b.app.innerHTML).filter(h => STORE.test(h));
  assert.ok(shown.length > 0 && shown.every(h => Object.values(want).includes(h)), 'no store link beyond the registry');
  for (const p of registry.products) { // each link sits on its own product page, and every verified link is present there
    const own = PLATFORMS.map(k => want[`${p.slug}/${k}`]).filter(Boolean);
    assert.deepEqual(hrefs(b.pages.get(PAGE[p.slug]).html).filter(h => STORE.test(h)).sort(), [...new Set(own)].sort(), `${p.slug}: store links on its page`);
  }
});

test('a valid network answer is accepted (state network) and renders the same verified store links', async () => {
  const b = boot(); b.response(clone()); await flush();
  assert.equal(b.hub.state, 'network');
  assert.deepEqual(renderedStores(b.hub), expectedStores(registry, TODAY));
});

test('research products and a lifeos android "coming-soon" never show a store link', () => {
  const b = boot();
  for (const slug of ['gravita', 'lissom', 'jablab', 'choreia']) {
    const m = b.hub.models.find(x => x.slug === slug);
    assert.deepEqual({...m.stores}, {ios: null, android: null}); assert.deepEqual({...m.storeStates}, {ios: 'unlisted', android: 'unlisted'});
  }
  const life = b.hub.models.find(x => x.slug === 'lifeos');
  assert.equal(life.stores.android, null); assert.equal(life.storeStates.android, 'coming-soon');
  const page = b.pages.get('pg-lo').html;
  assert.ok(!page.includes('play.google.com') && !/aria-label="Google Play"/.test(page));
});

test('after every surface expires no store link remains anywhere (offline snapshot and network answer)', async () => {
  const off = boot({clock: AFTER_EXPIRY}); await flush();
  assert.ok(Object.values(renderedStores(off.hub)).every(v => v === null));
  assert.ok(hrefs(off.app.innerHTML).every(h => !STORE.test(h)));
  const net = boot({clock: AFTER_EXPIRY}); net.response(clone()); await flush();
  assert.ok(Object.values(renderedStores(net.hub)).every(v => v === null));
  assert.ok(hrefs(net.app.innerHTML).every(h => !STORE.test(h)));
});

test('for each surface: status, url and date mutations remove exactly that button', async () => {
  const base = expectedStores(registry, TODAY);
  const cases = [];
  for (const p of registry.products) for (const s of p.surfaces) if (PLATFORMS.includes(s.kind)) cases.push([p.slug, s.kind]);
  assert.ok(cases.length >= 3);
  for (const [slug, kind] of cases) {
    for (const [label, mutate] of [['coming-soon', s => { s.status = 'coming-soon'; }], ['expired', s => { s.verifiedAt = s.expiresAt = day(TODAY, -1); }],
      ['no url', s => { s.url = ''; s.status = 'coming-soon'; }], ['verified in the future', s => { s.verifiedAt = day(TODAY, 1); }]]) {
      const data = clone(); mutate(data.products.find(p => p.slug === slug).surfaces.find(s => s.kind === kind));
      const b = boot(); b.response(data); await flush();
      assert.equal(b.hub.state === 'network', label !== 'verified in the future', `${label}: accepted answers must reach the network path`);
      if (b.hub.state !== 'network') { assert.deepEqual(renderedStores(b.hub), base, `${label}: refused answer keeps the snapshot`); continue; }
      const got = renderedStores(b.hub);
      assert.equal(got[`${slug}/${kind}`], null, `${slug}/${kind} ${label}`);
      for (const key of Object.keys(base)) if (key !== `${slug}/${kind}`) assert.equal(got[key], base[key], `${key} untouched by ${label}`);
      assert.ok(!hrefs(b.app.innerHTML).includes(base[`${slug}/${kind}`]), `${slug}/${kind} ${label}: link gone from the markup`);
    }
  }
});

const ALLOWLISTED = new Set(['braavolabs/ios', 'lifeos/ios', 'lifeos/android', 'ostinato/ios']);
test('a store surface cannot be invented for a product or platform the registry does not verify', async () => {
  for (const slug of ['gravita', 'lissom', 'jablab', 'choreia', 'lifeos', 'ostinato', 'braavolabs']) for (const kind of PLATFORMS) {
    if (ALLOWLISTED.has(`${slug}/${kind}`)) continue; // the registry may legitimately fill these (host-level allowlist)
    const data = clone(), p = data.products.find(x => x.slug === slug);
    p.surfaces = p.surfaces.filter(s => s.kind !== kind);
    p.surfaces.push({kind, url: kind === 'ios' ? 'https://apps.apple.com/app/id1' : 'https://play.google.com/store/apps/details?id=x', status: 'live',
      source: 'x', verifiedAt: TODAY, expiresAt: day(TODAY, 30)});
    const b = boot(); b.response(data); await flush();
    // Hosts are allowlisted per product and platform: an unlisted pair is refused, so the snapshot (no link) stays.
    assert.equal(renderedStores(b.hub)[`${slug}/${kind}`], null, `${slug}/${kind}`);
  }
});

test('no two products share one store URL, and each embedded store URL equals the vendored registry', () => {
  const urls = registry.products.flatMap(p => p.surfaces.filter(s => s.url && PLATFORMS.includes(s.kind)).map(s => [p.slug, s.url]));
  assert.equal(new Set(urls.map(u => u[1])).size, urls.length);
  const b = boot();
  for (const m of b.hub.models) for (const kind of PLATFORMS) {
    const reg = registry.products.find(p => p.slug === m.slug).surfaces.find(s => s.kind === kind);
    if (m.stores[kind]) assert.equal(m.stores[kind], new URL(reg.url).href);
  }
});
