package org.lazarillo.os;

import android.app.role.RoleManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.provider.Telephony;
import android.telephony.SmsMessage;
import android.util.Log;

/**
 * Receives incoming SMS broadcasts, reconstructs multi-part messages, and passes them
 * through NoticeCenter's anti-phishing filter so legitimate messages appear as a simple card.
 *
 * Honest limitation: the elder's phone only filters SMS that Android delivers to this
 * app. If it does not hold the SMS role (provision_phone.sh asks for it best effort),
 * the shield may not see every message, so it never promises to filter them all.
 */
public final class SmsNoticeReceiver extends BroadcastReceiver {
    private static final String TAG = "LazarilloSms";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !Telephony.Sms.Intents.SMS_RECEIVED_ACTION.equals(intent.getAction())) {
            return;
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            RoleManager rm = context.getSystemService(RoleManager.class);
            if (rm != null && !rm.isRoleHeld(RoleManager.ROLE_SMS)) {
                Log.w(TAG, "SMS role not granted: the smishing filter only sees SMS Android "
                        + "delivers to this app; filtering is not guaranteed");
            }
        }

        SmsMessage[] parts = Telephony.Sms.Intents.getMessagesFromIntent(intent);
        if (parts == null || parts.length == 0) return;

        String sender = "";
        StringBuilder fullBody = new StringBuilder();
        long timestamp = System.currentTimeMillis();

        for (SmsMessage msg : parts) {
            if (msg == null) continue;
            if (sender.isEmpty() && msg.getDisplayOriginatingAddress() != null) {
                sender = msg.getDisplayOriginatingAddress();
            }
            if (msg.getDisplayMessageBody() != null) {
                fullBody.append(msg.getDisplayMessageBody());
            }
            if (msg.getTimestampMillis() > 0) {
                timestamp = msg.getTimestampMillis();
            }
        }

        if (fullBody.length() > 0) {
            boolean blocked = NoticeCenter.onIncomingSms(context.getApplicationContext(),
                    sender, fullBody.toString(), timestamp);
            if (blocked) {
                // El escudo decidió bloquear: que no llegue tampoco a la bandeja.
                abortBroadcast();
            }
        }
    }
}
