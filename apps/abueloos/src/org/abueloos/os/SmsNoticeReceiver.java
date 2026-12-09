package org.abueloos.os;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.provider.Telephony;
import android.telephony.SmsMessage;

/**
 * Receives incoming SMS broadcasts, reconstructs multi-part messages, and passes them
 * through NoticeCenter's anti-phishing filter so legitimate messages appear as a simple card.
 */
public final class SmsNoticeReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !Telephony.Sms.Intents.SMS_RECEIVED_ACTION.equals(intent.getAction())) {
            return;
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
            NoticeCenter.onIncomingSms(context.getApplicationContext(), sender, fullBody.toString(), timestamp);
        }
    }
}
