// A separate approval bot, not a plugin or tool of the model-facing gateway.
// Never poll the existing Coneale bot token; it is owned by the native upstream Hermes runtime.
import { createHmac, timingSafeEqual } from 'node:crypto';
import { readFile, writeFile, rename } from 'node:fs/promises';
import { validTask, taskDigest, approvalPath } from './approval-bridge.js';

export function routineNoticeEligible(task) {
  return task?.approval_level==='routine' && task.payload && typeof task.payload==='object' && validTask(task.task_id)
    && !/credential|password|secret|api[_-]?key|token|\.env|\.ssh|private[_-]?key/i.test(JSON.stringify(task.payload))
    && Buffer.byteLength(JSON.stringify(task.payload),'utf8')<=1800
    && Buffer.byteLength(String(task.client_id),'utf8')<=240
    && Buffer.byteLength(String(task.target_node),'utf8')<=160;
}
const signature=(token,task,intent)=>createHmac('sha256',token)
  .update('hermes-owner-approval-v1:'+intent+':'+taskDigest(task))
  .digest('base64url').slice(0,24);
export function callbackData(token,task,intent) {
  if(!routineNoticeEligible(task)||!['a','d'].includes(intent))throw new Error('Not a routine decision');
  return 'ha1:'+intent+':'+task.task_id.slice(5)+':'+signature(token,task,intent);
}
export function verifiedCallback(query,ownerId,botId) {
  const m=query?.message;
  if(typeof query?.id!=='string'||query.id.length>128||query.from?.is_bot!==false
    ||String(query.from?.id)!==String(ownerId)||m?.chat?.type!=='private'
    ||String(m.chat.id)!==String(ownerId)||m.from?.is_bot!==true
    ||String(m.from.id)!==String(botId)
    ||!Number.isSafeInteger(m.message_id)||m.message_id<=0
    ||typeof query.data!=='string')return null;
  const match=/^ha1:([ad]):([a-f0-9]{24}):([A-Za-z0-9_-]{24})$/.exec(query.data);
  return match?{intent:match[1],task:'task_'+match[2],mac:match[3]}:null;
}
export class TelegramApprovalBot {
  constructor({token,primaryToken,ownerId,bridge,stateFile,fetcher=fetch}) {
    if(!token||!primaryToken||token===primaryToken||!(/^[1-9][0-9]{0,19}$/).test(String(ownerId))||!stateFile)
      throw new Error('Separate approval bot configuration required');
    Object.assign(this,{token,primaryToken,ownerId:String(ownerId),bridge,stateFile,fetcher});
    this.sent=new Set();this.offset=0;this.botId=null;this.busy=false;this.nextAttempt=0;
  }
  async telegram(method,body={},token=this.token,timeout=12000) {
    const res=await this.fetcher('https://api.telegram.org/bot'+token+'/'+method,{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),
      signal:AbortSignal.timeout(timeout),redirect:'error',
    });
    const data=await res.json();
    if(res.status===429)this.nextAttempt=Date.now()+1000*Math.min(3600,Math.max(15,Number(data.parameters?.retry_after)||60));
    if(!res.ok||!data.ok)throw new Error('Telegram request failed: '+method);
    return data.result;
  }
  async init() {
    const own=await this.telegram('getMe'),primary=await this.telegram('getMe',{},this.primaryToken);
    if(!own?.is_bot||!primary?.is_bot||!Number.isSafeInteger(own.id)||own.id===primary.id)throw new Error('Approval bot must be distinct');
    const webhook=await this.telegram('getWebhookInfo');
    if(webhook?.url!=='' )throw new Error('Approval bot already has a webhook');
    const chat=await this.telegram('getChat',{chat_id:this.ownerId});
    if(chat?.type!=='private'||String(chat.id)!==this.ownerId)throw new Error('Owner chat not verified');
    try {
      const state=JSON.parse(await readFile(this.stateFile,'utf8'));
      if(!Number.isSafeInteger(state.offset)||state.offset<0||!Array.isArray(state.sent))throw new Error('Invalid approval bot state');
      this.offset=state.offset;this.sent=new Set(state.sent.filter(validTask).slice(0,200));
    } catch(e) {if(e.code!=='ENOENT')throw e;}
    this.botId=own.id;
  }
  async persist() {
    const tmp=this.stateFile+'.tmp';
    await writeFile(tmp,JSON.stringify({offset:this.offset,sent:[...this.sent]}),{mode:0o600});
    await rename(tmp,this.stateFile);
  }
  async deliver(task) {
    const text='Coneale routine task — your decision required\nTask: '+task.task_id
      +'\nRequester: '+String(task.client_id)+'\nDevice: '+String(task.target_node)
      +'\nOperation: '+String(task.operation)+'\nExact payload:\n'+JSON.stringify(task.payload)
      +'\nOnly approve if you intend this exact operation.';
    if(Buffer.byteLength(text,'utf8')>3800)throw new Error('Notice exceeds bound');
    await this.telegram('sendMessage',{chat_id:this.ownerId,text,link_preview_options:{is_disabled:true},
      reply_markup:{inline_keyboard:[[{text:'Approve',callback_data:callbackData(this.token,task,'a')},
      {text:'Reject',callback_data:callbackData(this.token,task,'d')}],
      [{text:'Review on web',url:this.bridge.origin+approvalPath(task.task_id,'approve')}]]}});
    this.sent.add(task.task_id);await this.persist();
  }
  async decision(query) {
    const parsed=verifiedCallback(query,this.ownerId,this.botId);
    if(!parsed)return; // ignore unauthorized/group/forwarded callbacks
    let message='Not confirmed. Open the owner portal.';
    let confirmed=false;
    try {
      const task=(await this.bridge.pending()).find(t=>t.task_id===parsed.task);
      if(!routineNoticeEligible(task)||!this.sent.has(parsed.task))throw new Error('Unavailable or critical task');
      const expected=signature(this.token,task,parsed.intent);
      if(!timingSafeEqual(Buffer.from(expected),Buffer.from(parsed.mac)))throw new Error('Changed task');
      const intent=parsed.intent==='a'?'approve':'deny';
      const result=await this.bridge.resolve(task.task_id,intent,taskDigest(task),{routineOnly:true});
      confirmed=result?.task_id===task.task_id&&(intent==='approve'
        ? result.approved===true&&['queued','running','completed','failed'].includes(result.status)
        : result.status==='cancelled');
      if(confirmed)message=(intent==='approve'?'Approved: ':'Rejected: ')+result.status;
    } catch { /* never report a decision as successful if not confirmed */ }
    await this.telegram('answerCallbackQuery',{callback_query_id:query.id,text:message,show_alert:true});
    if(confirmed) {
      await this.telegram('editMessageReplyMarkup',{chat_id:this.ownerId,message_id:query.message.message_id,reply_markup:{inline_keyboard:[]}}).catch(()=>{});
      console.log(JSON.stringify({event:'telegram_owner_decision_recorded',task:parsed.task,intent:parsed.intent}));
    }
  }
  async tick() {
    if(this.busy||!this.botId||Date.now()<this.nextAttempt)return;
    this.busy=true;
    try {
      const tasks=await this.bridge.pending(),active=new Set(tasks.map(t=>t.task_id));
      for(const id of this.sent)if(!active.has(id))this.sent.delete(id);
      for(const task of tasks.filter(t=>routineNoticeEligible(t)&&!this.sent.has(t.task_id)).slice(0,3))await this.deliver(task);
      const updates=await this.telegram('getUpdates',{offset:this.offset,limit:20,timeout:0,allowed_updates:['callback_query']});
      if(!Array.isArray(updates))throw new Error('Invalid Telegram updates');
      for(const update of updates) {
        if(!Number.isSafeInteger(update.update_id)||update.update_id<this.offset)continue;
        if(update.callback_query)await this.decision(update.callback_query);
        this.offset=update.update_id+1;await this.persist();
      }
      await this.persist();
    } finally {this.busy=false;}
  }
}
