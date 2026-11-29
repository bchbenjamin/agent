import { randomBytes, createHash } from 'node:crypto';
import { getPool } from './pg-adapter.js';
import { totpCounter, verifyPassword } from './owner-credentials.js';

let testDatabase;

export function setAuthDatabaseForTests(database) {
  if (process.env.NODE_ENV !== 'test') throw new Error('Test authentication database is available only in test mode');
  testDatabase = database;
}

function authDb() {
  return testDatabase || getPool(process.env.HERMES_AUTH_DATABASE_URL);
}

export async function authenticateOwner(method, email, credential, requestId) {
  const ownerId = process.env.HERMES_OWNER_USER_ID;
  if (!ownerId || typeof credential !== 'string' || credential.length > 1024) return null;
  const db = authDb();
  const windowId = Math.floor(Date.now() / 300000);
  const limits = await db.query(`INSERT INTO hermes_auth_limits(bucket,window_id,attempts)
    VALUES('owner-login',$1,1) ON CONFLICT(bucket) DO UPDATE SET
    attempts=CASE WHEN hermes_auth_limits.window_id=EXCLUDED.window_id THEN hermes_auth_limits.attempts+1 ELSE 1 END,
    window_id=EXCLUDED.window_id RETURNING attempts`, [windowId]);
  if (Number(limits.rows[0].attempts) > 5) return null;

  let valid = false;
  if (method === 'password') {
    valid = typeof email === 'string'
      && process.env.HERMES_OWNER_EMAIL
      && email.trim().toLowerCase() === process.env.HERMES_OWNER_EMAIL.toLowerCase()
      && verifyPassword(credential, process.env.HERMES_PASSWORD_HASH || '');
  } else if (method === 'totp') {
    const counter = totpCounter(credential, process.env.HERMES_TOTP_SECRET || '');
    if (counter !== null) {
      const result = await db.query(`INSERT INTO hermes_totp_replay(owner_id,last_counter)
        VALUES($1,$2) ON CONFLICT(owner_id) DO UPDATE SET last_counter=EXCLUDED.last_counter
        WHERE hermes_totp_replay.last_counter < EXCLUDED.last_counter RETURNING owner_id`, [ownerId, counter]);
      valid = result.rowCount === 1;
    }
  }
  if (!valid) return null;
  return ownerId;
}

export async function recordOwnerLogin(ownerId, requestId) {
  const db = authDb();
  await db.query(`INSERT INTO hermes_oauth_audit(event,owner_id,outcome,request_id)
    VALUES('owner_login',$1,'success',$2)`, [ownerId, requestId || randomBytes(8).toString('hex')]);
}

export function requestId(ctx) {
  const incoming = ctx.get('x-request-id');
  return /^[A-Za-z0-9._-]{1,80}$/.test(incoming) ? incoming : createHash('sha256').update(randomBytes(16)).digest('hex').slice(0,16);
}
