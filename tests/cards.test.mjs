/* The cards in plain Node with a small stand-in for the DOM. Run by
 * test_cards.py, or on its own: node --test tests/cards.test.mjs */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const file = new URL('../custom_components/swiss_public_alerts/static/alertswiss-ticker-card.js', import.meta.url);
const defined = {};

class Element {
  constructor() { this.innerHTML = ''; this.style = {}; this.parts = {}; }
  attachShadow() { this.shadowRoot = new Element(); return this.shadowRoot; }
  getElementById(id) { return (this.parts[id] ??= new Element()); }
  querySelector() { return null; }
}

const context = {
  HTMLElement: Element,
  customElements: { define: (name, cls) => { defined[name] = cls; }, get: (name) => defined[name] },
  document: { createElement: () => new Element() },
  console, Intl, URL,
  CustomEvent: class {},
};
context.window = context;
vm.runInNewContext(readFileSync(file, 'utf8'), context);

const ALERT = { identifier: 'POA-1-1', title: 'Hochwasser', event: 'Flood', publisher: 'Kanton <b>Bern', severity: 'severe' };
const KINDS = {
  'alertswiss-ticker-card': { entity: 'sensor.a', part: 'track', on: '1', off: '0' },
  'alertswiss-list-card': { entity: 'sensor.a', part: 'rows', on: '1', off: '0' },
  'alertswiss-alert-card': { entity: 'binary_sensor.a', part: 'body', on: 'on', off: 'off' },
};

for (const [name, kind] of Object.entries(KINDS)) {
  test(`${name}: a dead feed is not "no alerts"`, () => {
    const card = new defined[name]();
    card.setConfig({ entity: kind.entity, empty_text: 'ALL QUIET' });
    const show = (state, alerts) => {
      card.hass = {
        language: 'en',
        states: state === null ? {} : { [kind.entity]: { state, attributes: alerts ? { alerts } : {} } },
      };
      return card.shadowRoot.parts[kind.part].innerHTML;
    };
    const down = (html) => {
      assert.match(html, /⚠️ Alertswiss not reachable/);
      assert.doesNotMatch(html, /ALL QUIET|✅/);
    };
    down(show(null)); // the entity is not there yet
    assert.match(show(kind.off, []), /ALL QUIET/);
    down(show('unavailable')); // same (empty) list of alerts as before
    const alert = show(kind.on, [ALERT]);
    assert.match(alert, /Flood/);
    assert.match(alert, /Kanton &lt;b&gt;Bern/);
    down(show('unavailable')); // an alarm was on screen
    down(show('unknown'));
    assert.match(show(kind.on, [ALERT]), /Flood/);
    assert.match(show(kind.off, []), /ALL QUIET/);
  });
}
