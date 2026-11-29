import Koa from 'koa';
import Router from '@koa/router';
import bodyParser from 'koa-bodyparser';
import mount from 'koa-mount';
import { errors } from 'oidc-provider';
import Provider, { interactionPolicy } from 'oidc-provider';
import { randomBytes, timingSafeEqual } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { renderInteraction, loginBody, consentBody } from './interaction-ui.js';
import { createPgAdapter, getPool, audit } from './pg-adapter.js';
import { authenticateOwner, recordOwnerLogin, requestId, setAuthDatabaseForTests } from './owner-auth.js';
import { filterGrantedScopes, MCP_RESOURCE, OIDC_SCOPES, PUBLIC_SCOPES, supportedClientIdDocument, supportedChatGptCimdClient } from './policy.js';

const REQUIRED = ['OIDC_ISSUER','OIDC_RESOURCE','OIDC_COOKIE_KEY','PAI_OAUTH_INTROSPECTION_ID','PAI_OAUTH_INTROSPECTION_SECRET','HERMES_AUTH_DATABASE_URL','HERMES_OWNER_USER_ID','HERMES_OWNER_EMAIL','HERMES_PASSWORD_HASH','HERMES_TOTP_SECRET'];
for (const key of REQUIRED) if (!process.env[key]) throw new Error(`Missing required environment variable: ${key}`);
const issuer = new URL(process.env.OIDC_ISSUER).toString().replace(/\/$/, '');
const resource = process.env.OIDC_RESOURCE;
if (resource !== MCP_RESOURCE) throw new Error('OIDC_RESOURCE must exactly match the registered Hermes MCP URI');
if (new URL(issuer).pathname !== '/pi') throw new Error('OIDC_ISSUER must use the verified /pi issuer path');
const keyset = JSON.parse(await readFile(process.env.OIDC_JWKS_FILE || '/var/lib/hermes-auth/oidc-jwks.json','utf8'));
if (!Array.isArray(keyset.keys) || !keyset.keys.some((key) => key.d && key.use === 'sig')) throw new Error('OIDC signing keyset is invalid');
const testMode = process.env.NODE_ENV === 'test';
const db = testMode ? {
  query: async (sql) => sql.includes('hermes_auth_limits')
    ? ({ rows: [{ attempts: 1 }], rowCount: 1 })
    : ({ rows: [], rowCount: 0 }),
} : getPool(process.env.HERMES_AUTH_DATABASE_URL);
if (testMode) setAuthDatabaseForTests(db);

