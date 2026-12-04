import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { TelegramApprovalBot, callbackData, verifiedCallback, routineNoticeEligible } from '../src/telegram-approval-bot.js';
import { taskDigest } from '../src/approval-bridge.js';

const task={task_id:'task_'+'a'.repeat(24),target_node:'pi5',operation:'exec',client_id:'fixture-client',created_at:'2026-12-04',status:'approval_required',requires_approval:true,approved:false,approval_level:'routine',payload:{argv:['git','status','--short']}};
const token='dedicated-fixture',primaryToken='native-fixture',ownerId='123',botId=789;
const query=(intent='a')=>({id:'fixture-query',from:{id:123,is_bot:false},message:{message_id:7,chat:{id:123,type:'private'},from:{id:botId,is_bot:true}},data:callbackData(token,task,intent)});
test('callback binds exact task and action, excludes critical and sensitive payloads',()=>{
 assert.ok(Buffer.byteLength(query().data)<=64);
 assert.notEqual(query().data,query('d').data);
 assert.notEqual(query().data,callbackData(token,{...task,payload:{argv:['hostname']}},'a'));
 assert.throws(()=>callbackData(token,{...task,approval_level:'critical'},'a'));
 assert.equal(routineNoticeEligible({...task,payload:{argv:['cat','.env']}}),false);
 assert.equal(routineNoticeEligible({...task,payload:{argv:['cat','x'.repeat(2000)]}}),false);
 assert.throws(()=>new TelegramApprovalBot({token,primaryToken:token,ownerId,stateFile:'/tmp/fixture'}));
});
test('reject foreign owner, group, forwarded bot and invalid callbacks',()=>{
 assert.ok(verifiedCallback(query(),ownerId,botId));
 for(const q of [
   {...query(),from:{id:124,is_bot:false}},
   {...query(),message:{...query().message,chat:{id:123,type:'group'}}},
   {...query(),message:{...query().message,from:{id:456,is_bot:true}}},
   {...query(),data:'approve-all'},
 ])assert.equal(verifiedCallback(q,ownerId,botId),null);
});
test('only a verified exact pending routine task can be resolved; replay and changed task fail closed',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'hermes-callback-fixture-'));
 try{
  const methods=[],decisions=[];
  let pending=[task];
  const bridge={origin:'https://example.test',pending:async()=>pending,resolve:async(id,intent,digest,options)=>{
   assert.equal(id,task.task_id);assert.equal(digest,taskDigest(task));assert.deepEqual(options,{routineOnly:true});
   decisions.push(intent);pending=[];return {task_id:id,status:intent==='approve'?'queued':'cancelled',approved:intent==='approve'};
  }};
  const fetcher=async(url,opts)=>{
   const method=url.split('/').at(-1);methods.push({method,body:JSON.parse(opts.body),primary:url.includes(primaryToken)});
   const result=method==='getMe'?{is_bot:true,id:url.includes(primaryToken)?555:botId}:method==='getWebhookInfo'?{url:''}:method==='getChat'?{id:123,type:'private'}:method==='getUpdates'?[]:true;
   return {ok:true,json:async()=>({ok:true,result})};
  };
  const bot=new TelegramApprovalBot({token,primaryToken,ownerId,bridge,stateFile:join(dir,'state.json'),fetcher});
  await bot.init();await bot.tick();
  assert.equal(methods.filter(x=>x.primary&&x.method==='getUpdates').length,0);
  const notice=methods.find(x=>x.method==='sendMessage').body;
  assert.match(notice.text,/Exact payload:/);
  assert.equal(notice.reply_markup.inline_keyboard[0][0].callback_data,query().data);
  await bot.decision({...query(),from:{id:124,is_bot:false}});
  pending=[{...task,payload:{argv:['hostname']}}];await bot.decision(query());
  pending=[{...task,approval_level:'critical'}];await bot.decision(query());
  assert.equal(decisions.length,0);
  pending=[task];await bot.decision(query());await bot.decision(query());
  assert.deepEqual(decisions,['approve']);
  assert.ok(methods.some(x=>x.method==='answerCallbackQuery'&&x.body.text==='Approved: queued'));
  pending=[task];await bot.decision(query('d'));assert.deepEqual(decisions,['approve','deny']);
 }finally{await rm(dir,{recursive:true,force:true});}
});
