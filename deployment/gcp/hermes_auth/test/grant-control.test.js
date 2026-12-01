import { test } from 'node:test';
import assert from 'node:assert/strict';
import { duration, sessionBinding, setGrantPolicy, listGrants, ACTIVE_POLICY, ACCESS_SECONDS } from '../src/grant-control.js';
import { supportedChatGptCimdClient } from '../src/policy.js';
const client={clientId:'https://chatgpt.com/oauth/client.json',redirectUris:['https://chatgpt.com/connector_platform_oauth_redirect'],tokenEndpointAuthMethod:'private_key_jwt',grantTypeAllowed:g=>g==='refresh_token'};
test('approved MCP-only grant outlives login session, other clients stay bound',()=>{
 const source={scopes:new Set(['nodes:read']),grantId:'approved'};
 assert.equal(sessionBinding(client,source,supportedChatGptCimdClient),false);
 assert.equal(sessionBinding({...client,clientId:'https://evil.invalid/oauth/client.json'},source,supportedChatGptCimdClient),true);
 assert.equal(sessionBinding(client,{...source,grantId:undefined},supportedChatGptCimdClient),true);
 assert.equal(ACCESS_SECONDS,3600);
});
test('only supported bounded grant durations',()=>{
 for(const n of [3600,86400,604800,2592000,7776000]) assert.equal(duration(String(n)),n);
 for(const n of [0,-1,Infinity,7776001,'forever']) assert.throws(()=>duration(n));
});
test('owner policy uses bounded parameterized writes and permanent deny tombstones',async()=>{
 const calls=[]; const db={query:async(sql,args)=>{calls.push({sql,args});return {rowCount:1,rows:[]}}};
 assert.equal(await setGrantPolicy(db,'owner','grant_1',86400),true);
 assert.deepEqual(calls[0].args,['grant_1','owner',86400,false]);
 assert.match(calls[0].sql,/accountId' =?\s*\$2|accountId'=\$2/);
 assert.match(calls[0].sql,/LEAST\(g.expires_at/);
 assert.match(calls[0].sql,/revoked'<>\x27true\x27/);
 await setGrantPolicy(db,'owner','grant_1',null,true);
 assert.deepEqual(calls[1].args,['grant_1','owner',0,true]);
 assert.match(ACTIVE_POLICY,/deadline/);
 assert.match(ACTIVE_POLICY,/revoked/);
 assert.match(ACTIVE_POLICY,/t.grant_id/);
 await assert.rejects(setGrantPolicy(db,'owner','../../bad',86400));
 await listGrants(db,'owner');
 assert.deepEqual(calls[2].args,['owner']);
 assert.doesNotMatch(calls[2].sql,/SELECT g\.payload\s*[,\n]/);
});