const internalClientId = process.env.PAI_OAUTH_INTROSPECTION_ID;
const internalClientSecret = process.env.PAI_OAUTH_INTROSPECTION_SECRET;
const introspectionClient = {
  client_id: internalClientId,
  client_secret: internalClientSecret,
  token_endpoint_auth_method: 'client_secret_basic',
  grant_types: [],
  response_types: [],
  redirect_uris: [],
};
const basePolicy = interactionPolicy.base();
const provider = new Provider(issuer, {
  ...(testMode ? {} : { adapter: createPgAdapter(process.env.HERMES_AUTH_DATABASE_URL) }),
  clients: [introspectionClient, ...(testMode ? [{ client_id: 'oauth-test-client', client_name: 'OAuth test client', token_endpoint_auth_method: 'none', grant_types: ['authorization_code','refresh_token'], response_types: ['code'], redirect_uris: ['https://chatgpt.com/connector_platform_oauth_redirect'] }] : [])],
  clientAuthMethods: ['none','client_secret_basic','private_key_jwt'],
  clientDefaults: { token_endpoint_auth_method: 'none', grant_types: ['authorization_code','refresh_token'], response_types: ['code'] },
  jwks: keyset,
  scopes: OIDC_SCOPES,
  claims: { openid: ['sub'] },
  subjectTypes: ['public'],
  pkce: { required: () => true },
  rotateRefreshToken: true,
  issueRefreshToken: async (_ctx, client, source) => {
    if (!client.grantTypeAllowed('refresh_token')) return false;
    if (source.scopes.has('offline_access')) return true;
    if (supportedChatGptCimdClient(client) && source.grantId) return true;
    if (!source.grantId) return false;
    const grant = await provider.Grant.find(source.grantId);
    return String(grant?.getOIDCScope?.() || '').split(/\s+/).includes('offline_access');
  },
  ttl: { AccessToken: 300, AuthorizationCode: 60, IdToken: 300, RefreshToken: 60 * 60 * 24 * 30, Session: 60 * 60 * 12, Grant: 60 * 60 * 24 * 30 },
  cookies: { keys: [process.env.OIDC_COOKIE_KEY], short: { secure: true, sameSite: 'lax' }, long: { secure: true, sameSite: 'lax' } },
  interactions: { policy: basePolicy, url: (_ctx, interaction) => `${issuer}/auth/interaction/${interaction.uid}` },
  findAccount: async (_ctx, accountId) => accountId === process.env.HERMES_OWNER_USER_ID ? {
    accountId,
    async claims() { return { sub: accountId }; },
  } : undefined,
  features: {
    devInteractions: { enabled: false },
    clientCredentials: { enabled: false },
    deviceFlow: { enabled: false },
    introspection: { enabled: true, allowedPolicy: (_ctx, client) => client.clientId === internalClientId },
    revocation: { enabled: true },
    resourceIndicators: {
      enabled: true,
      defaultResource: async (_ctx, _client, oneOf) => oneOf?.length === 1 ? oneOf[0] : undefined,
      getResourceServerInfo: async (_ctx, requestedResource, client) => {
        if (requestedResource !== resource || client.clientId === internalClientId) throw new errors.InvalidTarget('Unsupported resource');
        return { scope: PUBLIC_SCOPES.join(' '), audience: resource, accessTokenTTL: 300, accessTokenFormat: 'opaque' };
      },
    },
    clientIdMetadataDocument: {
      enabled: true,
      ack: 'draft-03',
      allowFetch: async (_ctx, clientId) => supportedClientIdDocument(clientId),
      allowClient: async (_ctx, client) => supportedChatGptCimdClient(client),
    },
    pushedAuthorizationRequests: { enabled: false },
  },
  discovery: {
    authorization_response_iss_parameter_supported: true,
    code_challenge_methods_supported: ['S256'],
    client_id_metadata_document_supported: true,
    token_endpoint_auth_methods_supported: ['none','private_key_jwt','client_secret_basic'],
  },
  extraTokenClaims: async (ctx) => ({ resource: ctx.oidc.entities?.ResourceServer?.audience || resource }),
});

provider.on('authorization.success', async (ctx) => {
  const clientId = ctx.oidc.client?.clientId;
  await audit(db, 'authorization_success', ctx.oidc.session?.accountId, clientId, 'success', requestId(ctx));
});
provider.on('grant.revoked', async (ctx) => {
  await audit(db, 'grant_revoked', ctx.oidc.session?.accountId, ctx.oidc.client?.clientId, 'success', requestId(ctx));
});
provider.on('server_error', (ctx, error) => {
  console.error(JSON.stringify({ event: 'oauth_server_error', request_id: requestId(ctx), error: error?.name || 'Error' }));
});

