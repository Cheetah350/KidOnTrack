'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {blob, verify, regular, license, MODELS, NATIVE_NOTICES, SUPPLEMENTAL_NOTICES, appendSupplemental} = require('../scripts/ocr/model-notices.cjs');
// Check the actual tracked upstream licence bytes as well as synthetic tamper
// cases. A CRLF-converted checkout must fail; .gitattributes preserves bytes.
const licenses = path.join(__dirname, '../scripts/ocr/licenses');
assert.ok(license(path.join(licenses, 'naptha-tessdata.txt'), '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64').length > 0);
assert.ok(license(path.join(licenses, 'tessdata-best.txt'), 'd9a10c0d8e868ebf8da0b3dc95bb0be634c34bfe').length > 0);
// Regression: every actual notice used by vendor() must match its pinned Git blob.
assert.deepEqual(NATIVE_NOTICES.map(([name]) => name).sort(),
  ['giflib','leptonica','libjpeg','libpng','libtiff','libwebp','libwebp-patents',
    'openlibm','tesseract','tr46','zlib']);
for (const [name, expected] of NATIVE_NOTICES) {
  assert.ok(license(path.join(licenses, 'native', name + '.txt'), expected).length > 0);
}
assert.deepEqual(SUPPLEMENTAL_NOTICES.map(([name]) => name).sort(),
  ['compiler-rt','emscripten','emscripten-authors','emsdk','libcxx','libcxxabi','libunwind','musl','unicode-dfs-2015']);
for (const [name, expected] of SUPPLEMENTAL_NOTICES) {
  assert.ok(license(path.join(licenses, 'supplemental', name + '.txt'), expected).length > 0);
}
const raw = Buffer.from('synthetic model');
const expected = [raw.length, blob(raw)];
assert.equal(verify(raw, expected), raw);
assert.throws(() => verify(Buffer.from('synthetic tamper'), expected));
assert.throws(() => verify(Buffer.from('synthetic modeL'), expected));
assert.throws(() => verify(Buffer.alloc(0), [0, blob(Buffer.alloc(0))]));
assert.deepEqual(Object.keys(MODELS).sort(), ['deu','eng','fra','nld']);
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'kot-notice-'));
try {
  const supplemental = path.join(root, 'supplemental');
  const stage = path.join(root, 'stage');
  fs.mkdirSync(supplemental);
  fs.mkdirSync(path.join(stage, 'licenses'), {recursive:true});
  const notices = [['fixture-sdk', Buffer.from('synthetic SDK\r\n')], ['unicode-dfs-2015', Buffer.from('synthetic Unicode ©\n')]];
  for (const [name, bytes] of notices) fs.writeFileSync(path.join(supplemental, name + '.txt'), bytes);
  const entries = notices.map(([name, bytes]) => [name, blob(bytes), 'https://example.invalid/fixture']);
  appendSupplemental(stage, supplemental, entries);
  assert.ok(fs.readFileSync(path.join(stage, 'licenses/tesseract.js-core.txt')).includes(notices[0][1]));
  assert.ok(fs.readFileSync(path.join(stage, 'licenses/tesseract.js.txt')).includes(notices[1][1]));
  assert.ok(fs.readFileSync(path.join(stage, 'licenses/tesseract.js.txt'), 'utf8').includes('comments removed'));
  fs.writeFileSync(path.join(supplemental, 'fixture-sdk.txt'), 'tampered');
  assert.throws(() => appendSupplemental(stage, supplemental, entries), /provenance mismatch/);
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
console.log('OCR model provenance: base checks, 11 native and 9 supplemental notices passed');
