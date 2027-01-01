// Independent arithmetic and array examples only. No upstream source is loaded.
// Assume a room booking suggestion is otherwise eligible and the room is free.
import assert from 'node:assert/strict';

const fixtures = [
  {ids: [17, 42], selected: 42, eligible: true, expected: ['show', 'hide']},
  {ids: [17, 42], selected: 17, eligible: true, expected: ['show', 'hide']},
  {ids: [17, 42], selected: 7, eligible: true, expected: ['show', 'show']},
  {ids: [], selected: 42, eligible: true, expected: ['show', 'show']},
  {ids: [0], selected: 0, eligible: true, expected: ['show', 'hide']},
  {ids: [17, 42], selected: 7, eligible: false, expected: ['hide', 'hide']},
];

const rows = fixtures.map(({ids, selected, eligible, expected}) => {
  const projected = ids.map(n => n.id);
  assert.ok(projected.every(value => value === undefined));
  const oldNumbers = projected.map(value => Number.parseInt(value, 10));
  assert.ok(oldNumbers.every(Number.isNaN));
  const before = eligible && !oldNumbers.includes(selected) ? 'show' : 'hide';
  const after = eligible && !ids.includes(selected) ? 'show' : 'hide';
  assert.deepEqual([before, after], expected);
  return {ids, selected, eligible, before, after};
});

console.log(JSON.stringify(rows, null, 2));
