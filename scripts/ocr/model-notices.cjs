'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const NAPTHA = '806cd9adc8c6e8abc11c782db1818c990576bebc';
const BEST = 'e9f15884bc503cf905c8a1dbbc9cb14458152628';
const MODELS = Object.freeze({
  deu: [1333102, '157c212ead0daed6b3cfedd80d4a33728751aba2'],
  eng: [2952873, '730a6a59010b9440e38dd85f9fe6b6bf0637e6eb'],
  fra: [707406, '3b7a9757af295daa0335fce7721d6b8582f56400'],
  nld: [3005696, '1368674ff9939e735e121b80b4d3686728a220eb'],
});
const LIMIT = 8 * 1024 * 1024;
const sha256 = raw => crypto.createHash('sha256').update(raw).digest('hex');
// Git object identity is an additional provenance check, not a signature.
// npm ci independently checks the locked SHA-512 tarball integrity.
const blob = raw => crypto.createHash('sha1').update('blob ' + raw.length + '\0').update(raw).digest('hex');

function regular(file) {
  const stat = fs.lstatSync(file);
  if (!stat.isFile() || stat.size < 1 || stat.size > LIMIT) throw Error('Invalid OCR source: ' + file);
  const bytes = fs.readFileSync(file);
  if (bytes.length !== stat.size) throw Error('Changed OCR source: ' + file);
  return bytes;
}
function verify(raw, expected) {
  if (raw.length !== expected[0] || raw.length < 1 || raw.length > LIMIT || blob(raw) !== expected[1])
    throw Error('OCR provenance mismatch');
  return raw;
}
function license(file, expected) {
  const raw = regular(file);
  if (blob(raw) !== expected) throw Error('OCR license provenance mismatch');
  return raw;
}
function vendor(modules, out) {
  const lock = JSON.parse(regular(path.join(modules, '..', 'package-lock.json')));
  const naptha = license(path.join(__dirname, 'licenses/naptha-tessdata.txt'), '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64');
  const best = license(path.join(__dirname, 'licenses/tessdata-best.txt'), 'd9a10c0d8e868ebf8da0b3dc95bb0be634c34bfe');
  for (const [lang, expected] of Object.entries(MODELS)) {
    const name = '@tesseract.js-data/' + lang;
    const root = path.join(modules, name);
    const pkg = JSON.parse(regular(path.join(root, 'package.json')));
    const locked = lock.packages['node_modules/' + name];
    if (pkg.name !== name || pkg.version !== '1.0.0' || locked?.version !== pkg.version ||
        !/^sha512-[A-Za-z0-9+/]+={0,2}$/.test(locked.integrity)) throw Error('Unexpected OCR model package');
    const relative = '4.0.0_best_int/' + lang + '.traineddata.gz';
    const raw = verify(regular(path.join(root, relative)), expected);
    const notice = [
      'Redistributed model: ' + name + '@' + pkg.version + '/' + relative,
      'Model license: Apache-2.0. The npm wrapper metadata is not the model license.',
      'Naptha integerized and gzipped Tessdata Best; KidOnTrack copies the compressed model unchanged.',
      'Source: https://github.com/naptha/tessdata/blob/' + NAPTHA + '/' + relative,
      'Conversion: https://github.com/naptha/tessdata/blob/' + NAPTHA + '/gzip-integerize-traineddata.sh',
      'Upstream submodule: https://github.com/tesseract-ocr/tessdata_best/tree/' + BEST,
      'Git blob: ' + expected[1], 'Model SHA-256: ' + sha256(raw),
      'Locked npm tarball integrity: ' + locked.integrity,
      '', '--- Naptha tessdata LICENSE (verbatim) ---', naptha.toString('utf8'),
      '--- Tessdata Best LICENSE (verbatim) ---', best.toString('utf8'),
    ].join('\n');
    fs.writeFileSync(path.join(out, 'lang', lang + '.traineddata.gz'), raw);
    fs.writeFileSync(path.join(out, 'licenses', name.replace('/', '_') + '.txt'), notice);
  }
  for (const name of ['tesseract.js', 'tesseract.js-core', 'pdfjs-dist']) {
    const root = path.join(modules, name);
    const files = fs.readdirSync(root).filter(x => /^(license|notice)/i.test(x)).sort();
    if (!files.some(x => /^license/i.test(x))) throw Error('Missing OCR license: ' + name);
    const notice = files.map(x => '--- ' + name + '/' + x + ' ---\n' + regular(path.join(root, x)).toString('utf8')).join('\n');
    fs.writeFileSync(path.join(out, 'licenses', name + '.txt'), notice);
  }
  require('./asset-evidence.cjs').append(modules, out, lock);
}
module.exports = {blob, verify, regular, license, MODELS};
if (require.main === module) vendor(process.argv[2], process.argv[3]);
