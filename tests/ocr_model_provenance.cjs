'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {blob, verify, regular, license, MODELS} = require('../scripts/ocr/model-notices.cjs');
const raw = Buffer.from('synthetic model');
const expected = [raw.length, blob(raw)];
assert.equal(verify(raw, expected), raw);
assert.throws(() => verify(Buffer.from('synthetic tamper'), expected));
assert.throws(() => verify(Buffer.from('synthetic modeL'), expected));
assert.throws(() => verify(Buffer.alloc(0), [0, blob(Buffer.alloc(0))]));
assert.deepEqual(Object.keys(MODELS).sort(), ['deu','eng','fra','nld']);
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'kot-notice-'));
try {
  const file = path.join(root, 'model');
  fs.writeFileSync(file, raw);
  assert.deepEqual(regular(file), raw);
  assert.deepEqual(license(file, expected[1]), raw);
  assert.throws(() => license(file, '0'.repeat(40)));
  fs.symlinkSync(file, path.join(root, 'redirect'));
  assert.throws(() => regular(path.join(root, 'redirect')));
  assert.throws(() => regular(path.join(root, 'missing')));
  fs.writeFileSync(file, '');
  assert.throws(() => regular(file));
  fs.truncateSync(file, 8 * 1024 * 1024 + 1);
  assert.throws(() => regular(file));
} finally { fs.rmSync(root, {recursive:true, force:true}); }
console.log('OCR model provenance: 12 assertions passed');
