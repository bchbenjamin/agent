import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SameBotRelay, approvalText, approvalButton } from '../src/same-bot-relay.js';

const task={task_id:'task_'+'1'.repeat(24),target_node:'pi5',operation:'exec',client_id:'fixture',created_at:'2026-12-04',status:'approval_required',requires_approval:true,approved:false,approval_level:'routine',payload:{argv:['git','status','--short']}};
const key='independent-owner-key',bot='fixture-bot',owner='123',botId=456;
test('actual upstream poll callback is verified; normal updates preserved; exact message required',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'same-bot-fixture-'));
 let relay,server;
 try{
  let pending=[task],updates=[],sent,decisions=[],calls=[];
  const bridge={token:key,botToken:bot,chatId:owner,origin:'https://example.test',pending:async()=>pending,
    resolve:async(id,intent,digest,opts)=>{
      assert.equal(id,task.task_id);assert.deepEqual(opts,{routineOnly:true});
      decisions.push(intent);pending=[];return {task_id:id,approved:true,status:'queued'};
    }};
  const fetcher=async(url,opts)=>{
    assert.match(url,/^https:\/\/api\.telegram\.org\/botfixture-bot\//);
    const method=url.split('/').at(-1),body=JSON.parse(opts.body);calls.push(method);
    if(method==='sendMessage')sent=body;
    const result=method==='getMe'?{id:botId,is_bot:true}:method==='getWebhookInfo'?{url:''}:method==='getChat'?{id:123,type:'private'}:
      method==='sendMessage'?{message_id:7,chat:{id:123}}:method==='getUpdates'?updates:true;
    return {status:200,json:async()=>({ok:true,result})};
  };
  relay=new SameBotRelay({bridge,stateFile:join(dir,'state.json'),fetcher});
  await relay.init();
  assert.equal(calls.includes('getUpdates'),false);
  await relay.notify();assert.equal(sent,undefined);
  server=relay.server();
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const endpoint='http://127.0.0.1:'+server.address().port+'/getUpdates';
  const call=(body,auth='Bearer '+bot)=>fetch(endpoint,{method:'POST',headers:{authorization:auth,'content-type':'application/json'},body:JSON.stringify(body)});
  assert.equal((await call({timeout:0},'Bearer wrong')).status,403);
  assert.equal((await call({callback_query:{from:{id:123}}})).status,400);
  assert.equal(calls.includes('getUpdates'),false);
  assert.equal((await call({timeout:0})).status,200);await relay.notify();
  assert.equal(sent.text,approvalText(task));
  assert.equal(sent.reply_markup.inline_keyboard[0][0].callback_data,approvalButton(key,task,'a'));
  assert.notEqual(approvalButton(key,task,'a'),approvalButton(bot,task,'a'));
  const normal={update_id:1,message:{text:'hello'}};
  const callback={id:'cb',from:{id:123,is_bot:false},message:{message_id:7,chat:{id:123,type:'private'},from:{id:botId,is_bot:true},text:sent.text,reply_markup:sent.reply_markup},data:approvalButton(key,task,'a')};
  for(const bad of [
    {...callback,from:{id:124,is_bot:false}},
    {...callback,message:{...callback.message,message_id:8}},
    {...callback,message:{...callback.message,text:'wrong text'}},
    {...callback,message:{...callback.message,reply_markup:{inline_keyboard:[]}}},
    {...callback,data:approvalButton(bot,task,'a')},
  ]){
    updates=[normal,{update_id:2,callback_query:bad}];
    const res=await call({timeout:0});assert.deepEqual((await res.json()).result,[normal,{update_id:2}]);
    assert.equal(decisions.length,0);
  }
  updates=[normal,{update_id:2,callback_query:callback}];
  const res=await call({timeout:0});assert.deepEqual((await res.json()).result,[normal,{update_id:2}]);
  assert.deepEqual(decisions,['approve']);
  await call({timeout:0});assert.deepEqual(decisions,['approve']);
 }finally{
   if(server)await new Promise(resolve=>server.close(resolve));
   await rm(dir,{recursive:true,force:true});
 }
});
