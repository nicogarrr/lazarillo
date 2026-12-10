import { SetupError } from './device-info.js';

const SHA256 = /^[a-f0-9]{64}$/;
const MAX_APK_BYTES = 64 * 1024 * 1024;
export const PACKAGE = 'org.lazarillo.os';
export const ADMIN = `${PACKAGE}/.LazarilloDeviceAdminReceiver`;

export function validRelease(value) {
  return Boolean(value && typeof value.version === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}$/.test(value.version)
    && typeof value.apkSha256 === 'string' && SHA256.test(value.apkSha256)
    && typeof value.signerSha256 === 'string' && SHA256.test(value.signerSha256)
    && Number.isSafeInteger(value.apkBytes) && value.apkBytes > 0 && value.apkBytes <= MAX_APK_BYTES);
}

export function apkName(release) { return `lazarilloos-${release.version}.apk`; }
export function hex(bytes) { return [...new Uint8Array(bytes)].map(byte => byte.toString(16).padStart(2, '0')).join(''); }

export async function fetchVerifiedApk(release, signal, { fetcher = fetch,
  origin = globalThis.location?.origin, base = globalThis.location?.href } = {}) {
  if (!validRelease(release)) throw new SetupError('release-unavailable');
  const url = new URL(apkName(release), base);
  if (url.origin !== origin) throw new SetupError('release-unavailable');
  let response;
  try {
    response = await fetcher(url, { signal, mode: 'same-origin', redirect: 'error', credentials: 'omit', cache: 'no-store' });
  } catch { throw new SetupError('apk-download'); }
  if (!response.ok || !response.body) throw new SetupError('apk-download');
  const bytes = new Uint8Array(release.apkBytes);
  const reader = response.body.getReader();
  let start = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (start + value.length > bytes.length) throw new SetupError('apk-verify');
      bytes.set(value, start);
      start += value.length;
    }
  } catch (error) {
    void reader.cancel().catch(() => {});
    if (error instanceof SetupError) throw error;
    throw new SetupError('apk-download');
  } finally { reader.releaseLock(); }
  if (start !== bytes.length || hex(await crypto.subtle.digest('SHA-256', bytes)) !== release.apkSha256) {
    throw new SetupError('apk-verify');
  }
  return bytes;
}
