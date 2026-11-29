import { createHmac, scryptSync, timingSafeEqual } from 'node:crypto';

export function safeEqual(left, right) {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

export function verifyPassword(password, encoded) {
  const [salt, expected, extra] = String(encoded || '').split(':');
  if (extra || !/^[a-f0-9]{32}$/i.test(salt || '') || !/^[a-f0-9]{128}$/i.test(expected || '') || password.length > 1024) return false;
  const actual = scryptSync(password, Buffer.from(salt, 'hex'), 64, { N: 16384, r: 8, p: 1, maxmem: 64 * 1024 * 1024 }).toString('hex');
  return safeEqual(actual, expected.toLowerCase());
}

function decodeBase32(seed) {
  if (!/^[A-Z2-7]{16,128}$/.test(seed)) return null;
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = 0;
  let value = 0;
  const bytes = [];
  for (const char of seed) {
    value = (value << 5) | alphabet.indexOf(char);
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((value >>> bits) & 255);
    }
  }
  return Buffer.from(bytes);
}

export function totpCounter(code, seed, now = Date.now()) {
  const secret = decodeBase32(String(seed || ''));
  if (!/^\d{6}$/.test(String(code || '')) || !secret) return null;
  const current = Math.floor(now / 30000);
  for (const counter of [current, current - 1, current + 1]) {
    if (counter < 0) continue;
    const buffer = Buffer.alloc(8);
    buffer.writeBigUInt64BE(BigInt(counter));
    const digest = createHmac('sha1', secret).update(buffer).digest();
    const offset = digest[digest.length - 1] & 15;
    const expected = String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, '0');
    if (safeEqual(String(code), expected)) return counter;
  }
  return null;
}
