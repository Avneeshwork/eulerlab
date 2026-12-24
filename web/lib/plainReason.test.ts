import { test } from 'node:test';
import assert from 'node:assert/strict';

import { plainReason } from './plainReason.ts';

test('a traceback becomes its last error', () => {
  const text =
    'Traceback (most recent call last): File "/x/runner.py", line 243, in _strategy raise ValueError(msg) ' +
    'ValueError: no card at hypotheses/H-0347.yaml The above exception was the direct cause of the following ' +
    "exception: Traceback (most recent call last): File \"/x/runner.py\", line 581 KeyError: 'no card at hypotheses/H-0347.yaml'";
  assert.equal(plainReason(text), 'Its strategy file is missing (hypotheses/H-0347.yaml)');
});

test('a missing file names the file, not the errno', () => {
  assert.equal(
    plainReason("the study did not run: FileNotFoundError: [Errno 2] No such file or directory: '/a/b/nse/manifest.json'"),
    'The study did not run: a file is missing (nse/manifest.json)'
  );
});

test('a plain sentence is left alone', () => {
  assert.equal(plainReason('no minute bars from 2026-11-17 are in the data yet'), 'No minute bars from 2026-11-17 are in the data yet');
  assert.equal(plainReason(''), '');
});
