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
const NATIVE_NOTICES = Object.freeze([
  ['giflib', 'b9c0b50126076f30f0f9db7e940eac64e60febd6', 'https://github.com/mirrorer/giflib/blob/fa37672085ce4b3d62c51627ab3c8cf2dda8009a/COPYING'],
  ['leptonica', '73d44c601c0746534128804c3fb0b93772897f82', 'https://github.com/DanBloomberg/leptonica/blob/4af068b56a9674da915debea4ed7e1b9885b17e8/leptonica-license.txt'],
  ['libjpeg', '014ad3017424327607d157a1a33307294d754aeb', 'https://github.com/LuaDist/libjpeg/blob/6c0fcb8ddee365e7abc4d332662b06900612e923/README'],
  ['libpng', '93fe2348627df3d44f878a141818f148791928e2', 'https://github.com/pnggroup/libpng/blob/a37d4836519517bdce6cb9d956092321eca3e73b/LICENSE'],
  ['libtiff', '8282186151e224ac83d9990805062ff7b8effa00', 'https://github.com/libsdl-org/libtiff/blob/b51bb157123264e26d34c09cc673d213aea61fc7/COPYRIGHT'],
  ['libwebp', '7a6f99547d4d6b4c5e6d5321acfaeba313e08de3', 'https://github.com/webmproject/libwebp/blob/20ef03ee351d4ff03fc5ff3ec4804a879d1b9d5c/COPYING'],
  ['libwebp-patents', 'caedf607e95ae4c3dc84d057fddcc301cd0e4863', 'https://github.com/webmproject/libwebp/blob/20ef03ee351d4ff03fc5ff3ec4804a879d1b9d5c/PATENTS'],
  ['openlibm', 'd76019ef1d1e038a7d43b3389cdb23789896651d', 'https://github.com/JuliaMath/openlibm/blob/ae2d91698508701c83cab83714d42a1146dccf85/LICENSE.md'],
  ['tesseract', 'd645695673349e3947e8e5ae42332d0ac3164cd7', 'https://github.com/Balearica/tesseract/blob/5a21eebeacd77dd181eec17317de7e3a20b7b9fb/LICENSE'],
  ['zlib', '024b79d3d8c8b84ceaab461e04a9a7d3c6d46bb9', 'https://github.com/madler/zlib/blob/21767c654d31d2dccdde4330529775c6c5fd5389/README'],
  ['tr46', 'e90f20a5cc7763e1ad07e5c15c193c51cdf3182b', 'https://github.com/jsdom/tr46/blob/3a6f29721e7063b9ffd421e461a54beae6170001/LICENSE.md'],
]);
const SUPPLEMENTAL_NOTICES = Object.freeze([
  ['emscripten', '70cabe388d27da221bd769c50b427a35354f4f1d', 'https://github.com/emscripten-core/emscripten/blob/9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2/LICENSE'],
  ['emscripten-authors', '7e42decb1d5f328778cff0109ad38feb6531545c', 'https://github.com/emscripten-core/emscripten/blob/9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2/AUTHORS'],
  ['compiler-rt', '5a79a1b9d5cb0af9a779751f07033e44ca3b14d8', 'https://github.com/emscripten-core/emscripten/blob/9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2/system/lib/compiler-rt/LICENSE.TXT'],
  ['musl', 'c1628e9ac84f927fe791124ec172fb61c760bb9b', 'https://github.com/emscripten-core/emscripten/blob/9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2/system/lib/libc/musl/COPYRIGHT'],
  ['libcxx', 'e159d283443f92ac78b964d2bccebe8f95d5d445', 'https://github.com/emscripten-core/emscripten/blob/9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2/system/lib/libcxx/LICENSE.TXT'],
  ['libcxxabi', 'b75c0441bcd5be32b5a07e2a1ffc7e67b6d99f16', 'https://github.com/emscripten-core/emscripten/blob/9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2/system/lib/libcxxabi/LICENSE.TXT'],
  ['libunwind', '1e3120621caeb62648745a42f7a9a25d1e2731ab', 'https://github.com/emscripten-core/emscripten/blob/9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2/system/lib/libunwind/LICENSE.TXT'],
  ['emsdk', '1b8cf86be7fc7cd6871a35ca520426921b7a4a78', 'https://github.com/emscripten-core/emsdk/blob/0329dbaa2593dcb6604caf38893f276b06cc04ef/LICENSE'],
  ['unicode-dfs-2015', '278eee1e5e23d9acdf69b62a60868aab0ab7ada1', 'https://github.com/spdx/license-list-data/blob/8a04f0303d95c4f932210b118588c662665bd383/text/Unicode-DFS-2015.txt'],
]);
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
  if (blob(raw) !== expected) throw Error('OCR license provenance mismatch: ' + path.basename(file));
  return raw;
}
function appendSupplemental(out, directory = path.join(__dirname, 'licenses/supplemental'), entries = SUPPLEMENTAL_NOTICES) {
  for (const [name, expected, origin] of entries) {
    const raw = license(path.join(directory, name + '.txt'), expected);
    const unicode = name === 'unicode-dfs-2015';
    const target = path.join(out, 'licenses', unicode ? 'tesseract.js.txt' : 'tesseract.js-core.txt');
    const label = unicode
      ? 'tr46 0.0.3 transforms Unicode IDNA data into generated JSON; comments removed and codepoints converted to integers. Historical Unicode-DFS-2015 notice; exact source/table correspondence checked separately.'
      : name + ': Emscripten 3.1.38 source attribution; not proof of actual linked objects';
    fs.appendFileSync(target, Buffer.concat([Buffer.from('\n\n--- ' + label + ' ---\n' + origin + '\n'), raw, Buffer.from('\n')]));
  }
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
  // Preserve actual upstream notice bytes for the nine pinned core gitlinks.
  // tr46's original version declared MIT but did not ship a LICENSE file:
  // retain the upstream author's later first MIT notice, with its provenance.
  const coreNotice = path.join(out, 'licenses/tesseract.js-core.txt');
  fs.appendFileSync(coreNotice, '\n\nThis software is based in part on the work of the Independent JPEG Group.\n');
  for (const [name, expected, origin] of NATIVE_NOTICES) {
    const raw = license(path.join(__dirname, 'licenses/native', name + '.txt'), expected);
    const target = name === 'tr46' ? path.join(out, 'licenses/tesseract.js.txt') : coreNotice;
    const label = name === 'tr46' ? 'tr46 0.0.3: MIT declared at release; later upstream MIT notice (2016-08-02), not a file from the 0.0.3 tag.' : name + ': pinned native core source notice';
    fs.appendFileSync(target, '\n\n--- ' + label + ' ---\n' + origin + '\n' + raw.toString('utf8') + '\n');
  }
  appendSupplemental(out);
  require('./asset-evidence.cjs').append(modules, out, lock);
}
module.exports = {blob, verify, regular, license, MODELS, NATIVE_NOTICES, SUPPLEMENTAL_NOTICES, appendSupplemental};
if (require.main === module) vendor(process.argv[2], process.argv[3]);
