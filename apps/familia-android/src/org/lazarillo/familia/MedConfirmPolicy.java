package org.lazarillo.familia;

/**
 * Confirmation and escalation policy for one medicine dose (mejora LazarilloOs sobre la
 * importación de medicinas a varias horas: ver NOTICE). Pure Java, no android.* and no clock of
 * its own: callers pass absolute epoch minutes, so a dose at 23:30 escalates after midnight
 * without wrap-around tricks, and the policy is testable on a plain JVM.
 *
 * One dose is one occurrence: (reminder row, date, scheduled time). Confirming the 09:00 dose
 * never confirms the 21:00 one, because each time is its own elder_reminders row and the
 * occurrence key below carries the row id and the scheduled time. Escalation is one notice per
 * occurrence after the family window; a late confirmation updates that same notice instead of
 * sending a second one. A fasting alert is not a dose: it never confirms and never escalates.
 */
final class MedConfirmPolicy {
    private MedConfirmPolicy() {}

    /** Escalation windows the family may choose, in minutes after the scheduled time. */
    static final int[] WINDOW_CHOICES_MIN = {30, 60, 120};
    /** Window used when the family has not chosen (or chose something invalid). */
    static final int DEFAULT_WINDOW_MIN = 60;
    /** «Avísame luego» step, and how many times it may be used per dose. */
    static final int SNOOZE_MIN = 15;
    static final int MAX_SNOOZES = 2;
    /** Seconds «Deshacer» stays available after confirming, for the accidental tap. */
    static final int UNDO_SECONDS = 30;

    enum State {
        /** Scheduled time has not arrived yet today. */
        UPCOMING,
        /** Time arrived, not confirmed, still inside the family window. */
        DUE,
        /** Window passed without confirmation: the family gets (one) notice. */
        ESCALATE,
        /** Confirmed by the grandparent, on time or late. */
        CONFIRMED,
        /** Fasting alert: not a dose, excluded from confirmation and escalation. */
        FASTING
    }

    /** A chosen window, or the default when the value is not one of the offered choices. */
    static int normalizeWindow(int windowMin) {
        for (int choice : WINDOW_CHOICES_MIN) if (choice == windowMin) return choice;
        return DEFAULT_WINDOW_MIN;
    }

    /**
     * State of one occurrence. scheduledMin and nowMin are absolute epoch minutes (the caller
     * turns "today at HH:mm" into epoch minutes); confirmed means this occurrence was confirmed.
     */
    static State state(long scheduledMin, long nowMin, boolean confirmed, boolean fasting,
                       int windowMin) {
        if (fasting) return State.FASTING;
        if (confirmed) return State.CONFIRMED;
        if (nowMin < scheduledMin) return State.UPCOMING;
        return nowMin < scheduledMin + normalizeWindow(windowMin) ? State.DUE : State.ESCALATE;
    }

    /** True exactly once per occurrence: when the window passes and no notice went out yet. */
    static boolean shouldEscalate(State state, boolean alreadyEscalated) {
        return state == State.ESCALATE && !alreadyEscalated;
    }

    /** Idempotency key of one occurrence, so restarts and resyncs never duplicate the notice. */
    static String occurrenceKey(String reminderId, String dateYmd, String timeHm) {
        return (reminderId == null ? "" : reminderId) + "|"
                + (dateYmd == null ? "" : dateYmd) + "|"
                + MedTimes.normalize(timeHm);
    }

    /** Whether «Avísame luego» may still be offered for this dose. */
    static boolean canSnooze(int snoozesUsed) {
        return snoozesUsed < MAX_SNOOZES;
    }

    /**
     * When the reminder rings again after snoozesUsed snoozes. Escalation still counts from the
     * scheduled time, never from the last snooze, so snoozing cannot postpone the family notice.
     */
    static long nextRingMin(long scheduledMin, int snoozesUsed) {
        int used = Math.max(0, Math.min(snoozesUsed, MAX_SNOOZES));
        return scheduledMin + (long) SNOOZE_MIN * used;
    }

    /** True when the confirmation arrived after the window: the notice gets an update. */
    static boolean confirmedLate(long scheduledMin, long confirmedMin, int windowMin) {
        return confirmedMin >= scheduledMin + normalizeWindow(windowMin);
    }

    /** The one escalation notice. Minimum content: medicine as the family wrote it, and time. */
    static String escalationText(String title, String timeHm) {
        return "Sin confirmar: " + clean(title) + " de las " + MedTimes.normalize(timeHm);
    }

    /** Update of that same notice when the dose is confirmed after escalating. */
    static String confirmedLateText(String title, String timeHm, String confirmedHm) {
        return "Confirmada a las " + MedTimes.normalize(confirmedHm) + ": " + clean(title)
                + " de las " + MedTimes.normalize(timeHm);
    }

    private static String clean(String title) {
        String t = title == null ? "" : title.trim();
        return t.isEmpty() ? "Medicina" : t;
    }
}
