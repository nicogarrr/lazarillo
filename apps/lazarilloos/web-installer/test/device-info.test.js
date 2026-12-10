import { test } from 'node:test';
import assert from 'node:assert/strict';
import { MIN_SDK, readDeviceInfo, supportProblem } from '../src/device-info.js';

const context = { isSecureContext: true, topLevel: true, userAgent: 'Chrome on Linux', usb: {} };
test('requires HTTPS, a top-level desktop page, and WebUSB', () => {
  assert.equal(supportProblem(context), null);
  assert.equal(supportProblem({ ...context, isSecureContext: false }), 'https');
  assert.equal(supportProblem({ ...context, topLevel: false }), 'desktop');
  assert.equal(supportProblem({ ...context, userAgent: 'Chrome on Android' }), 'desktop');
  assert.equal(supportProblem({ ...context, usb: null }), 'webusb');
});

test('reads only three properties and strips control characters', async () => {
  const calls = [];
  const values = [' Móvil\u202e\n ', '9\r\n', '28\n'];
  assert.deepEqual(await readDeviceInfo(async (args) => { calls.push(args); return values.shift(); }),
    { model: 'Móvil', version: '9', sdk: MIN_SDK });
  assert.deepEqual(calls, [['getprop', 'ro.product.model'], ['getprop', 'ro.build.version.release'], ['getprop', 'ro.build.version.sdk']]);
});

test('refuses ambiguous or missing properties, preserves SDK 27 as a measured unsupported result', async () => {
  for (const inputs of [['', '9', '28'], ['Móvil', '9', '28.0'], ['Móvil', '9', '28 injected'], ['Móvil', '', '28']]) {
    await assert.rejects(readDeviceInfo(async () => inputs.shift()), { code: 'metadata' });
  }
  const inputs = ['Móvil', '8.1', '27'];
  assert.equal((await readDeviceInfo(async () => inputs.shift())).sdk, MIN_SDK - 1);
});
