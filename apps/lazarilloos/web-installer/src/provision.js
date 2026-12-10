import { ADMIN, fetchVerifiedApk } from './release.js';
import { MIN_SDK, SetupError } from './device-info.js';

const fullAdmin = 'org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver';

// Android 9+ AOSP prints owners in their own sections; nonmatching OEM output is unknown.
export function parseOwnerDump(dump) {
  const lines = dump.replaceAll('\r', '').split('\n');
  if (!lines.some(line => /^Current Device Policy Manager state:\s*$/.test(line))) return 'unknown';
  const owners = [];
  let profile = false;
  for (const [index, line] of lines.entries()) {
    if (/^\s*Profile Owner\b/.test(line)) profile = true;
    const heading = /^([ \t]*)Device Owner:\s*$/.exec(line);
    if (!heading) continue;
    const block = [];
    for (const row of lines.slice(index + 1)) {
      if (!row.trim() || /^\s*/.exec(row)[0].length <= heading[1].length) break;
      block.push(row.trim());
    }
    const admins = block.map(row => /^admin=ComponentInfo\{([^}]+)\}$/.exec(row)).filter(Boolean);
    const user = block.map(row => /^User (?:ID|Handle):\s*(\d+)$/.exec(row)).filter(Boolean);
    if (admins.length !== 1 || user.length !== 1) return 'unknown';
    owners.push(admins[0][1] === ADMIN || admins[0][1] === fullAdmin ? (user[0][1] === '0' ? 'lazarillo' : 'other') : 'other');
  }
  if (profile) return 'other';
  if (owners.length > 1 || (owners.length === 0 && /\bDevice Owner\s*:/i.test(dump))) return 'unknown';
  // Legacy dumps have no stable explicit absence marker. Never authorize a new
  // installation based on their silence (including truncated outputs).
  return owners[0] ?? 'unknown';
}

export function parseOwnerList(dump) {
  const [header, ...rows] = dump.trim().split(/\r?\n/);
  if (header === 'no owners' && !rows.length) return 'none';
  const count = /^(\d+) owners?:$/.exec(header);
  if (!count || Number(count[1]) !== rows.length || !rows.length) return 'unknown';
  const owners = rows.map(row => /^User\s+(\d+): admin=([^,\s]+),(.+)$/.exec(row));
  if (owners.some(owner => !owner)) return 'unknown';
  if (owners.length !== 1) return 'other';
  const [, user, component, flags] = owners[0];
  return user === '0' && [ADMIN, fullAdmin].includes(component) && /^DeviceOwner(?:,Affiliated)?$/.test(flags) ? 'lazarillo' : 'other';
}

export function onlySystemUser(dump) {
  const [header, ...rows] = dump.trim().split(/\r?\n/);
  return header === 'Users:' && rows.length === 1 && /^\s*UserInfo\{0:.*:[a-f0-9]+\}(?:\s+running)?\s*$/i.test(rows[0]);
}

export async function provision(device, release, status, signal, download = fetchVerifiedApk) {
  if (device.info.sdk < MIN_SDK) throw new SetupError('unsupported');
  status('preflight');
  if (!onlySystemUser(await device.listUsers(signal))) throw new SetupError('unsupported-users');
  const checkOwner = async () => {
    const { format, stdout } = await device.readOwners(signal);
    const state = (format === 'list' ? parseOwnerList : parseOwnerDump)(stdout);
    if (state === 'unknown') throw new SetupError('owners-unknown');
    if (state === 'other') throw new SetupError('other-owner');
    return state;
  };
  await checkOwner();
  signal.throwIfAborted();
  status('download');
  const apk = await download(release, signal);
  signal.throwIfAborted();
  if (!onlySystemUser(await device.listUsers(signal))) throw new SetupError('unsupported-users');
  const oldOwner = await checkOwner();
  signal.throwIfAborted();
  status('install');
  await device.installOfficialApk(apk, signal);
  signal.throwIfAborted();
  status('owner');
  if (oldOwner !== 'lazarillo') await device.setOwner(signal);
  if (await checkOwner() !== 'lazarillo') throw new SetupError('owner-unverified');
  signal.throwIfAborted();
}
