import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const site = new URL('../public/', import.meta.url);
const read = file => readFileSync(new URL(file, site), 'utf8');

test('each island time has its own offline-embeddable opening art', () => {
  const context = {};
  runInNewContext(read('island-scenes.js'), context);
  const expected = new Set();
  for (const {id} of context.IslandScenes) {
    expected.add('assets/opening-' + id + '-bg.webp');
    expected.add('assets/opening-' + id + '-shiori.webp');
  }
  for (const id of ['dawn','noon','night']) expected.add('assets/opening-' + id + '-first.webp');
  const references = new Set(read('cafe-opening.js').match(/assets\/opening-[a-z-]+\.webp/g));
  assert.deepEqual(references, expected);
  for (const resource of references) {
    const image = readFileSync(new URL(resource, site));
    assert.equal(image.toString('ascii', 8, 12), 'WEBP', resource);
  }
});

test('the opening can start before the admissions directory is parsed', () => {
  const html = read('index.html');
  const scripts = Array.from(html.matchAll(/<script src="([^"]+)"/g), match => match[1]);
  const order = ['island-scenes.js','island-hours.js','shiori-motion.js','cafe-opening.js','directory-data.js'];
  const indices = order.map(file => {
    assert.equal(scripts.filter(script => script === file).length, 1, file);
    return scripts.indexOf(file);
  });
  assert.deepEqual(indices, [...indices].sort((a,b) => a-b));
  assert.ok(html.indexOf('id="cafe-opening"') < html.indexOf('src="cafe-opening.js"'));
});
