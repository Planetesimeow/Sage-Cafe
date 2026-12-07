import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const assets = new URL('../public/', import.meta.url);
const page = {window:{}};
for (const file of ['blackboard-questions.js','blackboard-art.js']) {
  runInNewContext(readFileSync(new URL(file, assets),'utf8'), page);
}

test('practice items have stable IDs, a single answer and an explanation', () => {
  const questions = page.window.ChalkboardQuestions;
  assert.equal(new Set(questions.map(q => q.id)).size, questions.length);
  for (const track of ['EJU','TOEFL','N1']) {
    assert.ok(questions.filter(q => q.track === track).length >= 2);
  }
  for (const q of questions) {
    assert.match(q.id,/^[a-z0-9-]+$/);
    assert.ok(q.stem && q.topic && q.explanation);
    assert.equal(q.choices.length,4);
    assert.equal(new Set(q.choices).size,4);
    assert.ok(Number.isInteger(q.answer) && q.answer >= 0 && q.answer < q.choices.length);
  }
});

test('all seven café periods have distinct, locally loadable chalkboard poses', () => {
  const illustrations = page.window.ChalkboardArt;
  const paths = new Set();
  for (const period of ['dawn','morning','noon','afternoon','dusk','blue','night']) {
    const poses = illustrations[period];
    assert.equal(poses.length,2);
    assert.notEqual(poses[0].pose,poses[1].pose);
    for (const image of poses) {
      assert.ok(['stand','sit','peek'].includes(image.pose));
      assert.ok(image.alt && image.width > 0 && image.height > 0 && image.anchor > 0 && image.anchor <= 100);
      assert.match(image.src,/^assets\/chalk-[a-z-]+\.webp$/);
      assert.ok(!paths.has(image.src));
      paths.add(image.src);
      const bytes = readFileSync(new URL(image.src, assets));
      assert.equal(bytes.toString('ascii',8,12),'WEBP');
    }
  }
});
