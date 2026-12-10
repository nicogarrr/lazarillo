import { test } from 'node:test';
import assert from 'node:assert/strict';
import { androidActions } from '../src/android-session.js';
import { ADMIN, fetchVerifiedApk, hex } from '../src/release.js';
import { onlySystemUser, parseOwnerDump, parseOwnerList, provision } from '../src/provision.js';

const EMPTY = 'no owners\n';
const OWNER = `1 owner:\nUser  0: admin=${ADMIN},DeviceOwner,Affiliated\n`;
const OTHER = '1 owner:\nUser  0: admin=com.other/.Admin,DeviceOwner\n';
const USERS = 'Users:\n\tUserInfo{0:Owner:c13} running\n';
const bytes = Uint8Array.from([0, 1, 2, 3]);
const release = { version: 'v1', apkBytes: bytes.length, apkSha256: hex(await crypto.subtle.digest('SHA-256', bytes)), signerSha256: 'a'.repeat(64) };

test('requires matching pinned bytes and origin with no redirect', async () => {
  const options = { origin: 'https://test.invalid', base: 'https://test.invalid/web/', fetcher: async (url, opts) => {
    assert.equal(url.pathname, '/web/lazarilloos-v1.apk');
    assert.equal(opts.redirect, 'error');
    assert.equal(opts.credentials, 'omit');
    return new Response(bytes);
  } };
  assert.deepEqual(await fetchVerifiedApk(release, null, options), bytes);
  for (const input of [[0, 1, 2, 2], [0, 1], [0, 1, 2, 3, 4]]) {
    await assert.rejects(fetchVerifiedApk(release, null, { ...options, fetcher: async () => new Response(Uint8Array.from(input)) }), { code: 'apk-verify' });
  }
  await assert.rejects(fetchVerifiedApk(null, null, options), { code: 'release-unavailable' });
  await assert.rejects(fetchVerifiedApk(release, null, { ...options, origin: 'https://other.invalid' }), { code: 'release-unavailable' });
});

test('strict owner parsers distinguish launcher/admin/profile/foreign owner', () => {
  const top = 'Current Device Policy Manager state:\n';
  const doc = `${top}  Device Owner: \n    admin=ComponentInfo{${ADMIN}}\n    name=Test\n    package=org.lazarillo.os\n    User ID: 0\n`;
  assert.equal(parseOwnerDump(doc), 'lazarillo');
  assert.equal(parseOwnerDump(doc.replace('User ID: 0', 'User ID: 10')), 'other');
  assert.equal(parseOwnerDump(doc.replace('Device Owner:', 'Profile Owner (User 0):')), 'other');
  assert.equal(parseOwnerDump(`${top}  Enabled Admins (User 0):\n    admin=ComponentInfo{${ADMIN}}`), 'unknown');
  assert.equal(parseOwnerDump(top), 'unknown');
  assert.equal(parseOwnerDump(`${top}  Device Owner:\n  Enabled Admins (User 0):\n    admin=ComponentInfo{${ADMIN}}`), 'unknown');
  assert.equal(parseOwnerDump('Permission denial'), 'unknown');
  assert.equal(parseOwnerList(OWNER), 'lazarillo');
  assert.equal(parseOwnerList(OTHER), 'other');
  assert.equal(parseOwnerList(EMPTY), 'none');
  assert.equal(parseOwnerList(OWNER.replace('DeviceOwner', 'ProfileOwner')), 'other');
  assert.equal(parseOwnerList('1 owner:'), 'unknown');
  assert.equal(onlySystemUser(USERS), true);
  assert.equal(onlySystemUser(`${USERS}\tUserInfo{10:Work:30}`), false);
});

function scenario(replies = [EMPTY, EMPTY, OWNER], users = USERS) {
  const calls = [];
  const device = { info: { sdk: 34 },
    listUsers: async () => { calls.push('users'); return users; },
    readOwners: async () => { calls.push('readOwners'); return { format: 'list', stdout: replies.shift() }; },
    installOfficialApk: async (apk) => { assert.deepEqual(apk, bytes); calls.push('installApk'); },
    setOwner: async () => { calls.push('setOwner'); },
  };
  const download = async () => { calls.push('requestApk'); return bytes; };
  return { device, calls, download, signal: new AbortController().signal };
}
const go = ({ device, download, signal }) => provision(device, release, () => {}, signal, download);

test('checks owners again before write and after, with idempotent existing owner', async () => {
  const regular = scenario();
  await go(regular);
  assert.deepEqual(regular.calls, ['users', 'readOwners', 'requestApk', 'users', 'readOwners', 'installApk', 'setOwner', 'readOwners']);
  const repeat = scenario([OWNER, OWNER, OWNER]);
  await go(repeat);
  assert.equal(repeat.calls.includes('setOwner'), false);
});

test('never writes after bad digest, foreign admin, unfamiliar output or extra user', async () => {
  const candidates = [scenario([OTHER]), scenario([EMPTY, OTHER]), scenario(['unknown']), scenario([], `${USERS}\tUserInfo{10:Work:30}`)];
  const bad = scenario();
  bad.download = async () => { throw new Error('bad digest'); };
  candidates.push(bad);
  for (const candidate of candidates) {
    await assert.rejects(go(candidate));
    assert.equal(candidate.calls.includes('installApk'), false);
    assert.equal(candidate.calls.includes('setOwner'), false);
  }
});

test('install or command return is never enough to claim verification', async () => {
  const unverified = scenario([EMPTY, EMPTY, EMPTY]);
  await assert.rejects(go(unverified), { code: 'owner-unverified' });
  const rejected = scenario();
  rejected.device.installOfficialApk = async () => { throw new Error('installation failed'); };
  await assert.rejects(go(rejected));
  assert.equal(rejected.calls.includes('setOwner'), false);
});


test('a socket that never opens cannot hold the installation flow or start later stages', async () => {
  const controller = new AbortController();
  const blocked = androidActions({ spawn: () => new Promise(() => {}) }, 34);
  const test = scenario();
  test.device.listUsers = blocked.listUsers;
  const pending = go({ ...test, signal: controller.signal });
  setImmediate(() => controller.abort(new Error('USB timeout')));
  await assert.rejects(pending, /USB timeout/);
  assert.deepEqual(test.calls, []);
});
