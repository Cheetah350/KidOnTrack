'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=require('node:path').join(__dirname,'../kidontrack/static');
const ext=fs.readFileSync(root+'/extended.js','utf8'),app=fs.readFileSync(root+'/app.js','utf8');
const start=ext.indexOf('function checklistListPage('),end=ext.indexOf('async function renderTransferLists(',start);
assert.ok(start>=0&&end>start);
const parse=vm.runInNewContext(ext.slice(start,end)+'\nchecklistListPage',{F:k=>k});
const row=id=>({id,lines:[]});
const page={items:Array.from({length:20},(_,i)=>row(i+1)),after_id:20};
assert.equal(parse(page),page);
assert.equal(parse({items:[row(21)],after_id:null},20).items.length,1);
assert.equal(parse({items:[],after_id:null}).items.length,0);
for(const value of [
    {...page,after_id:19},{...page,after_id:'20'},{...page,items:[]},
    {...page,items:[...page.items,row(21)]},{items:[row(1),row(1)],after_id:null},
    {items:[row(0)],after_id:null},{items:[{id:1,lines:Array(81).fill(null)}],after_id:null},
    {items:[row(20)],after_id:null},{items:[row('1')],after_id:null}
])assert.throws(()=>parse(value,20));
// Drive the actual common form implementation with deferred responses and a
// minimal DOM double. A stale completion/error must never touch a new editor.
const begin=app.indexOf('function timeZoneChoices('),show=app.indexOf('function showForm('),stop=app.indexOf('\nconst on=',show);
assert.ok(begin>=0&&show>begin&&stop>show);
async function formContract(){
    let editor,closeCount=0,renderCount=0,toastCount=0,me={role:'parent'},error;
    const modal={open:false,showModal(){this.open=true},close(){closeCount++;this.open=false;editor.isConnected=false}};
    const container={set innerHTML(value){
        if(editor)editor.isConnected=false;
        const button={dataset:{},disabled:false},field={textContent:'',scrollIntoView(){this.visible=true;}},notice={textContent:''};
        editor={isConnected:true,button,field,querySelectorAll:()=>[],
            addEventListener(type,fn){this[type]=fn;},
            querySelector(q){return q==='#form-error'?field:q==='#form-notice'?notice:q==='[type=submit]'?button:null}};
    }};
    const cancel={},notification={classList:{remove(){}}};
    const $=q=>q==='#toast'?notification:q==='#modal-content'?container:q==='#editor'?editor:q==='#cancel'?cancel:editor.field;
    const AdminConnection={current:()=>true,apply(){},probe(){}};
    const form=new Function('$','modal','esc','tr','AdminConnection','FormData','render','toast','me',app.slice(app.indexOf('function visibleMessage('),app.indexOf('function toast('))+app.slice(begin,stop)+'\nreturn showForm')($,modal,String,String,AdminConnection,class{},async()=>{renderCount++},()=>{toastCount++},me);
    let resolve,reject;
    form('A','',()=>new Promise((yes,no)=>{resolve=yes;reject=no}));
    const first=editor,task=first.onsubmit({preventDefault(){},target:first});
    assert.equal(typeof first.invalid,'function');
    modal.close();
    form('B','',async()=>true);
    const second=editor;
    resolve(true);await task;
    assert.ok(modal.open&&editor===second);assert.equal(closeCount,1);assert.equal(renderCount,0);assert.equal(toastCount,0);
    form('C','',()=>new Promise((yes,no)=>{reject=no}));
    const third=editor,task2=third.onsubmit({preventDefault(){},target:third});
    form('D','',async()=>true);
    reject(Error('obsolete'));await task2;
    assert.equal(editor.field.textContent,'');assert.ok(modal.open);
    form('Error','',async()=>{throw Error('Visible failure');});
    await editor.onsubmit({preventDefault(){},target:editor});
    assert.equal(editor.field.textContent,'Visible failure');assert.ok(editor.field.visible&&modal.open);
    form('Save','',async()=>true);
    const fourth=editor;await fourth.onsubmit({preventDefault(){},target:fourth});
    assert.equal(closeCount,2);assert.equal(renderCount,1);assert.equal(toastCount,1);
}
formContract().then(()=>console.log('Checklist list paging and editor lifetime contracts: PASS')).catch(error=>{console.error(error);process.exitCode=1});
