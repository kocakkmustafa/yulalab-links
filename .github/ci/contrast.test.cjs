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
