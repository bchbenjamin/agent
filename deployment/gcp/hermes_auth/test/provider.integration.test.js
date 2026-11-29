import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { generateKeyPairSync, randomBytes } from 'node:crypto';
import { createServer } from 'node:net';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawn } from 'node:child_process';
import { exactRedirectAllowed, supportedClientIdDocument, supportedChatGptCimdClient } from '../src/policy.js';

let child;
let base;
let temp;
let output = '';

async function freePort() {
  const server = createServer();
  await new Promise((resolve, reject) => server.listen(0, '127.0.0.1', resolve).once('error', reject));
  const { port } = server.address();
  await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
  return port;
}

async function waitFor(url) {
  const end = Date.now() + 10000;
  while (Date.now() < end) {
    if (child.exitCode !== null) throw new Error(`Auth server exited during startup: ${output.slice(-2000)}`);
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(250) });
      if (response.ok) return;
    } catch {}
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(`Auth server did not start: ${output.slice(-2000)}`);
}

before(async () => {
  temp = await mkdtemp(join(tmpdir(), 'hermes-oauth-test-'));
  const localPort = await freePort();
  const privatePort = await freePort();
  const { privateKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
  const jwk = privateKey.export({ format: 'jwk' });
  Object.assign(jwk, { kid: 'test-signing-key', use: 'sig', alg: 'RS256' });
  const jwksPath = join(temp, 'jwks.json');
  await writeFile(jwksPath, JSON.stringify({ keys: [jwk] }), { mode: 0o600 });
  const issuer = 'https://relay-gcp.bchbenjamin.in/pi';
  base = `http://127.0.0.1:${localPort}`;
  const env = {
    ...process.env,
    NODE_ENV: 'test',
    OIDC_ISSUER: issuer,
    OIDC_RESOURCE: 'https://relay-gcp.bchbenjamin.in/pi/mcp/mcp',
    OIDC_COOKIE_KEY: randomBytes(48).toString('base64url'),
    OIDC_JWKS_FILE: jwksPath,
    OIDC_LOCAL_PORT: String(localPort),
    OIDC_PRIVATE_PORT: String(privatePort),
    OIDC_TAILNET_BIND: '127.0.0.1',
    PAI_OAUTH_INTROSPECTION_ID: 'pai-resource-server-test',
    PAI_OAUTH_INTROSPECTION_SECRET: randomBytes(32).toString('base64url'),
    HERMES_AUTH_DATABASE_URL: 'postgres://test:test@127.0.0.1:1/test',
    HERMES_OWNER_USER_ID: 'owner-fixture',
    HERMES_OWNER_EMAIL: 'owner@example.test',
    HERMES_PASSWORD_HASH: '0123456789abcdef0123456789abcdef:' + '0'.repeat(128),
    HERMES_TOTP_SECRET: 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ',
  };
  child = spawn(process.execPath, ['src/server.js'], { cwd: new URL('..', import.meta.url), env, stdio: ['ignore','pipe','pipe'] });
  child.stdout.on('data', (chunk) => { output += chunk.toString(); });
  child.stderr.on('data', (chunk) => { output += chunk.toString(); });
  await waitFor(`${base}/health`);
});

after(async () => {
  if (child && child.exitCode === null) {
    child.kill('SIGTERM');
    await new Promise((resolve) => child.once('exit', resolve));
  }
  if (temp) await rm(temp, { recursive: true, force: true });
});

test('OAuth discovery publishes issuer, audience flow, PKCE, CIMD, and revocation', async () => {
  const forwardHeaders = { host: 'relay-gcp.bchbenjamin.in', 'x-forwarded-host': 'relay-gcp.bchbenjamin.in', 'x-forwarded-proto': 'https' };
  const metadataResponse = await fetch(`${base}/pi/.well-known/openid-configuration`, { headers: forwardHeaders });
  assert.equal(metadataResponse.status, 200, output.slice(-1500));
  const metadata = await metadataResponse.json();
  assert.equal(metadata.issuer, 'https://relay-gcp.bchbenjamin.in/pi');
  assert.equal(metadata.authorization_endpoint, `${metadata.issuer}/auth`);
  assert.equal(metadata.token_endpoint, `${metadata.issuer}/token`);
  assert.equal(metadata.registration_endpoint, undefined);
  assert.equal(metadata.revocation_endpoint, `${metadata.issuer}/token/revocation`);
  assert.deepEqual(metadata.code_challenge_methods_supported, ['S256']);
  assert.deepEqual([...metadata.token_endpoint_auth_methods_supported].sort(), ['client_secret_basic','none','private_key_jwt']);
  assert.equal(metadata.authorization_response_iss_parameter_supported, true);
  assert.equal(metadata.client_id_metadata_document_supported, true);

  const asResponse = await fetch(`${base}/.well-known/oauth-authorization-server/pi`);
  assert.equal(asResponse.status, 200);
  assert.equal((await asResponse.json()).issuer, metadata.issuer);

  const protectedResponse = await fetch(`${base}/.well-known/oauth-protected-resource/pi/mcp/mcp`);
  assert.equal(protectedResponse.status, 200);
  const protectedMetadata = await protectedResponse.json();
  assert.equal(protectedMetadata.resource, 'https://relay-gcp.bchbenjamin.in/pi/mcp/mcp');
  assert.deepEqual(protectedMetadata.authorization_servers, [metadata.issuer]);
});

test('CIMD accepts only ChatGPT-hosted client documents', () => {
  assert.equal(supportedClientIdDocument('https://chatgpt.com/oauth/client.json'), true);
  assert.equal(supportedClientIdDocument('https://chatgpt.com/oauth/callback-123/client.json'), true);
  assert.equal(supportedClientIdDocument('https://evil.example/oauth/client.json'), false);
  assert.equal(supportedClientIdDocument('http://chatgpt.com/oauth/client.json'), false);
});

test('resource audience is required and private introspection rejects unauthenticated requests', async () => {
  const response = await fetch(`${base}/pi/token/introspection`, { method: 'POST', body: 'token=invalid', headers: { 'content-type':'application/x-www-form-urlencoded' } });
  assert.equal(response.status, 400, output.slice(-1500));
  const badResource = await fetch(`${base}/pi/auth?client_id=missing&response_type=code&redirect_uri=https%3A%2F%2Fchatgpt.com%2Fconnector_platform_oauth_redirect&scope=openid&state=x&code_challenge=abc&code_challenge_method=S256&resource=https%3A%2F%2Fevil.example`);
  assert.ok([400,401].includes(badResource.status));
});

test('redirect URI and CIMD client policy are exact and owner-safe', () => {
  assert.equal(exactRedirectAllowed('https://chatgpt.com/connector_platform_oauth_redirect'), true);
  assert.equal(exactRedirectAllowed('https://chatgpt.com.evil.invalid/connector_platform_oauth_redirect'), false);
  assert.equal(exactRedirectAllowed('https://chatgpt.com/connector_platform_oauth_redirect/evil'), false);
  assert.equal(supportedChatGptCimdClient({clientId:'https://chatgpt.com/oauth/client.json',redirectUris:['https://chatgpt.com/connector_platform_oauth_redirect'],tokenEndpointAuthMethod:'none'}), true);
  assert.equal(supportedChatGptCimdClient({clientId:'https://chatgpt.com/oauth/client.json',redirectUris:['https://chatgpt.com/connector_platform_oauth_redirect'],tokenEndpointAuthMethod:'private_key_jwt'}), true);
  assert.equal(supportedChatGptCimdClient({clientId:'https://chatgpt.com/oauth/client.json',redirectUris:['https://evil.invalid/callback'],tokenEndpointAuthMethod:'none'}), false);
});


test('authorization endpoint enforces exact redirect URIs and PKCE S256', async () => {
  const headers = { host: 'relay-gcp.bchbenjamin.in', 'x-forwarded-host': 'relay-gcp.bchbenjamin.in', 'x-forwarded-proto': 'https' };
  const baseParams = {
    client_id: 'oauth-test-client', response_type: 'code',
    redirect_uri: 'https://chatgpt.com/connector_platform_oauth_redirect',
    scope: 'openid nodes:read', state: 'test-state',
    resource: 'https://relay-gcp.bchbenjamin.in/pi/mcp/mcp',
  };
  const badRedirect = new URLSearchParams({ ...baseParams, redirect_uri: 'https://evil.invalid/callback', code_challenge: 'a'.repeat(43), code_challenge_method: 'S256' });
  const badRedirectResponse = await fetch(`${base}/pi/auth?${badRedirect}`, { headers, redirect: 'manual' });
  assert.equal(badRedirectResponse.status, 400);

  const missingPkce = new URLSearchParams(baseParams);
  const missingPkceResponse = await fetch(`${base}/pi/auth?${missingPkce}`, { headers, redirect: 'manual' });
  assert.equal(missingPkceResponse.status, 303);
  const missingPkceError = new URL(missingPkceResponse.headers.get('location'));
  assert.equal(missingPkceError.searchParams.get('error'), 'invalid_request');
  assert.equal(missingPkceError.searchParams.get('iss'), 'https://relay-gcp.bchbenjamin.in/pi');

  const plainPkce = new URLSearchParams({ ...baseParams, code_challenge: 'a'.repeat(43), code_challenge_method: 'plain' });
  const plainPkceResponse = await fetch(`${base}/pi/auth?${plainPkce}`, { headers, redirect: 'manual' });
  assert.equal(plainPkceResponse.status, 303);
  assert.equal(new URL(plainPkceResponse.headers.get('location')).searchParams.get('error'), 'invalid_request');
});
