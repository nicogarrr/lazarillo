import { SetupError } from './device-info.js';
import { HOME, validPin } from './kiosk.js';
import { ADMIN } from './release.js';

// Abort the outer wait even if the transport never resolves createSocket.
// The shell closes a socket that resolves late; the caller closes USB on rejection.
export async function raceAbort(signal, work) {
  signal.throwIfAborted();
  let stop;
  try {
    const abort = new Promise((_, reject) => {
      stop = () => reject(signal.reason);
      signal.addEventListener('abort', stop, { once: true });
    });
    return await Promise.race([abort, work()]);
  } finally { signal.removeEventListener('abort', stop); }
}

const MAX_TEXT_BYTES = 1024 * 1024;
async function readText(stream) {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let bytes = 0;
  let output = '';
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return output + decoder.decode();
      bytes += value.length;
      if (bytes > MAX_TEXT_BYTES) throw new SetupError('adb-output');
      output += decoder.decode(value, { stream: true });
    }
  } finally { reader.releaseLock(); }
}

function run(shell, args, signal, input) {
  return raceAbort(signal, () => runProcess(shell, args, signal, input));
}

async function runProcess(shell, args, signal, input) {
  signal.throwIfAborted();
  // Tango combines these arguments into a shell string. All callers below use
  // fixed tokens, except the verified byte count and a PIN validated as ASCII digits.
  const process = await shell.spawn(args, signal);
  try {
    const [stdout,, exitCode] = await Promise.all([
      readText(process.stdout), readText(process.stderr), process.exited,
      input && (async () => {
        const writer = process.stdin.getWriter();
        try {
          for (let offset = 0; offset < input.length; offset += 32 * 1024) {
            signal.throwIfAborted();
            await writer.write(input.subarray(offset, offset + 32 * 1024));
          }
          await writer.close();
        } finally { writer.releaseLock(); }
      })(),
    ]);
    signal.throwIfAborted();
    return { stdout, exitCode };
  } catch (error) {
    // Never leak raw device output to the page. The session owner also closes USB on any failure.
    void Promise.resolve(process.kill()).catch(() => {});
    throw error;
  }
}

const stepSignal = (signal, ms = 12_000) => AbortSignal.any([signal, AbortSignal.timeout(ms)]);

export function androidActions(shell, sdk) {
  return {
    async listUsers(signal) {
      const result = await run(shell, ['pm', 'list', 'users'], stepSignal(signal));
      if (result.exitCode !== 0) throw new SetupError('unsupported-users');
      return result.stdout;
    },
    async readOwners(signal) {
      if (sdk >= 31) {
        const result = await run(shell, ['dpm', 'list-owners'], stepSignal(signal));
        if (result.exitCode !== 0) throw new SetupError('owners-unknown');
        return { format: 'list', stdout: result.stdout };
      }
      const result = await run(shell, ['dumpsys', 'device_policy'], stepSignal(signal));
      if (result.exitCode !== 0) throw new SetupError('owners-unknown');
      return { format: 'dump', stdout: result.stdout };
    },
    async installOfficialApk(bytes, signal) {
      const result = await run(shell, ['pm', 'install', '-r', '--user', '0', '-S', String(bytes.length), '-'], stepSignal(signal, 120_000), bytes);
      if (result.exitCode !== 0 || result.stdout.trim() !== 'Success') throw new SetupError('apk-install');
    },
    async saveFamilyPin(pin, signal) {
      if (!validPin(pin)) throw new SetupError('pin');
      const result = await run(shell, ['am', 'broadcast', '--user', '0', '-f', '0x20', '-n',
        'org.lazarillo.os/.CloudConfigReceiver', '-a', 'org.lazarillo.os.SET_CLOUD', '--es', 'family_pin', pin], stepSignal(signal));
      if (result.exitCode !== 0 || !/^Broadcast completed: result=1, data="saved over ADB \(controller local: PIN\/pulsera\/canal\)"[ \t]*$/m.test(result.stdout)) {
        throw new SetupError('pin-save');
      }
    },
    async launchHome(signal) {
      const result = await run(shell, ['am', 'start', '-W', '--user', '0', '-n', HOME], stepSignal(signal));
      if (result.exitCode !== 0 || !/^Status: ok[ \t]*$/m.test(result.stdout)) throw new SetupError('kiosk-launch');
    },
    async readKiosk(signal) {
      const resolved = await run(shell, ['cmd', 'package', 'resolve-activity', '--brief', '--user', '0', '-a',
        'android.intent.action.MAIN', '-c', 'android.intent.category.HOME'], stepSignal(signal));
      const activities = await run(shell, ['dumpsys', 'activity', 'activities'], stepSignal(signal));
      if (resolved.exitCode !== 0 || activities.exitCode !== 0) throw new SetupError('kiosk-unverified');
      return { home: resolved.stdout.trim().split(/\r?\n/).at(-1), activities: activities.stdout };
    },
    async disableAdb(signal) {
      const write = await run(shell, ['settings', 'put', 'global', 'adb_enabled', '0'], stepSignal(signal, 4_000));
      if (write.exitCode !== 0) return false;
      const result = await run(shell, ['settings', 'get', 'global', 'adb_enabled'], stepSignal(signal, 4_000));
      return result.exitCode === 0 && result.stdout.trim() === '0';
    },
    async setOwner(signal) {
      const { exitCode } = await run(shell, ['dpm', 'set-device-owner', '--user', '0', ADMIN], stepSignal(signal));
      if (exitCode !== 0) throw new SetupError('owner-rejected');
    },
  };
}
