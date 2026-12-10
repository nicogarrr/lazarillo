import { SetupError } from './device-info.js';
import { PACKAGE } from './release.js';

export const HOME = `${PACKAGE}/.HomeActivity`;
const HOME_COMPONENTS = [HOME, `${PACKAGE}/${PACKAGE}.HomeActivity`];

// Match the bounded LockTaskController block and task ID, not 'LOCKED' as a substring,
// not screen pinning, and not the mere occurrence of the package in an allowlist.
export function kioskVerified(home, dump) {
  if (!HOME_COMPONENTS.includes(home.trim()) || !dump.startsWith('ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)')) return false;
  const lines = dump.replaceAll('\r', '').split('\n');
  const headers = lines.flatMap((line, index) => /^(\s*)LockTaskController:?\s*$/.test(line) ? [index] : []);
  if (headers.length !== 1) return false;
  const start = headers[0];
  const depth = /^\s*/.exec(lines[start])[0].length;
  const block = [];
  for (const line of lines.slice(start + 1)) {
    if (!line.trim() || /^\s*/.exec(line)[0].length <= depth) break;
    block.push(line.trim());
  }
  if (block.filter(line => line.startsWith('mLockTaskModeState=')).join() !== 'mLockTaskModeState=LOCKED') return false;
  const from = block.indexOf('mLockTaskModeTasks=');
  const to = block.findIndex(line => line.startsWith('mLockTaskPackages ('));
  if (from < 0 || to !== from + 2) return false; // More than one locked task is not proof of a clean hand-off.
  const task = /^#0 (?:Task|TaskRecord)\{[a-f0-9]+ #(\d+)\b/.exec(block[from + 1]);
  if (!task || !/(?:^|\s)(?:A=(?:\d+:)?org\.lazarillo\.os|I=org\.lazarillo\.os\/(?:\.HomeActivity|org\.lazarillo\.os\.HomeActivity))(?:\s|\})/.test(block[from + 1])) return false;
  // Use the top-level global resumed record when available. Legacy AOSP uses per-display output.
  const read = (pattern) => lines.flatMap(line => {
    const match = pattern.exec(line);
    return match ? [match] : [];
  });
  const global = read(/^  ResumedActivity:\s+ActivityRecord\{[a-f0-9]+ u(\d+) (\S+) t(\d+)\}$/);
  const resumed = global.length ? global : read(/^\s*(?:mResumedActivity:\s+|topResumedActivity=)ActivityRecord\{[a-f0-9]+ u(\d+) (\S+) t(\d+)\}$/);
  return resumed.length === 1 && resumed[0][1] === '0' && HOME_COMPONENTS.includes(resumed[0][2]) && resumed[0][3] === task[1];
}

export function validPin(pin) { return typeof pin === 'string' && /^[0-9]{6,8}$/.test(pin); }

export async function finishSetup(device, pin, status, signal, pause = ms => new Promise(resolve => setTimeout(resolve, ms))) {
  if (!validPin(pin)) throw new SetupError('pin');
  status('configure');
  // The existing PIN-only ADB receiver does not connect to the cloud. Make the
  // update explicit in the UI; the same PIN can be submitted again after a failure.
  await device.saveFamilyPin(pin, signal);
  signal.throwIfAborted();
  await device.launchHome(signal);
  status('verify');
  for (let attempt = 0; attempt < 4; attempt++) {
    signal.throwIfAborted();
    const snapshot = await device.readKiosk(signal);
    if (kioskVerified(snapshot.home, snapshot.activities)) {
      signal.throwIfAborted();
      status('usb-off');
      // Turning off ADB can itself disconnect the cable session. Report the
      // confirmed kiosk separately from whether we could confirm ADB is off.
      return { adbOff: await device.disableAdb(signal).catch(() => false) };
    }
    if (attempt < 3) await pause(600);
  }
  throw new SetupError('kiosk-unverified');
}
