export const MIN_SDK = 28; // AndroidManifest.xml

export class SetupError extends Error {
  constructor(code) { super(code); this.code = code; }
}

const printable = (value) => value.trim().replace(/[\p{Cc}\p{Cf}]/gu, '').slice(0, 96);

// No identifiers, accounts or files. Never pass user/device strings into a shell command.
export async function readDeviceInfo(run) {
  const model = printable(await run(['getprop', 'ro.product.model']));
  const version = printable(await run(['getprop', 'ro.build.version.release']));
  const sdkText = (await run(['getprop', 'ro.build.version.sdk'])).trim();
  if (!/^[1-9][0-9]{0,2}$/.test(sdkText) || !model || !version) throw new SetupError('metadata');
  return { model, version, sdk: Number(sdkText) };
}

export function supportProblem(context) {
  if (!context.isSecureContext) return 'https';
  if (!context.topLevel || /Android|Mobile|iPhone|iPad|iPod/i.test(context.userAgent)) return 'desktop';
  if (!context.usb) return 'webusb';
  return null;
}
