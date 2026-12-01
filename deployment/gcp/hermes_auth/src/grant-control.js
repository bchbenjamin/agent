// Owner-managed absolute grant deadlines. Reuse the existing durable adapter
// table; policy rows are not OIDC tokens and survive token/grant deletion.
export const DURATIONS = Object.freeze([3600,86400,604800,2592000,7776000]);
export const MAX_GRANT_SECONDS = DURATIONS.at(-1);
export const DEFAULT_GRANT_SECONDS = MAX_GRANT_SECONDS;
export const ACCESS_SECONDS = 3600;
export const POLICY_PREFIX = 'owner-grant-policy:';

export function duration(value) {
  const n = Number(value);
  if (!DURATIONS.includes(n)) throw new Error('Unsupported duration');
  return n;
}

// Any expired/revoked policy blocks reads of a grant AND all child tokens,
// even when oidc-provider requests ignoreExpiration. Tombstones are retained.
export const ACTIVE_POLICY = `NOT EXISTS (
  SELECT 1 FROM hermes_oidc_adapter p
  WHERE p.model_id = 'owner-grant-policy:' || CASE WHEN t.model_name='Grant' THEN t.model_id ELSE t.grant_id END
    AND p.model_name='OwnerGrantPolicy'
    AND (to_timestamp((p.payload->>'deadline')::bigint)<=now() OR p.payload->>'revoked'='true')
)`;

export async function listGrants(db, owner) {
  const {rows} = await db.query(`
    SELECT g.model_id AS id, g.payload->>'clientId' AS client,
      g.payload->'openid'->>'scope' AS scopes,
      to_timestamp((g.payload->>'iat')::bigint) AS created,
      LEAST(g.expires_at,to_timestamp((p.payload->>'deadline')::bigint)) AS expires,
      g.expires_at AS hard_expires,
      CASE WHEN p.payload->>'revoked'='true' THEN 'revoked'
           WHEN LEAST(g.expires_at,to_timestamp((p.payload->>'deadline')::bigint))<=now() THEN 'expired'
           ELSE 'active' END AS status,
      (SELECT max(to_timestamp((t.payload->>'iat')::bigint))
       FROM hermes_oidc_adapter t WHERE t.grant_id=g.model_id
         AND t.model_name='AccessToken') AS last_issued
    FROM hermes_oidc_adapter g
    LEFT JOIN hermes_oidc_adapter p ON p.model_id='owner-grant-policy:'||g.model_id
      AND p.model_name='OwnerGrantPolicy'
    WHERE g.model_name='Grant' AND g.payload->>'accountId'=$1
    ORDER BY g.expires_at DESC LIMIT 100`,[owner]);
  return rows;
}

// An existing active policy can be shortened or extended, but never past
// the original grant's hard expiry. Expired/revoked grants cannot be revived.
export async function setGrantPolicy(db, owner, id, seconds, revoke=false) {
  if (typeof id!=='string' || !/^[A-Za-z0-9_-]{1,256}$/.test(id)) throw new Error('Invalid grant');
  const ttl=revoke ? 0 : duration(seconds);
  const {rowCount}=await db.query(`
    INSERT INTO hermes_oidc_adapter(model_id,model_name,payload,expires_at)
    SELECT 'owner-grant-policy:'||g.model_id,'OwnerGrantPolicy',
      jsonb_build_object('revoked',$4::boolean,'deadline',floor(extract(epoch FROM LEAST(g.expires_at,now()+$3::integer*interval '1 second')))::bigint),
      NULL
    FROM hermes_oidc_adapter g
    WHERE g.model_id=$1 AND g.model_name='Grant' AND g.payload->>'accountId'=$2
      AND g.expires_at>now()
    ON CONFLICT(model_id) DO UPDATE
      SET payload=EXCLUDED.payload,expires_at=EXCLUDED.expires_at
      WHERE hermes_oidc_adapter.model_name='OwnerGrantPolicy'
        AND hermes_oidc_adapter.payload->>'revoked'<>'true'
        AND to_timestamp((hermes_oidc_adapter.payload->>'deadline')::bigint)>now()
    `,[id,owner,ttl,revoke]);
  return rowCount===1;
}

export function sessionBinding(client, source, isTrusted) {
  // Explicit consent and an independently revocable grant are still required.
  // ChatGPT's CIMD flow often omits offline_access. Do not tie that grant to
  // the short browser SSO session merely because the scope is absent.
  return !(source.scopes.has('offline_access') || (isTrusted(client) && source.grantId && client.grantTypeAllowed('refresh_token')));
}
