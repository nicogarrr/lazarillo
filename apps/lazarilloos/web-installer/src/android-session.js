import { SetupError } from './device-info.js';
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
  // fixed tokens, except the byte count derived from the verified byte array.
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
    async setOwner(signal) {
      const { exitCode } = await run(shell, ['dpm', 'set-device-owner', '--user', '0', ADMIN], stepSignal(signal));
      if (exitCode !== 0) throw new SetupError('owner-rejected');
    },
  };
}
