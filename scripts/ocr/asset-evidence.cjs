'use strict';
// Build-only evidence: locked inputs and shipped assets, not a WASM source audit.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const sha256 = raw => crypto.createHash('sha256').update(raw).digest('hex');
const LIMIT = 8 * 1024 * 1024;
const CORE_COMMIT = '3d12e9b2d4e0e9e64bd0793e2c55b2d8f6404884';
const CORE = Object.freeze({
  'tesseract-core-lstm.wasm': [2871085, 'e5f7e2a4fd53a4a277069dd46951aecefd0492aa'],
  'tesseract-core-lstm.wasm.js': [3954181, '98e27db70996a18d3101710d04496eddb96e1799'],
  'tesseract-core-simd-lstm.wasm': [2871377, 'e3e16610b1d7e00fb98c36717c1f727570bc9a28'],
  'tesseract-core-simd-lstm.wasm.js': [3954569, '9dae06195e3bf8803cf369e449fb80612053aee0'],
  'tesseract-core-simd.wasm': [3469078, 'ffe4e980f6533a5ffb8250ef8a1ef921818e2f5d'],
  'tesseract-core-simd.wasm.js': [4751193, '80a86995ad7a83e5504356e36abca743f374e27d'],
  'tesseract-core.wasm': [3468788, '1296a59c8ab8aedf5a4c0ec4d5fd7b1ef2d509e2'],
  'tesseract-core.wasm.js': [4750805, '0e4fb94931e99de77efe4a6310f1b358ff2a7426'],
});
const gitBlob = raw => crypto.createHash('sha1').update('blob ' + raw.length + '\0').update(raw).digest('hex');

function verifyCore(stage, expected = CORE) {
  const names = fs.readdirSync(path.join(stage, 'core')).sort();
  if (JSON.stringify(names) !== JSON.stringify(Object.keys(expected).sort())) throw Error('Unexpected WASM inventory');
  for (const name of names) {
    const raw = read(path.join(stage, 'core', name));
    if (raw.length !== expected[name][0] || gitBlob(raw) !== expected[name][1]) throw Error('WASM upstream Git blob mismatch');
  }
  return {commit: CORE_COMMIT, files: expected};
}

function read(file) {
  const st = fs.lstatSync(file);
  if (!st.isFile() || st.size < 1 || st.size > LIMIT) throw Error('Invalid OCR evidence input');
  const raw = fs.readFileSync(file);
  if (raw.length !== st.size) throw Error('Changed OCR evidence input');
  return raw;
}

function inventory(modules, stage, lock) {
  const packages = [], notices = [], assets = {};
  for (const [location, entry] of Object.entries(lock.packages).sort(([a],[b]) => a.localeCompare(b))) {
    if (!location) continue;
    if (!/^node_modules\/(?:@[a-z0-9._-]+\/)?[a-z0-9._-]+(?:\/node_modules\/(?:@[a-z0-9._-]+\/)?[a-z0-9._-]+)*$/i.test(location) ||
        location.split('/').some(part => part === '.' || part === '..')) throw Error('Invalid OCR lock path');
    const root = path.join(path.dirname(modules), location);
    if (!fs.existsSync(root)) {
      if (!entry.optional) throw Error('Missing locked OCR dependency');
      continue;
    }
    if (!fs.lstatSync(root).isDirectory()) throw Error('Invalid OCR dependency directory');
    const pkg = JSON.parse(read(path.join(root, 'package.json')));
    const name = location.split('node_modules/').pop();
    if (pkg.name !== name || pkg.version !== entry.version ||
        !/^sha512-[A-Za-z0-9+/]+={0,2}$/.test(entry.integrity)) throw Error('OCR dependency identity mismatch');
    const files = [];
    for (const file of fs.readdirSync(root).filter(x => /^(license|licence|notice|copyright|copying)(?:[._-]|$)/i.test(x)).sort()) {
      if (!fs.lstatSync(path.join(root, file)).isFile()) continue;
      const raw = read(path.join(root, file));
      files.push({file, sha256: sha256(raw)});
      notices.push('--- ' + location + '/' + file + ' ---\n' + raw.toString('utf8'));
    }
    packages.push({location, name, version: pkg.version, license: entry.license || null,
      integrity: entry.integrity, notices: files, notice_missing: files.length === 0});
  }
  function asset(relative, pkg, member) {
    const upstream = read(path.join(modules, pkg, member));
    const shipped = read(path.join(stage, relative));
    if (!upstream.equals(shipped)) throw Error('OCR asset differs from locked package: ' + relative);
    assets[relative] = {package: pkg, member, bytes: shipped.length, sha256: sha256(shipped)};
  }
  for (const name of ['tesseract.min.js', 'worker.min.js']) asset(name, 'tesseract.js', 'dist/' + name);
  for (const name of ['pdf.min.mjs', 'pdf.worker.min.mjs']) asset('pdf/' + name, 'pdfjs-dist', 'legacy/build/' + name);
  for (const name of fs.readdirSync(path.join(stage, 'core')).sort()) asset('core/' + name, 'tesseract.js-core', name);
  for (const lang of ['deu', 'eng', 'fra', 'nld']) asset('lang/' + lang + '.traineddata.gz', '@tesseract.js-data/' + lang, '4.0.0_best_int/' + lang + '.traineddata.gz');
  return {report: {packages, assets}, notices};
}

function append(modules, stage, lock) {
  const {report, notices} = inventory(modules, stage, lock);
  report.core_upstream = verifyCore(stage);
  // Use an already admitted, signed notice file: no native path policy expansion.
  const target = path.join(stage, 'licenses', 'tesseract.js.txt');
  fs.appendFileSync(target, '\n\n--- KOT OCR build input evidence ---\n' + JSON.stringify(report) +
    '\n--- KOT OCR build input notices ---\n' + notices.join('\n\n') + '\n');
  console.log('OCR locked input evidence: ' + report.packages.length + ' packages, ' + Object.keys(report.assets).length + ' assets; missing notice candidates: ' + report.packages.filter(x => x.notice_missing).length);
}
module.exports = {inventory, append, verifyCore, gitBlob};
