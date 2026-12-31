'use strict';
// Small faint text must keep 4.5:1 (WCAG 2.2, 1.4.3) on every ground it stands on, in both themes.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(path.join(__dirname, '..', '..', 'index.html'), 'utf8');

function one(pattern, what) {
  const found = pattern.exec(html);
  assert.ok(found, `not found in index.html: ${what}`);
  return found[1];
}

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const luminance = (colour) => colour
  .map((v) => v / 255)
  .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
function ratio(text, ground, opacity) {
  const shown = text.map((v, i) => v * opacity + ground[i] * (1 - opacity));
  const [high, low] = [luminance(shown), luminance(ground)].sort((a, b) => b - a);
  return (high + 0.05) / (low + 0.05);
}

const opacities = {
  'address card line': one(/\.sb-url-sub\{[^}]*?opacity:([\d.]+)/, '.sb-url-sub'),
  'address card line of a product': one(/class="sb-url-sub" style="opacity:([\d.]+)"/, 'inline sb-url-sub'),
  'footer link': one(/\.sb-foot a\{[^}]*?opacity:([\d.]+)/, '.sb-foot a'),
};

// The two grounds of the home page: the card and the footer are ink with the page colour as text.
const themes = {
  light: [one(/--links-bg:(#[0-9A-Fa-f]{6})/, 'light --links-bg'), one(/--links-ink:(#[0-9A-Fa-f]{6})/, 'light --links-ink')],
  dark: [
    one(/:root\[data-theme="dark"\]\{--links-bg:(#[0-9A-Fa-f]{6})/, 'dark --links-bg'),
    one(/:root\[data-theme="dark"\]\{--links-bg:#[0-9A-Fa-f]{6};--links-ink:(#[0-9A-Fa-f]{6})/, 'dark --links-ink'),
  ],
};
const products = [...html.matchAll(/key:'[\w-]+',\s*color:'(#[0-9A-Fa-f]{6})'/g)].map((m) => m[1]);

test('the faint text is readable on the home page in both themes', () => {
  for (const [theme, [page, ink]] of Object.entries(themes)) {
    for (const what of ['address card line', 'footer link']) {
      const got = ratio(rgb(page), rgb(ink), Number(opacities[what]));
      assert.ok(got >= 4.5, `${theme}, ${what}: ${got.toFixed(2)}:1`);
    }
  }
});

test('the faint text is readable on every product colour', () => {
  assert.ok(products.length >= 7, `product colours found: ${products.length}`);
  for (const colour of products) {
    for (const what of ['address card line of a product', 'footer link']) {
      const got = ratio(rgb('#0A0A0A'), rgb(colour), Number(opacities[what]));
      assert.ok(got >= 4.5, `${colour}, ${what}: ${got.toFixed(2)}:1`);
    }
  }
});

// The tiles without a link are striped. The stripe is see-through, so the tile needs a solid colour of its own under it:
// without one the colour of the frame behind (the ink) shows through every second stripe.
test('the text on a striped tile is readable against the darkest stripe, in both themes', () => {
  const rules = [...html.matchAll(/\.sb-(?:tile|platbtn)\.soon(?::hover)?\{([^}]*)\}/g)].map((m) => m[1])
    .filter((body) => body.includes('repeating-linear-gradient'));
  assert.ok(rules.length >= 3, `striped rules found: ${rules.length}`);
  const subtle = {
    light: one(/:root\{--links-bg:[^}]*--links-subtle:(#[0-9A-Fa-f]{6})/, 'light --links-subtle'),
    dark: one(/:root\[data-theme="dark"\]\{[^}]*--links-subtle:(#[0-9A-Fa-f]{6})/, 'dark --links-subtle'),
  };
  const [stripeAlpha] = [Number(one(/rgba\(10,10,10,(\.\d+)\) 8px/, 'stripe alpha'))];
  for (const body of rules) {
    const solid = /16px\)\s*var\(--bg\)\s*;/.test(body);
    for (const [theme, [page, ink]] of Object.entries(themes)) {
      const under = rgb(solid ? page : ink);
      const stripe = under.map((v, i) => rgb('#0A0A0A')[i] * stripeAlpha + v * (1 - stripeAlpha));
      for (const ground of [rgb(page), stripe]) {
        const got = ratio(rgb(subtle[theme]), ground, 1);
        assert.ok(got >= 4.5, `${theme}, striped tile: ${got.toFixed(2)}:1`);
      }
    }
  }
});

// Pointed at, a store button turns ink with the page colour as text: its second line has to turn with it.
test('the second line of a store button stays readable while it is pointed at, in both themes', () => {
  const muted = {
    light: one(/:root\{--links-bg:[^}]*--links-muted:(#[0-9A-Fa-f]{6})/, 'light --links-muted'),
    dark: one(/:root\[data-theme="dark"\]\{[^}]*--links-muted:(#[0-9A-Fa-f]{6})/, 'dark --links-muted'),
  };
  one(/(\.sb-platbtn:hover\{background:var\(--ink\);color:var\(--bg\)\})/, 'hover rule of the button');
  const follows = /\.sb-platbtn:hover \.sb-platbtn-s\{color:inherit\}/.test(html);
  for (const [theme, [page, ink]] of Object.entries(themes)) {
    const got = ratio(rgb(follows ? page : muted[theme]), rgb(ink), 1);
    assert.ok(got >= 4.5, `${theme}, second line on hover: ${got.toFixed(2)}:1`);
  }
});

// A focus ring is drawn in the element's own text colour. Where that colour is the ground around it, the ring is lost
// (WCAG 2.2, 1.4.11: 3:1).
test('the focus ring shows on the filled cards, the tiles and the language and theme choice', () => {
  assert.match(html, /\.sb-url:focus-visible,\.sb-prod:focus-visible[^{]*\{outline-color:var\(--links-ink\)\}/,
    'the ring around a filled card takes the page ink');
  for (const [theme, [page, ink]] of Object.entries(themes)) {
    const got = ratio(rgb(ink), rgb(page), 1);
    assert.ok(got >= 3, `${theme}, ring around a card: ${got.toFixed(2)}:1`);
  }
  assert.match(html, /\.sb-tile:focus-visible,\.sb-band select:focus-visible\{outline-offset:-\d+px\}/,
    'on a tile and in the band the ring is drawn inside, on the element\'s own ground');
});

// Focus and pointer together: a control that takes the page colour as its text when pointed at would draw its ring in the
// page colour. Each one takes the page ink for the ring, or draws it inside itself.
test('the focus ring stays while the pointer is on the same control', () => {
  const named = (pattern, what) => one(pattern, what).split(',').map((s) => s.trim().replace(':focus-visible', ''));
  const inked = named(/\n([^{}\n]*)\{outline-color:var\(--links-ink\)\}/, 'the outline-color rule');
  const inside = named(/\n([^{}\n]*)\{outline-offset:-\d+px\}/, 'the inside ring rule');
  const flipped = [...html.matchAll(/\n(\.[\w-]+):hover\{[^}]*\bcolor:var\(--bg\)/g)].map((m) => m[1]);
  assert.ok(flipped.length >= 3, `controls that turn over on hover: ${flipped.join(' ')}`);
  for (const control of flipped) {
    assert.ok(inked.includes(control) || inside.includes(control), `${control}: the ring is lost under the pointer`);
  }
});