provider.proxy = true;
provider.keys = [process.env.OIDC_COOKIE_KEY];
const app = new Koa();
app.proxy = true;
app.keys = [process.env.OIDC_COOKIE_KEY];
app.use(bodyParser({ enableTypes: ['json','form'], jsonLimit: '8kb', formLimit: '8kb' }));
const router = new Router({ prefix: '/pi' });
const metadataRouter = new Router();
function csrfToken() { return randomBytes(32).toString('base64url'); }
function csrfMatches(ctx, value) {
  const cookie = ctx.cookies.get('__Host-hermes-oauth-csrf');
  if (typeof cookie !== 'string' || typeof value !== 'string') return false;
  const a = Buffer.from(cookie); const b = Buffer.from(value);
  return a.length === b.length && timingSafeEqual(a,b);
}
function interactionPage(ctx, { title, subtitle, body, status=200 }) {
  const csrf = csrfToken();
  ctx.cookies.set('__Host-hermes-oauth-csrf', csrf, { httpOnly: true, secure: true, sameSite: 'strict', path: '/', maxAge: 300000 });
  const page=renderInteraction({ title, subtitle, body, csrf });
  ctx.status=status;
  ctx.type='html';
  ctx.set('Cache-Control','no-store');
  ctx.set('Referrer-Policy','no-referrer');
  ctx.set('Content-Security-Policy',page.policy);
  ctx.set('X-Content-Type-Options','nosniff');
  ctx.body=page.html;
}
function loginPage(ctx, error='', status=200) {
  return interactionPage(ctx,{title:'Sign in to Hermes',subtitle:'Your private identity.',body:loginBody(ctx.params.uid,error),status});
}
router.get('/auth/interaction/:uid', async (ctx) => {
  const details = await provider.interactionDetails(ctx.req, ctx.res);
  if (details.uid !== ctx.params.uid) { ctx.status = 400; ctx.body = 'Invalid interaction'; return; }
  const reqId = requestId(ctx);
  if (details.prompt.name === 'login') {
    return loginPage(ctx);
  }
  if (details.prompt.name === 'consent') {
    const requested = filterGrantedScopes(details.params.scope || '');
    if (!requested) { ctx.status = 400; ctx.body = 'Unsupported scope requested'; return; }
    const client = await provider.Client.find(details.params.client_id);
    return interactionPage(ctx,{title:'Authorize access',subtitle:'Stay in control.',body:consentBody(ctx.params.uid,client?.clientName || details.params.client_id,requested)});
  }
  ctx.status = 400; ctx.body = 'Unsupported authorization interaction';
});
router.post('/auth/interaction/:uid/login', async (ctx) => {
  const details = await provider.interactionDetails(ctx.req, ctx.res);
  if (details.uid !== ctx.params.uid || details.prompt.name !== 'login' || !csrfMatches(ctx, ctx.request.body?.csrf)) { ctx.status=403; ctx.body='Invalid request'; return; }
  try {
    const ownerId = await authenticateOwner(ctx.request.body?.method, ctx.request.body?.email, ctx.request.body?.credential, requestId(ctx));
    if (!ownerId) { await audit(db,'owner_login',null,null,'rejected',requestId(ctx)); return loginPage(ctx,'Invalid credentials or too many attempts. Try again with a fresh code.',401); }
    await recordOwnerLogin(ownerId, requestId(ctx));
    await provider.interactionFinished(ctx.req,ctx.res,{login:{accountId:ownerId}},{mergeWithLastSubmission:true});
  } catch (error) {
    console.error(JSON.stringify({event:'owner_login_unavailable',request_id:requestId(ctx),error:error?.name||'Error'}));
    return loginPage(ctx,'Owner authentication is temporarily unavailable. Please try again.',503);
  }
});
router.post('/auth/interaction/:uid/consent', async (ctx) => {
  const details = await provider.interactionDetails(ctx.req, ctx.res);
  if (details.uid !== ctx.params.uid || details.prompt.name !== 'consent' || !csrfMatches(ctx, ctx.request.body?.csrf)) { ctx.status=403; ctx.body='Invalid request'; return; }
  const ownerId = process.env.HERMES_OWNER_USER_ID;
  const requested = filterGrantedScopes(details.params.scope || '');
  if (!requested || !ownerId || details.session?.accountId !== ownerId) { ctx.status=403; ctx.body='Owner approval required'; return; }
  try {
    const clientId = details.params.client_id;
    let grant = details.grantId ? await provider.Grant.find(details.grantId) : undefined;
    if (grant && (grant.accountId !== ownerId || grant.clientId !== clientId)) throw new Error('Grant owner or client mismatch');
    if (!grant) grant = new provider.Grant({ accountId: ownerId, clientId });
    // oidc-provider also validates its global scope grant separately from the
    // resource-specific grant. Resource scopes must therefore appear in both.
    const oidc = requested;
    const resourceScopes = requested.filter((scope) => PUBLIC_SCOPES.includes(scope));
    if (oidc.length) grant.addOIDCScope(oidc.join(' '));
    if (resourceScopes.length) grant.addResourceScope(resource, resourceScopes.join(' '));
    const grantId = await grant.save();
    // Check the persisted record, not just the in-memory object. A stale or
    // incomplete grant otherwise causes oidc-provider to prompt endlessly.
    const saved = await provider.Grant.find(grantId);
    if (!saved || requested.some(scope=>!saved.getOIDCScope().split(/\s+/).includes(scope))
        || resourceScopes.some(scope=>!saved.getResourceScope(resource).split(/\s+/).includes(scope))) {
      throw new Error('Consent grant did not persist all approved scopes');
    }
    await audit(db,'client_consent',ownerId,clientId,'approved',requestId(ctx));
    await provider.interactionFinished(ctx.req,ctx.res,{consent:{grantId}},{mergeWithLastSubmission:true});
  } catch (error) {
    console.error(JSON.stringify({event:'consent_failed',request_id:requestId(ctx),error:error?.name||'Error'}));
    return interactionPage(ctx,{title:'Authorization interrupted',subtitle:'Try again.',body:'<div class="panel"><p>Hermes could not finish the consent request. Return to ChatGPT and reconnect to retry safely.</p></div>',status:503});
  }
});
router.post('/auth/interaction/:uid/deny', async (ctx) => {
  const details=await provider.interactionDetails(ctx.req,ctx.res);
  if (details.uid!==ctx.params.uid || details.prompt.name!=='consent' || !csrfMatches(ctx,ctx.request.body?.csrf)
      || details.session?.accountId!==process.env.HERMES_OWNER_USER_ID) {
    ctx.status=403;ctx.body='Invalid request';return;
  }
  await audit(db,'client_consent',details.session.accountId,details.params.client_id,'denied',requestId(ctx));
  await provider.interactionFinished(ctx.req,ctx.res,{error:'access_denied',error_description:'The owner declined access'},{mergeWithLastSubmission:false});
});
metadataRouter.get('/.well-known/oauth-protected-resource/pi/mcp/mcp', (ctx) => {
  ctx.body = { resource, authorization_servers: [issuer], scopes_supported: PUBLIC_SCOPES, bearer_methods_supported: ['header'] };
});
metadataRouter.get('/.well-known/oauth-authorization-server/pi', (ctx) => {
  ctx.body = {
    issuer,
    authorization_endpoint: `${issuer}/auth`,
    token_endpoint: `${issuer}/token`,
    jwks_uri: `${issuer}/jwks`,
    revocation_endpoint: `${issuer}/token/revocation`,
    introspection_endpoint: `${issuer}/token/introspection`,
    response_types_supported: ['code'],
    grant_types_supported: ['authorization_code','refresh_token'],
    scopes_supported: OIDC_SCOPES,
    code_challenge_methods_supported: ['S256'],
    token_endpoint_auth_methods_supported: ['none','private_key_jwt','client_secret_basic'],
    authorization_response_iss_parameter_supported: true,
    client_id_metadata_document_supported: true,
  };
});
metadataRouter.get('/health', (ctx) => { ctx.body = { status:'ok', revision:'consent-ui-v2' }; });
app.use(metadataRouter.routes());
app.use(metadataRouter.allowedMethods());
app.use(router.routes());
app.use(router.allowedMethods());
app.use(mount('/pi', provider));

