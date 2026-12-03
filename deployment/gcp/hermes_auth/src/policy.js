export const MCP_RESOURCE = 'https://relay-gcp.bchbenjamin.in/pi/mcp/mcp';
export const PUBLIC_SCOPES = Object.freeze([
  'context:read', 'context:write', 'nodes:read', 'files:read', 'files:write',
  'terminal:execute', 'services:manage', 'deploy:execute', 'sessions:read',
  'box:read', 'box:execute', 'beeper:read',
]);
export const RESERVED_SCOPES = Object.freeze(['nodes:admin', 'tasks:approve']);
export const OIDC_SCOPES = Object.freeze(['openid', 'offline_access', ...PUBLIC_SCOPES]);

const CHATGPT_REDIRECTS = [
  /^https:\/\/chatgpt\.com\/connector_platform_oauth_redirect$/,
  /^https:\/\/chatgpt\.com\/connector\/oauth\/[A-Za-z0-9_-]+$/,
];

export function exactRedirectAllowed(uri, additional = []) {
  if (typeof uri !== 'string' || uri.length > 2048) return false;
  const patterns = [...CHATGPT_REDIRECTS, ...additional];
  return patterns.some((pattern) => pattern instanceof RegExp ? pattern.test(uri) : uri === pattern);
}

export function filterGrantedScopes(requested) {
  const values = new Set(String(requested || '').split(/\s+/).filter(Boolean));
  if ([...values].some((scope) => RESERVED_SCOPES.includes(scope))) return null;
  return [...values].filter((scope) => OIDC_SCOPES.includes(scope)).sort();
}

export function metadataUrls(issuer, resource) {
  const origin = new URL(issuer).origin;
  const path = new URL(issuer).pathname.replace(/^\//, '');
  const resourcePath = new URL(resource).pathname.replace(/^\//, '');
  return {
    issuer,
    authorizationServerMetadata: `${origin}/.well-known/oauth-authorization-server${path ? `/${path}` : ''}`,
    openidConfiguration: `${issuer}/.well-known/openid-configuration`,
    protectedResourceMetadata: `${origin}/.well-known/oauth-protected-resource/${resourcePath}`,
  };
}

export function supportedClientIdDocument(clientId) {
  try {
    const parsed = new URL(clientId);
    return parsed.protocol === 'https:' && parsed.hostname === 'chatgpt.com'
      && /^\/oauth(?:\/[A-Za-z0-9_-]+)?\/client\.json$/.test(parsed.pathname);
  } catch { return false; }
}

export function supportedChatGptCimdClient(client) {
  if (!client || !supportedClientIdDocument(client.clientId)) return false;
  const redirects = client.redirectUris;
  if (!Array.isArray(redirects) || redirects.length === 0 || !redirects.every((uri) => exactRedirectAllowed(uri))) return false;
  return ['none', 'private_key_jwt'].includes(client.tokenEndpointAuthMethod);
}

// Form data is untrusted. Only explicit checkbox values inside the verified
// OAuth request may be granted; no hidden grant-all default.
export function selectedConsentScopes(requested, body) {
  if (!Array.isArray(requested) || body?.consent_version !== '1') throw new Error('Invalid consent selection');
  const requestedSet=new Set(requested);
  for (const [key,value] of Object.entries(body)) {
    if (key.startsWith('allow:') && (!requestedSet.has(key.slice(6)) || value !== 'yes')) throw new Error('Unexpected permission selection');
  }
  const allowed=requested.filter(scope=>scope==='openid' || body['allow:'+scope]==='yes');
  return {allowed,denied:requested.filter(scope=>!allowed.includes(scope))};
}
