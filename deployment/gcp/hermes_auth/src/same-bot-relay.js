// The sole native Telegram poller delegates getUpdates transport to this
// isolated owner service. Approval decisions use ONLY real Telegram responses.
// No incoming request can supply an update or call the approval API directly.
import { createHmac, timingSafeEqual } from 'node:crypto';
import { createServer } from 'node:http';
import { readFile, writeFile, rename } from 'node:fs/promises';
import { taskDigest, validTask, approvalPath } from './approval-bridge.js';
import { routineNoticeEligible, verifiedCallback } from './telegram-approval-bot.js';

const equal=(a,b)=>typeof a==='string'&&typeof b==='string'&&Buffer.byteLength(a)===Buffer.byteLength(b)&&timingSafeEqual(Buffer.from(a),Buffer.from(b));
const sign=(key,task,intent)=>createHmac('sha256',key).update('same-bot-v1:'+intent+':'+taskDigest(task)).digest('base64url').slice(0,24);
const display=value=>JSON.stringify(value).replace(/[\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
export function approvalText(task) {
  return 'Coneale routine approval\nTask: '+task.task_id+'\nRequester: '+display(task.client_id)
    +'\nDevice: '+display(task.target_node)+'\nOperation: '+display(task.operation)
    +'\nExact payload:\n'+display(task.payload)+'\nApprove only this exact request.';
}
export function approvalButton(key,task,intent) {
  if(!routineNoticeEligible(task)||!['a','d'].includes(intent))throw new Error('Not a routine approval');
  return 'ha1:'+intent+':'+task.task_id.slice(5)+':'+sign(key,task,intent);
}
export class SameBotRelay {
  constructor({bridge,stateFile,fetcher=fetch}) {
    if(!bridge?.token||!bridge?.botToken||!bridge?.chatId||!stateFile)throw new Error('Missing relay configuration');
    Object.assign(this,{bridge,stateFile,fetcher});
    this.owner=String(bridge.chatId);this.botId=null;this.sent=new Map();this.busy=false;this.polling=false;this.nextAttempt=0;this.lastPoll=0;
  }
  async telegram(method,body,timeout=15000) {
    const response=await this.fetcher('https://api.telegram.org/bot'+this.bridge.botToken+'/'+method,{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),redirect:'error',signal:AbortSignal.timeout(timeout),
    });
    const envelope=await response.json();
    return {status:response.status,envelope};
  }
  async call(method,body={}) {
    const {status,envelope}=await this.telegram(method,body);
    if(status===429)this.nextAttempt=Date.now()+1000*Math.min(3600,Math.max(15,Number(envelope.parameters?.retry_after)||60));
    if(status!==200||envelope.ok!==true)throw new Error('Telegram '+method+' failed');
    return envelope.result;
  }
  async init() {
    const identity=await this.call('getMe');
    const info=await this.call('getWebhookInfo');
    const chat=await this.call('getChat',{chat_id:this.owner});
    if(identity?.is_bot!==true||!Number.isSafeInteger(identity.id)||info?.url!==''||chat?.type!=='private'||String(chat.id)!==this.owner)throw new Error('Existing polling bot not verified');
    try {
      const raw=JSON.parse(await readFile(this.stateFile,'utf8'));
      if(!raw||!Array.isArray(raw.records))throw new Error('Invalid state');
      if(raw.keyTag===this.keyTag())for(const [id,record] of raw.records.slice(0,200))if(validTask(id)&&Number.isSafeInteger(record?.messageId)&&typeof record?.digest==='string')this.sent.set(id,record);
    } catch(e){if(e.code!=='ENOENT')throw e;}
    this.botId=identity.id;
  }
  keyTag(){return createHmac('sha256',this.bridge.token).update('same-bot-state-v1').digest('hex');}
  isReady(){return this.botId!==null&&Date.now()-this.lastPoll<90000;}
  canNotify(task){return this.isReady()&&routineNoticeEligible(task)&&Buffer.byteLength(approvalText(task),'utf8')<=3800&&Date.now()>=this.nextAttempt;}
  async persist(){
    const tmp=this.stateFile+'.tmp';
    await writeFile(tmp,JSON.stringify({keyTag:this.keyTag(),records:[...this.sent]}),{mode:0o600});
    await rename(tmp,this.stateFile);
  }
  async notify(){
    if(this.busy||!this.isReady()||Date.now()<this.nextAttempt)return;
    this.busy=true;
    try{
      const tasks=await this.bridge.pending(),active=new Set(tasks.map(t=>t.task_id));
      for(const id of this.sent.keys())if(!active.has(id))this.sent.delete(id);
      for(const t of tasks.filter(t=>this.canNotify(t)&&!this.sent.has(t.task_id)).slice(0,3)){
        const message=await this.call('sendMessage',{chat_id:this.owner,text:approvalText(t),link_preview_options:{is_disabled:true},reply_markup:{inline_keyboard:[
          [{text:'Approve',callback_data:approvalButton(this.bridge.token,t,'a')},{text:'Reject',callback_data:approvalButton(this.bridge.token,t,'d')}],
          [{text:'Review on web',url:this.bridge.origin+approvalPath(t.task_id,'approve')}],
        ]}});
        if(!Number.isSafeInteger(message?.message_id)||String(message.chat?.id)!==this.owner)throw new Error('Unverified sent message');
        this.sent.set(t.task_id,{messageId:message.message_id,digest:taskDigest(t)});
        await this.persist();
      }
      await this.persist();
    }finally{this.busy=false;}
  }
  validMarkup(message,task){
    const rows=message.reply_markup?.inline_keyboard;
    if(!Array.isArray(rows)||rows.length!==2||rows[0]?.length!==2||rows[1]?.length!==1)return false;
    return rows[0][0]?.text==='Approve'&&rows[0][0]?.callback_data===approvalButton(this.bridge.token,task,'a')
      &&rows[0][1]?.text==='Reject'&&rows[0][1]?.callback_data===approvalButton(this.bridge.token,task,'d')
      &&rows[1][0]?.text==='Review on web'&&rows[1][0]?.url===this.bridge.origin+approvalPath(task.task_id,'approve');
  }
  async decision(query){
    const parsed=verifiedCallback(query,this.owner,this.botId);
    if(!parsed)return;
    let message='Decision not confirmed. Review on web.',confirmed=false;
    try{
      const task=(await this.bridge.pending()).find(t=>t.task_id===parsed.task);
      const record=this.sent.get(parsed.task);
      if(!routineNoticeEligible(task)||!record||record.messageId!==query.message.message_id
         ||record.digest!==taskDigest(task)||query.message.edit_date!==undefined||query.message.text!==approvalText(task)
         ||!this.validMarkup(query.message,task)
         ||!equal(parsed.mac,sign(this.bridge.token,task,parsed.intent)))throw new Error('Changed or unverified task/message');
      const intent=parsed.intent==='a'?'approve':'deny';
      const result=await this.bridge.resolve(task.task_id,intent,taskDigest(task),{routineOnly:true});
      confirmed=result?.task_id===task.task_id&&(intent==='approve'
        ? result.approved===true&&['queued','running','completed','failed'].includes(result.status)
        : result.status==='cancelled');
      if(confirmed)message=(intent==='approve'?'Approved: ':'Rejected: ')+result.status;
    }catch{/* no false success */}
    await this.call('answerCallbackQuery',{callback_query_id:query.id,text:message,show_alert:true}).catch(()=>{});
    if(confirmed){
      await this.call('editMessageReplyMarkup',{chat_id:this.owner,message_id:query.message.message_id,reply_markup:{inline_keyboard:[]}}).catch(()=>{});
      console.log(JSON.stringify({event:'same_bot_owner_decision_recorded',task:parsed.task,intent:parsed.intent}));
    }
  }
  async filterUpdates(envelope){
    if(envelope?.ok!==true||!Array.isArray(envelope.result))return envelope;
    const result=[];
    for(const update of envelope.result){
      if(typeof update?.callback_query?.data==='string'&&update.callback_query.data.startsWith('ha1:')){
        // Preserve update IDs for PTB offset advancement even if every update
        // was an approval. Never deliver approval callbacks to model handlers.
        if(Number.isSafeInteger(update.update_id)){
          await this.decision(update.callback_query);
          result.push({update_id:update.update_id});
        }
      }else result.push(update);
    }
    return {...envelope,result};
  }
  async poll(params){
    if(this.polling)return {status:409,envelope:{ok:false,error_code:409,description:'Another poll is active'}};
    this.polling=true;
    try{
      const response=await this.telegram('getUpdates',params,Math.max(15000,(params.timeout||0)*1000+12000));
      if(response.status===200&&response.envelope?.ok===true)this.lastPoll=Date.now();
      return {...response,envelope:await this.filterUpdates(response.envelope)};
    }finally{this.polling=false;}
  }
  // Only Telegram's existing token is accepted. All supplied values are
  // bounded poll parameters, never user identities, updates or decisions.
  server(){
    const server=createServer(async(req,res)=>{
      const send=(status,data)=>{if(!res.destroyed){res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));}};
      try{
        if(req.method!=='POST'||req.url!=='/getUpdates'||!equal(req.headers.authorization,'Bearer '+this.bridge.botToken))return send(403,{ok:false,error_code:403,description:'Forbidden'});
        let size=0;const chunks=[];
        for await(const chunk of req){size+=chunk.length;if(size>8192)return send(413,{ok:false,error_code:413,description:'Request too large'});chunks.push(chunk);}
        const params=JSON.parse(Buffer.concat(chunks).toString('utf8'));
        if(!params||typeof params!=='object'||Array.isArray(params)||Object.keys(params).some(k=>!['offset','limit','timeout','allowed_updates'].includes(k)))return send(400,{ok:false,error_code:400,description:'Invalid poll parameters'});
        for(const [key,low,high] of [['offset',0,Number.MAX_SAFE_INTEGER],['limit',1,100],['timeout',0,50]]){
          if(params[key]!==undefined&&(!Number.isSafeInteger(params[key])||params[key]<low||params[key]>high))return send(400,{ok:false,error_code:400,description:'Invalid poll parameters'});
        }
        if(params.allowed_updates!==undefined&&(!Array.isArray(params.allowed_updates)||params.allowed_updates.length>64||params.allowed_updates.some(x=>typeof x!=='string'||!/^[a-z_]{1,60}$/.test(x))))return send(400,{ok:false,error_code:400,description:'Invalid update types'});
        // Keep callbacks included when native explicitly specifies update types.
        if(Array.isArray(params.allowed_updates)&&params.allowed_updates.length&&!params.allowed_updates.includes('callback_query'))params.allowed_updates.push('callback_query');
        const result=await this.poll(params);send(result.status,result.envelope);
      }catch{send(502,{ok:false,error_code:502,description:'Telegram polling relay unavailable'});}
    });
    server.requestTimeout=75000;
    server.headersTimeout=10000;
    return server;
  }
}
