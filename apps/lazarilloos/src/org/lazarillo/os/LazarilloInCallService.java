package org.lazarillo.os;

import android.content.Intent;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.Ringtone;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.telecom.Call;
import android.telecom.CallAudioState;
import android.telecom.DisconnectCause;
import android.telecom.InCallService;
import android.util.Log;

import java.util.concurrent.CopyOnWriteArrayList;

/**
 * Replaces Android's tiny incoming call banner with our giant full-screen InCallActivity.
 * Declares IN_CALL_SERVICE_RINGING=true so accidental volume-button grips do NOT silence ringing.
 * Right after hanging up (onCallRemoved), checks for pending contextual medication reminders.
 */
public final class LazarilloInCallService extends InCallService {
    private static final String TAG = "LazarilloInCall";
    private static volatile LazarilloInCallService instance;
    private static volatile Call activeCall;
    /** Fin de la última llamada propia (uptime): ventana antibanco web de 2 min. */
    private static volatile long lastEndedAtUptime;
    private static final CopyOnWriteArrayList<Runnable> listeners = new CopyOnWriteArrayList<>();

    private final Handler handler = new Handler(Looper.getMainLooper());
    private Ringtone ringtone;
    private Vibrator vibrator;
    private PowerManager.WakeLock proximityLock;
    private boolean currentCallWasIncoming = false;
    private boolean currentCallWasAnswered = false;

    private final Call.Callback callCallback = new Call.Callback() {
        @Override
        public void onStateChanged(Call call, int state) {
            if (state != Call.STATE_RINGING) {
                stopLoudRinging();
            }
            if (state == Call.STATE_ACTIVE) {
                currentCallWasAnswered = true;
                NoticeCenter.clearMissedCallsForNumber(LazarilloInCallService.this, callerNumber(call));
                if (LazarilloStore.autoSpeakerOnCall(LazarilloInCallService.this)) {
                    setSpeakerphone(true);
                } else {
                    updateProximityLock(false);
                }
            }
            notifyUi();
        }
    };

    public static long lastEndedAtUptime() {
        return lastEndedAtUptime;
    }

    public static Call currentCall() {
        return activeCall;
    }

    public static LazarilloInCallService currentService() {
        return instance;
    }

    public static void addListener(Runnable r) {
        listeners.add(r);
    }

    public static void removeListener(Runnable r) {
        listeners.remove(r);
    }

