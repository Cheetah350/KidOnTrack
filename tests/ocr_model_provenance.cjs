'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {blob, verify, regular, license, MODELS} = require('../scripts/ocr/model-notices.cjs');
// Check the actual tracked upstream licence bytes as well as synthetic tamper
// cases. A CRLF-converted checkout must fail; .gitattributes preserves bytes.
const licenses = path.join(__dirname, '../scripts/ocr/licenses');
assert.ok(license(path.join(licenses, 'naptha-tessdata.txt'), '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64').length > 0);
assert.ok(license(path.join(licenses, 'tessdata-best.txt'), 'd9a10c0d8e868ebf8da0b3dc95bb0be634c34bfe').length > 0);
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
console.log('OCR model provenance: 14 assertions passed');
