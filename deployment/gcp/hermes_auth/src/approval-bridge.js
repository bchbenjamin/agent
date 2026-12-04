import { createHash } from 'node:crypto';
import { readFile, writeFile, rename } from 'node:fs/promises';
const TASK = /^task_[a-f0-9]{24}$/;
export const validTask = id => typeof id === 'string' && TASK.test(id);
export const validIntent = value => ['approve','deny'].includes(value);
export function taskDigest(task) {
  return createHash('sha256').update(JSON.stringify([task.task_id,task.target_node,task.operation,task.payload,task.client_id,task.created_at])).digest('hex');
}
export function approvalPath(id, intent) {
  if (!validTask(id) || !validIntent(intent)) throw new Error('Invalid approval selection');
  return '/pi/auth/approvals?task='+id+'&intent='+intent;
}
export function notice(task, origin, chatId) {
  if (!validTask(task.task_id)) throw new Error('Invalid task');
  return {chat_id:chatId,link_preview_options:{is_disabled:true},text:'Coneale external task awaiting owner approval\nTask: '+task.task_id+'\nRequester: '+String(task.client_id).slice(0,120)+'\nNode: '+String(task.target_node).slice(0,80)+'\nOperation: '+String(task.operation).slice(0,80)+'\nReview the exact command in the secure owner portal. No operation has been approved.',
    reply_markup:{inline_keyboard:[[{text:'Review & approve',url:origin+approvalPath(task.task_id,'approve')},{text:'Review & deny',url:origin+approvalPath(task.task_id,'deny')}]]}};
}
export class ApprovalBridge {
  constructor({token,botToken,chatId,origin,stateFile,apiBase='http://127.0.0.1:8000',fetcher=fetch}) {
    if (!token || !origin) throw new Error('Missing approval configuration');
    this.token=token; this.botToken=botToken; this.chatId=chatId; this.origin=origin;
    this.stateFile=stateFile; this.apiBase=apiBase; this.fetcher=fetcher; this.nextAttempt=0; this.sent=new Set(); this.busy=false; this.shouldNotify=()=>true;
  }
  async api(path,method='GET') {
    const response=await this.fetcher(this.apiBase+'/v1/tasks'+path,{method,headers:{Authorization:'Bearer '+this.token},redirect:'error',signal:AbortSignal.timeout(8000)});
    if (!response.ok) throw new Error('Approval API HTTP '+response.status);
    return response.json();
  }
  async pending() {
    const data=await this.api('/pending-approval?limit=200');
    if (!Array.isArray(data.tasks)) throw new Error('Invalid pending list');
    return data.tasks.filter(t=>validTask(t.task_id)&&t.status==='approval_required'&&t.requires_approval===true&&!t.approved);
  }
  async resolve(id,intent,digest,{routineOnly=false,criticalAuthenticated=false}={}) {
    if (!validTask(id)||!validIntent(intent)||typeof digest!=='string') throw new Error('Invalid approval request');
    const task=(await this.pending()).find(t=>t.task_id===id);
    if (!task||taskDigest(task)!==digest) throw new Error('Task changed or no longer pending');
    if (routineOnly&&task.approval_level!=='routine') throw new Error('Critical task requires web review');
    if (intent==='approve'&&task.approval_level!=='routine'&&!criticalAuthenticated) throw new Error('Fresh authentication required');
    return this.api('/'+id+'/'+(intent==='approve'?'approve':'cancel'),'POST');
  }
  async load() {
    if (!this.stateFile) return;
    try {
      const saved=JSON.parse(await readFile(this.stateFile,'utf8'));
      if (!Array.isArray(saved)) throw new Error('Invalid approval notification state');
      this.sent=new Set(saved.filter(validTask).slice(0,200));
    } catch(e) { if(e.code!=='ENOENT') throw e; }
  }
  async persist() {
    if (!this.stateFile) return;
    const temp=this.stateFile+'.tmp';
    await writeFile(temp,JSON.stringify([...this.sent]),{mode:0o600});
    await rename(temp,this.stateFile);
  }
  async tick() {
    if (this.busy||!this.botToken||!this.chatId||Date.now()<this.nextAttempt) return;
    this.busy=true;
    try {
      const tasks=await this.pending(), active=new Set(tasks.map(t=>t.task_id));
      for(const id of this.sent) if(!active.has(id)) this.sent.delete(id);
      await this.persist();
      // Bounded sends each cycle; preserve successful deliveries across restart.
      for(const task of tasks.filter(t=>!this.sent.has(t.task_id)&&this.shouldNotify(t)).slice(0,5)) {
        const response=await this.fetcher('https://api.telegram.org/bot'+this.botToken+'/sendMessage',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(notice(task,this.origin,this.chatId)),redirect:'error',signal:AbortSignal.timeout(10000)});
        const result=await response.json();
        if(response.status===429){
          this.nextAttempt=Date.now()+1000*Math.max(15,Math.min(3600,Number(result.parameters?.retry_after)||60));
          throw new Error('Telegram rate limited');
        }
        if(!response.ok || !result.ok) throw new Error('Telegram delivery failed');
        this.sent.add(task.task_id); await this.persist();
      }
    } finally {this.busy=false;}
  }
}
