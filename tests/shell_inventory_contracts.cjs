'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {webcrypto,createHash}=require('node:crypto');
const source=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/sw.js'),'utf8');
const start=source.indexOf('const hex='),end=source.indexOf('const MAX_SHELL_BYTES=',start);
assert.ok(start>=0&&end>start);
const {validateManifest}=vm.runInNewContext(source.slice(start,end)+'\n({validateManifest})',{self:{location:{origin:'https://fixture.invalid'}},URL,Uint8Array,TextEncoder,crypto:webcrypto});
const hash=v=>createHash('sha256').update(v).digest('hex');
function manifest(urls){
    const content={assets:urls.map(url=>({bytes:0,sha256:hash(''),url})),protocol:1,worker_sha256:hash('worker\n')};
    return {...content,bundle_id:hash(JSON.stringify(content))};
}
async function verify(urls){const m=manifest(urls);await validateManifest(m,m.bundle_id)}
(async()=>{
    await verify(['/','/manifest.webmanifest','/static/app.js?v=1&build=rc-1','/static/nested/a_b-1.json']);
    await verify(['/','/static/app.js?'+'x'.repeat(1024-'/static/app.js?'.length)]);
    for(const bad of ['/?x=1','/manifest.webmanifest?v=1','/static/app.js?v=a?b','/static/app.js?v=%20','/static/app.js?v=1+2','/static/app.js?v=1;2','/static/app.js?v='+'x'.repeat(1024),'/static/app.js?','//static/app.js','/static/./app.js','/static/../app.js','/static//app.js','/static/','/api/me','/static/a.js#x','/static/a.js\n'])await assert.rejects(verify(['/',bad]));
    for(const urls of [[],['/static/app.js'],['/','/'],['/','/static/app.js?v=1','/static/app.js?v=2'],['/','/static/index.html'],['/','/manifest.webmanifest','/static/manifest.webmanifest']])await assert.rejects(verify(urls));
    console.log('24 shell inventory grammar scenarios PASS');
})().catch(error=>{console.error(error);process.exitCode=1});
