import assert from 'node:assert/strict';
import test from 'node:test';
import { localInput, resolveLocalTime } from '../src/local-time.ts';

process.env.TZ = 'America/New_York';

test('converts an unambiguous local time to UTC', () => {
  assert.deepEqual(resolveLocalTime('2026-03-08T03:30'), { iso: '2026-03-08T07:30:00.000Z' });
});

test('rejects an impossible calendar date', () => {
  assert.deepEqual(resolveLocalTime('2026-02-30T14:00'), { error: 'invalid' });
});

test('distinguishes skipped and repeated wall times', () => {
  assert.deepEqual(resolveLocalTime('2026-03-08T02:30'), { error: 'nonexistent' });
  assert.deepEqual(resolveLocalTime('2026-11-01T01:30'), { error: 'ambiguous' });
});

test('preserves the original occurrence and precision on an unchanged edit', () => {
  const original = '2026-11-01T06:30:00.000123Z';
  assert.equal(localInput(original), '2026-11-01T01:30');
  assert.deepEqual(resolveLocalTime(localInput(original), original), { iso: original });
});
