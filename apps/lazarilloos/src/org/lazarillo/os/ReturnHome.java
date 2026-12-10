package org.lazarillo.os;

import android.app.Activity;
import android.app.AlarmManager;
import android.app.Application;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.media.AudioManager;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.os.SystemClock;
import android.telecom.TelecomManager;
import android.util.Log;

import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.Set;

/**
 * Back to the home screen when the screen turns off (elders.return_home_mode), so she never
 * wakes the phone up inside WhatsApp or another app she does not recognise.
 * - "immediate": HomeActivity is brought to the front as soon as the screen turns off.
 * - "delayed": only after return_home_delay_min minutes with the screen off. An alarm that also
 *   fires while the phone dozes does it on time (a plain Handler stops while the phone sleeps,
 *   and Home would then appear late, maybe over a WhatsApp call that just woke the screen);
 *   SCREEN_ON checks again in case Android delayed that alarm anyway.
 * Never while a phone or WhatsApp call is on (the proximity sensor turns the screen off at the
 * ear), nor over a screen that must stay: the call screen or a reminder / alarm still showing.
 * Driven by LazarilloCoreService's SCREEN_OFF / SCREEN_ON receiver: those broadcasts are only
 * delivered to receivers registered in code, never to the manifest.
 */
final class ReturnHome {
    private static final String TAG = "LazarilloReturnHome";
    static final String ACTION_RETURN_HOME = "org.lazarillo.os.ACTION_RETURN_HOME";

    /** Open screens that must never be closed under her: the call screen, a reminder or alarm. */
    private static final Set<Activity> openProtected =
            Collections.newSetFromMap(new IdentityHashMap<>());
    private static boolean tracking;

    /** elapsedRealtime() of the last SCREEN_OFF in "delayed" mode; 0 = nothing pending. */
    private static long screenOffAt;

    private ReturnHome() {}

    /** Starts noting which protected screens are open. Call once, early (the service's onCreate). */
    static synchronized void startTracking(Context c) {
        if (tracking) return;
        tracking = true;
        ((Application) c.getApplicationContext()).registerActivityLifecycleCallbacks(
                new Application.ActivityLifecycleCallbacks() {
                    @Override
                    public void onActivityCreated(Activity a, Bundle state) {
                        if (a instanceof InCallActivity || a instanceof ReminderActivity) openProtected.add(a);
                    }

                    @Override
                    public void onActivityDestroyed(Activity a) {
                        openProtected.remove(a);
                    }

                    @Override public void onActivityStarted(Activity a) {}
                    @Override public void onActivityResumed(Activity a) {}
                    @Override public void onActivityPaused(Activity a) {}
                    @Override public void onActivityStopped(Activity a) {}
                    @Override public void onActivitySaveInstanceState(Activity a, Bundle out) {}
                });
    }

    /** The screen just turned off. Runs on the main thread (receiver). */
    static void onScreenOff(Context c) {
        cancelPending(c);
        String mode = LazarilloStore.returnHomeMode(c);
        if (LazarilloStore.RETURN_HOME_IMMEDIATE.equals(mode)) {
            goHomeIfSafe(c, "screen_off");
        } else if (LazarilloStore.RETURN_HOME_DELAYED.equals(mode)) {
            long delayMs = LazarilloStore.returnHomeDelayMin(c) * 60_000L;
            screenOffAt = SystemClock.elapsedRealtime();
            schedule(c, screenOffAt + delayMs);
        }
    }

    /** The screen just turned on: cancel the timer, but go home if its time already passed. */
    static void onScreenOn(Context c) {
        long offAt = screenOffAt;
        cancelPending(c);
        if (offAt == 0L || !LazarilloStore.RETURN_HOME_DELAYED.equals(LazarilloStore.returnHomeMode(c))) return;
        long delayMs = LazarilloStore.returnHomeDelayMin(c) * 60_000L;
        if (SystemClock.elapsedRealtime() - offAt >= delayMs) goHomeIfSafe(c, "screen_on_late");
    }

    /** The "delayed" alarm rang (SystemEventReceiver). Only acts while the screen is still off. */
    static void onDelayElapsed(Context c) {
        screenOffAt = 0L;
        PowerManager pm = c.getSystemService(PowerManager.class);
        if (pm != null && pm.isInteractive()) return; // she is using the phone: SCREEN_ON decided
        if (!LazarilloStore.RETURN_HOME_DELAYED.equals(LazarilloStore.returnHomeMode(c))) return;
        goHomeIfSafe(c, "delay_elapsed");
    }

    private static PendingIntent alarmIntent(Context c) {
        Intent i = new Intent(c, SystemEventReceiver.class).setAction(ACTION_RETURN_HOME);
        return PendingIntent.getBroadcast(c, 0x4E7, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static void schedule(Context c, long atElapsed) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am == null) return; // SCREEN_ON still catches up
        try {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || am.canScheduleExactAlarms()) {
                am.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, atElapsed, alarmIntent(c));
            } else {
                am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, atElapsed, alarmIntent(c));
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "could not arm the return alarm; SCREEN_ON will catch up", e);
        }
    }

    private static void cancelPending(Context c) {
        screenOffAt = 0L;
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am != null) {
            try {
                am.cancel(alarmIntent(c));
            } catch (RuntimeException ignored) {}
        }
    }

    private static void goHomeIfSafe(Context c, String reason) {
        String skip = reasonToStay(c);
        if (skip != null) {
            Log.i(TAG, "not going home (" + reason + "): " + skip);
            return;
        }
        // NO_ANIMATION: when the screen comes back on, Home is already there, with no slide of
        // the previous app. CLEAR_TOP also closes our own screens above Home (Dialer, Photos...).
        Intent home = new Intent(c, HomeActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP
                        | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_NO_ANIMATION);
        try {
            c.startActivity(home);
            Log.i(TAG, "back to home (" + reason + ")");
        } catch (RuntimeException e) {
            Log.w(TAG, "could not open home", e);
        }
    }

    /** Why the phone must stay where it is right now, or null when going home is safe. */
    private static String reasonToStay(Context c) {
        if (isPhoneCallOn(c)) return "phone call";
        if (isCallAudioOn(c)) return "call audio (WhatsApp or similar)";
        if (!openProtected.isEmpty()) return "call / reminder screen open";
        // A family member is setting the phone up from the hidden panel: leave them alone.
        if (LazarilloStore.isMaintenanceModeActive(c)) return "family maintenance mode";
        return null;
    }

    @SuppressWarnings("MissingPermission")
    private static boolean isPhoneCallOn(Context c) {
        if (LazarilloInCallService.currentCall() != null) return true;
        try {
            TelecomManager tm = c.getSystemService(TelecomManager.class);
            return tm != null && tm.isInCall();
        } catch (RuntimeException e) { // no READ_PHONE_STATE: the InCallService check above remains
            return false;
        }
    }

    /**
     * True while any app holds call audio: a WhatsApp voice or video call is MODE_IN_COMMUNICATION,
     * a phone call MODE_IN_CALL, and an incoming call that is still ringing MODE_RINGTONE.
     */
    static boolean isCallAudioOn(Context c) {
        AudioManager am = c.getSystemService(AudioManager.class);
        if (am == null) return false;
        int mode = am.getMode();
        return mode == AudioManager.MODE_IN_CALL
                || mode == AudioManager.MODE_IN_COMMUNICATION
                || mode == AudioManager.MODE_RINGTONE;
    }
}
