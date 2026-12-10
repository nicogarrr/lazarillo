import { Adb, AdbDaemonTransport } from '@yume-chan/adb';
import { AdbDaemonWebUsbDevice, AdbDaemonWebUsbDeviceManager } from '@yume-chan/adb-daemon-webusb';
import { androidActions } from './android-session.js';
import { readDeviceInfo, SetupError } from './device-info.js';

// The ADB protocol needs an exportable RSA key. Keep it only in this attempt's memory.
function temporaryCredential() {
  let key;
  return {
    async generateKey() {
      if (!key) {
        const algorithm = { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048,
          publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-1' };
        const pair = await crypto.subtle.generateKey(algorithm, true, ['sign', 'verify']);
        key = { name: 'LazarilloOS Web USB', buffer: new Uint8Array(await crypto.subtle.exportKey('pkcs8', pair.privateKey)) };
      }
      return key;
    },
    *iterateKeys() { if (key) yield key; },
  };
}

async function withDeadline(work, ms, code) {
  let timer;
  try {
    return await Promise.race([work, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new SetupError(code)), ms);
    })]);
  } finally { clearTimeout(timer); }
}

export async function connectUsb(onAuthorize) {
  const manager = AdbDaemonWebUsbDeviceManager.BROWSER;
  if (!manager) throw new SetupError('webusb');
  const device = await manager.requestDevice(); // Must stay in the user gesture; no pre-await.
  if (!device) throw new SetupError('selection');
  let connection;
  let transport;
  let aborted = false;
  const closeRaw = () => device.raw.close().catch(() => {});
  try {
    onAuthorize();
    connection = await withDeadline(device.connect().then(async (opened) => {
      if (aborted) {
        await closeRaw();
        await opened.readable.cancel().catch(() => {});
        throw new SetupError('usb-timeout');
      }
      return opened;
    }), 10_000, 'usb-timeout');
    transport = await withDeadline(AdbDaemonTransport.authenticate({
      serial: device.serial, connection, credentialStore: temporaryCredential(),
      initialDelayedAckBytes: 0,
    }).then(async (authenticated) => {
      if (aborted) {
        await Promise.resolve(authenticated.close()).catch(() => {});
        throw new SetupError('usb-timeout');
      }
      return authenticated;
    }), 45_000, 'usb-timeout');
    const cleanup = async () => {
      await withDeadline(closeRaw(), 3_000, 'usb-timeout').catch(() => {});
      await withDeadline(Promise.resolve(transport.close()), 3_000, 'usb-timeout').catch(() => {});
    };
    const adb = new Adb(transport);
    const shell = adb.subprocess.shellProtocol;
    if (!shell) throw new SetupError('shell');
    const run = async (args) => {
      const { stdout, exitCode } = await shell.spawnWaitText(args);
      if (exitCode !== 0) throw new SetupError('shell');
      return stdout;
    };
    const info = await withDeadline(readDeviceInfo(run), 12_000, 'metadata');
    return {
      info,
      ...androidActions(shell, info.sdk),
      disconnected: transport.disconnected,
      close: cleanup,
    };
  } catch (error) {
    aborted = true;
    await withDeadline(closeRaw(), 3_000, 'usb-timeout').catch(() => {});
    if (transport) await withDeadline(Promise.resolve(transport.close()), 3_000, 'usb-timeout').catch(() => {});
    if (connection && !transport && !connection.readable.locked) void connection.readable.cancel().catch(() => {});
    if (error instanceof AdbDaemonWebUsbDevice.DeviceBusyError) throw new SetupError('busy');
    throw error;
  }
}