const localServer = app.listen(Number(process.env.OIDC_LOCAL_PORT || 18083), '127.0.0.1');
const privateApp = new Koa();
privateApp.proxy = true;
privateApp.use(bodyParser({ enableTypes: ['form'], formLimit: '8kb' }));
privateApp.use(async (ctx, next) => {
  ctx.request.headers['x-forwarded-host'] = 'relay-gcp.bchbenjamin.in';
  ctx.request.headers['x-forwarded-proto'] = 'https';
  if (ctx.method !== 'POST' || ctx.path !== '/pi/token/introspection') { ctx.status = 404; ctx.body = 'Not found'; return; }
  await next();
});
privateApp.use(mount('/pi', provider));
const tailnetServer = privateApp.listen(Number(process.env.OIDC_PRIVATE_PORT || 18084), process.env.OIDC_TAILNET_BIND || '100.86.220.83');
console.log(JSON.stringify({event:'hermes_oauth_started',issuer,resource,local_port:18083,private_port:18084}));
async function shutdown() {
  await Promise.all([new Promise((resolve) => localServer.close(resolve)), new Promise((resolve) => tailnetServer.close(resolve))]);
  await getPool(process.env.HERMES_AUTH_DATABASE_URL).end();
  process.exit(0);
}
process.on('SIGTERM', shutdown);
process.on('SIGINT', shutdown);
