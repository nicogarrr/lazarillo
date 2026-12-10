import { test } from 'node:test';
import assert from 'node:assert/strict';
import { finishSetup, HOME, kioskVerified } from '../src/kiosk.js';

const AOSP14 = `ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)
Display #0 (activities from top to bottom):
  ResumedActivity: ActivityRecord{e11 u0 ${HOME} t32}

ActivityTaskSupervisor state:
  LockTaskController:
    mLockTaskModeState=LOCKED
    mLockTaskModeTasks=
      #0 Task{f23 #32 type=home A=10230:org.lazarillo.os}
    mLockTaskPackages (userId:packages)=
      u0:[org.lazarillo.os, com.android.contacts]
`;
const AOSP9 = AOSP14.replace('  ResumedActivity:', '    mResumedActivity:')
  .replace('LockTaskController:', 'LockTaskController').replace('Task{f23 #32 type=home A=10230:org.lazarillo.os}', 'TaskRecord{f23 #32 A=org.lazarillo.os U=0 StackId=1 sz=1}');

test('matches a locked task, its resumed HomeActivity and the default launcher', () => {
  assert.equal(kioskVerified(HOME, AOSP14), true);
  assert.equal(kioskVerified(HOME, AOSP9), true);
  assert.equal(kioskVerified('android/com.android.internal.app.ResolverActivity', AOSP14), false);
  for (const bad of [AOSP14.replace('LOCKED', 'PINNED'), AOSP14.replace(' t32', ' t33'), AOSP14.replace(' u0 ', ' u10 '),
    AOSP14.replace('A=10230:org.lazarillo.os', 'A=org.lazarillo.os.other'),
    AOSP14.replace('#0 Task', '#1 Task'), AOSP14.replace('mLockTaskModeTasks=', 'SomethingElse='),
    AOSP14.replace('#0 Task', '#0 Task{ccb #25 type=home A=other}\n      #1 Task'),
    AOSP14.replace('ResumedActivity: ActivityRecord', 'OldActivity: ActivityRecord'),
    AOSP14.replace('mLockTaskPackages', 'anotherBlock'), 'LOCKED org.lazarillo.os',
  ]) assert.equal(kioskVerified(HOME, bad), false, bad);
});

function fixture(dumps) {
  const calls = [];
  const device = {
    saveFamilyPin: async (pin) => { assert.equal(pin, '236754'); calls.push('pin'); },
    launchHome: async () => { calls.push('launch'); },
    readKiosk: async () => { calls.push('verify'); return { home: HOME, activities: dumps.shift() || '' }; },
    disableAdb: async () => { calls.push('adb-off'); return true; },
  };
  const go = (pin = '236754') => finishSetup(device, pin, () => {}, new AbortController().signal, async () => {});
  return { go, calls, device };
}

test('does not close debugging until the kiosk is independently verified', async () => {
  const ok = fixture(['', AOSP14]);
  assert.deepEqual(await ok.go(), { adbOff: true });
  assert.deepEqual(ok.calls, ['pin', 'launch', 'verify', 'verify', 'adb-off']);
  const notOK = fixture([]);
  await assert.rejects(notOK.go(), { code: 'kiosk-unverified' });
  assert.equal(notOK.calls.includes('adb-off'), false);
});

test('an invalid PIN writes nothing, and loss during USB shutdown is not reported as confirmed', async () => {
  const invalid = fixture([]);
  await assert.rejects(invalid.go('12$(x)'), { code: 'pin' });
  assert.deepEqual(invalid.calls, []);
  const lost = fixture([AOSP14]);
  lost.device.disableAdb = async () => { throw new Error('connection lost'); };
  assert.deepEqual(await lost.go(), { adbOff: false });
});