    private static void notifyUi() {
        for (Runnable r : listeners) {
            r.run();
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
    }

    @Override
    public void onDestroy() {
        stopLoudRinging();
        releaseProximityLock();
        if (instance == this) instance = null;
        super.onDestroy();
    }

    @Override
    public void onCallAdded(Call call) {
        super.onCallAdded(call);
        activeCall = call;
        call.registerCallback(callCallback);

        String number = callerNumber(call);
        LazarilloStore.ContactItem contact = LazarilloStore.findContactByNumber(this, number);

        if (call.getState() == Call.STATE_RINGING) {
            currentCallWasIncoming = true;
            currentCallWasAnswered = false;
            startLoudRinging();
            // Optional Maximiliana-style auto-answer with dignified 4-second spoken notice
            if (contact != null && contact.autoAnswer) {
                VoiceSpeaker.speak(this, "Llamada de " + contact.name + ". Conectando en manos libres.");
                handler.postDelayed(() -> {
                    if (activeCall == call && call.getState() == Call.STATE_RINGING) {
                        answerCurrentCall();
                        setSpeakerphone(true);
                    }
                }, 4000L);
            }
        }

        Intent ui = new Intent(this, InCallActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        startActivity(ui);
        notifyUi();
    }

    @Override
    public void onCallRemoved(Call call) {
        super.onCallRemoved(call);
        lastEndedAtUptime = SystemClock.uptimeMillis();
        call.unregisterCallback(callCallback);
        stopLoudRinging();
        releaseProximityLock();

        String number = callerNumber(call);
        DisconnectCause cause = call.getDetails() != null ? call.getDetails().getDisconnectCause() : null;
        int causeCode = cause != null ? cause.getCode() : DisconnectCause.UNKNOWN;
        boolean missed = causeCode == DisconnectCause.MISSED
                || (currentCallWasIncoming && !currentCallWasAnswered && causeCode != DisconnectCause.REJECTED);
        if (missed && !number.isEmpty()) {
            NoticeCenter.recordMissedCall(getApplicationContext(), number, System.currentTimeMillis());
        }
        currentCallWasIncoming = false;
        currentCallWasAnswered = false;

        if (activeCall == call) {
            activeCall = getCalls().isEmpty() ? null : getCalls().get(0);
        }
        notifyUi();

        // Contextual Post-Call Hook: 1.5s after hanging up a normal call (never after 112),
        // gently remind pending medication while the grandparent already holds the phone!
        if (activeCall == null && !"112".equals(number) && !"061".equals(number) && !"091".equals(number)) {
            handler.postDelayed(() -> {
                LazarilloStore.ReminderItem due = ReminderScheduler.findContextualDueReminder(getApplicationContext());
                if (due != null) {
                    Intent rem = new Intent(getApplicationContext(), ReminderActivity.class)
                            .putExtra(MedicationAlarmReceiver.EXTRA_REMINDER_ID, due.id)
                            .putExtra(ReminderActivity.EXTRA_POST_CALL, true)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                    startActivity(rem);
                }
            }, 1500L);
        }
    }

    @Override
    public void onSilenceRinger() {
        // Deliberately ignored! Seniors accidentally press volume-down on the side when picking up a ringing phone.
        Log.i(TAG, "Ignored accidental volume-button ringer silence");
    }

    public void answerCurrentCall() {
        Call c = activeCall;
        if (c != null) {
            stopLoudRinging();
            c.answer(0);
        }
    }

    public void hangupCurrentCall() {
        Call c = activeCall;
        stopLoudRinging();
        if (c != null) {
            c.disconnect();
        }
    }

    @SuppressWarnings("deprecation")
    public void setSpeakerphone(boolean speaker) {
        setAudioRoute(speaker ? CallAudioState.ROUTE_SPEAKER : CallAudioState.ROUTE_EARPIECE);
        updateProximityLock(speaker);
        notifyUi();
    }

    public boolean isSpeakerOn() {
        CallAudioState state = getCallAudioState();
        return state != null && state.getRoute() == CallAudioState.ROUTE_SPEAKER;
    }

    public static String callerNumber(Call call) {
        if (call == null || call.getDetails() == null) return "";
        Uri handle = call.getDetails().getHandle();
        return handle == null ? "" : handle.getSchemeSpecificPart();
    }

    private void startLoudRinging() {
        if (!LazarilloStore.isTemporaryQuietActive(this)) {
            LazarilloCoreService.enforceSafeState(this, "incoming_call");
            try {
                Uri uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE);
                ringtone = RingtoneManager.getRingtone(getApplicationContext(), uri);
                if (ringtone != null) {
                    ringtone.setAudioAttributes(new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                            .build());
                    ringtone.setLooping(true);
                    ringtone.play();
                }
            } catch (RuntimeException e) {
                Log.w(TAG, "Ringtone play fallback", e);
            }
        }
        try {
            vibrator = getSystemService(Vibrator.class);
            if (vibrator != null && vibrator.hasVibrator()) {
                vibrator.vibrate(VibrationEffect.createWaveform(new long[]{0, 800, 600}, 0));
            }
        } catch (RuntimeException ignored) {}
    }

    private void stopLoudRinging() {
        try {
            if (ringtone != null && ringtone.isPlaying()) {
                ringtone.stop();
            }
        } catch (RuntimeException ignored) {}
        ringtone = null;
        try {
            if (vibrator != null) vibrator.cancel();
        } catch (RuntimeException ignored) {}
    }

    private void updateProximityLock(boolean speakerOn) {
        if (speakerOn) {
            releaseProximityLock();
            return;
        }
        try {
            PowerManager pm = getSystemService(PowerManager.class);
            if (pm != null && pm.isWakeLockLevelSupported(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK)) {
                if (proximityLock == null) {
                    proximityLock = pm.newWakeLock(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK, "lazarillo:incall");
                }
                if (!proximityLock.isHeld()) proximityLock.acquire(3600_000L);
            }
        } catch (RuntimeException ignored) {}
    }

    private void releaseProximityLock() {
        try {
            if (proximityLock != null && proximityLock.isHeld()) {
                proximityLock.release();
            }
        } catch (RuntimeException ignored) {}
    }
}
