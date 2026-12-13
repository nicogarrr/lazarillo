package org.lazarillo.os;

import android.Manifest;
import android.app.admin.DeviceAdminReceiver;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.UserManager;
import android.util.Log;

/**
 * Official Android Enterprise Device Owner receiver.
 * Activated via ADB on a fresh phone (before adding Google account):
 *   adb shell dpm set-device-owner org.lazarillo.os/.LazarilloDeviceAdminReceiver
 *
 * Keeps bootloader LOCKED so CaixaBank (Play Integrity), WhatsApp & VoLTE work 100%.
 */
public final class LazarilloDeviceAdminReceiver extends DeviceAdminReceiver {
    private static final String TAG = "LazarilloDPM";

    private static final String[] AUTO_PERMISSIONS = {
            Manifest.permission.CALL_PHONE,
            Manifest.permission.ANSWER_PHONE_CALLS,
            Manifest.permission.READ_PHONE_STATE,
            Manifest.permission.READ_CALL_LOG,
            Manifest.permission.READ_CONTACTS,
            Manifest.permission.WRITE_CONTACTS,
            Manifest.permission.CAMERA,
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION,
            Manifest.permission.ACCESS_BACKGROUND_LOCATION,
            Manifest.permission.POST_NOTIFICATIONS,
            Manifest.permission.READ_MEDIA_IMAGES,
            Manifest.permission.READ_EXTERNAL_STORAGE,
            Manifest.permission.RECEIVE_SMS,
            Manifest.permission.READ_SMS,
            // Pulsera BLE (mejora 4): sin estos permisos BandManager deja el
            // puente inactivo. En API < 31 setPermissionGrantState los ignora
            // (RuntimeException capturada por el bucle).
            Manifest.permission.BLUETOOTH_SCAN,
            Manifest.permission.BLUETOOTH_CONNECT
    };

    /**
     * Safe system restrictions: NEVER include DISALLOW_ADJUST_VOLUME (which mutes master audio
     * in AOSP) ni DISALLOW_MODIFY_ACCOUNTS (impediría el flujo opcional de cuenta Google en la
     * ventana de mantenimiento; el mayor no llega a Ajustes porque está fuera del kiosk).
     * Visible para tests (DeviceAdminPolicyTest).
     */
    static final String[] SAFE_RESTRICTIONS = {
            UserManager.DISALLOW_INSTALL_UNKNOWN_SOURCES,
            UserManager.DISALLOW_INSTALL_UNKNOWN_SOURCES_GLOBALLY,
            UserManager.DISALLOW_FACTORY_RESET,
            UserManager.DISALLOW_SAFE_BOOT,
            UserManager.DISALLOW_ADD_USER,
            UserManager.DISALLOW_CONFIG_LOCALE,
            UserManager.DISALLOW_AIRPLANE_MODE,
            // Datos móviles (9 dic 2026, hilo de usuarios de LazarilloOS): que el mayor no pueda
            // apagar los datos ni tocar la red móvil por accidente. El Device Owner sí puede.
            UserManager.DISALLOW_CONFIG_MOBILE_NETWORKS
    };

    /**
     * Kiosk LockTask whitelist: NO es una lista fija aquí, la calcula
     * KioskPackages.resolve(profile_overrides) = base del sistema + extra_apps
     * de la familia - DENIED (Play Store nunca). Así las apps que la familia
     * permite en "Más apps" también se abren con el móvil blindado, y las que
     * la familia quita dejan de abrirse. Sigue excluyendo launchers OEM,
     * Ajustes de Android y Play Store para que el mayor NUNCA escape de
     * LazarilloOS por botones de navegación o notificaciones.
     */

    /** Bloatware de operadora/fabricante que se oculta, salvo que la familia lo permita en extra_apps. */
    private static final String[] BLOATWARE = {
            "com.android.stk",
            "com.taboola.mip",
            "com.glance.lockscreenM",
            "com.aura.oobe.motorola",
            "com.orange.aura.oobe",
            "com.aura.oobe.vodafone",
            "com.motorola.brapps",
            "com.facebook.katana",
            "com.facebook.appmanager",
            "com.facebook.system",
            "com.facebook.services",
            "com.instagram.android",
            "com.google.android.videos",
            "com.google.android.apps.youtube.music"
    };

    public static ComponentName component(Context c) {
        return new ComponentName(c.getApplicationContext(), LazarilloDeviceAdminReceiver.class);
    }

    public static boolean isDeviceOwner(Context c) {
        DevicePolicyManager dpm = (DevicePolicyManager) c.getSystemService(Context.DEVICE_POLICY_SERVICE);
        return dpm != null && dpm.isDeviceOwnerApp(c.getPackageName());
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        super.onReceive(context, intent);
        if (intent != null && "org.lazarillo.os.SYNC_TIME".equals(intent.getAction())) {
            long epoch = intent.getLongExtra("epoch_ms", 0L);
            if (epoch > 0 && isDeviceOwner(context)) {
                DevicePolicyManager dpm = (DevicePolicyManager) context.getSystemService(Context.DEVICE_POLICY_SERVICE);
                if (dpm != null) {
                    try {
                        dpm.setTimeZone(component(context), "Europe/Madrid");
                        dpm.setTime(component(context), epoch);
                    } catch (RuntimeException ignored) {}
                }
            }
        }
    }

    @Override
    public void onEnabled(Context context, Intent intent) {
        super.onEnabled(context, intent);
        applyPoliciesIfOwner(context);
    }

    /**
     * Whether auto-granting perm makes sense on this API level. POST_NOTIFICATIONS and
     * READ_MEDIA_IMAGES only exist from Android 13, and BLUETOOTH_SCAN/CONNECT from Android 12:
     * before that, setPermissionGrantState for an unknown permission can block (seen on
     * Android 10, AbueloOS v0.3.0), so those grants are skipped, not attempted and caught.
     * Visible para tests (PerformancePrimitivesTest).
     */
    static boolean autoGrantApplies(String perm, int sdkInt) {
        if (sdkInt < 33 && (Manifest.permission.POST_NOTIFICATIONS.equals(perm)
                || Manifest.permission.READ_MEDIA_IMAGES.equals(perm))) return false;
        if (sdkInt < 31 && (Manifest.permission.BLUETOOTH_SCAN.equals(perm)
                || Manifest.permission.BLUETOOTH_CONNECT.equals(perm))) return false;
        return true;
    }

    /** Applies all Device Owner protections silently if we own the device; no-op otherwise. */
    public static void applyPoliciesIfOwner(Context c) {
        DevicePolicyManager dpm = (DevicePolicyManager) c.getSystemService(Context.DEVICE_POLICY_SERVICE);
        if (dpm == null || !dpm.isDeviceOwnerApp(c.getPackageName())) {
            return;
        }
        ComponentName admin = component(c);
        String pkg = c.getPackageName();
        try {
            // 1. Re-enable Android Backup Service (disabled by default in Device Owner) so WhatsApp Drive works
            dpm.setBackupServiceEnabled(admin, true);

            // 2. Ensure master audio is NEVER muted & kill the swipe Lock Screen ("Efecto Móvil de Tapa")
            dpm.setMasterVolumeMuted(admin, false);
            try {
                dpm.setKeyguardDisabled(admin, true);
            } catch (RuntimeException ignored) {}

            // 3. Auto-grant all runtime permissions so the elder NEVER sees a permission popup
            for (String perm : AUTO_PERMISSIONS) {
                if (!autoGrantApplies(perm, Build.VERSION.SDK_INT)) continue;
                try {
                    dpm.setPermissionGrantState(admin, pkg, perm,
                            DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED);
                } catch (RuntimeException ignored) {}
            }

            // 4. Clear any hard install block during USB provisioning & apply safe OS restrictions
            dpm.clearUserRestriction(admin, UserManager.DISALLOW_INSTALL_APPS);
            dpm.clearUserRestriction(admin, UserManager.DISALLOW_UNINSTALL_APPS);
            for (String r : SAFE_RESTRICTIONS) {
                try {
                    dpm.addUserRestriction(admin, r);
                } catch (RuntimeException ignored) {}
            }
            try {
                dpm.setTimeZone(admin, "Europe/Madrid");
            } catch (RuntimeException ignored) {}

            // 5. Force GPS Location ON for family safety & automatic Church/Mass geofence
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                dpm.setLocationEnabled(admin, true);
            }

            // 6. Hide carrier SIM Toolkit popups & commercial OEM adware (Taboola, Glance, Aura, Meta),
            //    NEVER hiding Play Store (com.android.vending) or OEM Dialer (112 emergency calls).
            //    Una app de esta lista permitida por la familia (extra_apps) se DESOCULTA: si la
            //    familia la permite, el mayor tiene que poder abrirla (caso Facebook, 9 dic 2026).
            reconcileHiddenApps(dpm, admin,
                    KioskPackages.resolve(c, LazarilloStore.profileOverrides(c)));

            // 6b. Silence noisy marketing/tips notifications (e.g. Motorola Tips popup over clock!)
            String[] noisyPackages = {
                    "com.motorola.moto",
                    "com.motorola.actions",
                    "com.motorola.genie",
                    "com.motorola.personalize",
                    "com.google.android.youtube",
                    "com.google.android.apps.photos"
            };
            for (String noisy : noisyPackages) {
                // POST_NOTIFICATIONS is a runtime permission only from Android 13.
                if (Build.VERSION.SDK_INT < 33) break;
                try {
                    dpm.setPermissionGrantState(admin, noisy, Manifest.permission.POST_NOTIFICATIONS,
                            DevicePolicyManager.PERMISSION_GRANT_STATE_DENIED);
                } catch (RuntimeException ignored) {}
            }
            // 7. Set LazarilloOS as persistent default Home Launcher
            IntentFilter homeFilter = new IntentFilter(Intent.ACTION_MAIN);
            homeFilter.addCategory(Intent.CATEGORY_HOME);
            homeFilter.addCategory(Intent.CATEGORY_DEFAULT);
            dpm.addPersistentPreferredActivity(admin, homeFilter, new ComponentName(c, HomeActivity.class));

            // 8. Disable Assistant / Circle-to-Search long-press escapes if allowed by OS
            String[] disabledGestures = {
                    "assist_long_press_home_enabled",
                    "assist_touch_gesture_enabled",
                    "search_press_hold_nav_handle_enabled"
            };
            for (String key : disabledGestures) {
                try {
                    dpm.setSecureSetting(admin, key, "0");
                } catch (RuntimeException ignored) {}
            }

            // 9. Enforce LockTask Kiosk Shield (hides '|||' Recents button & blocks Notification Shade)
            enforceKioskShield(c);

            Log.i(TAG, "Device Owner policies enforced cleanly");
        } catch (RuntimeException e) {
            Log.w(TAG, "Failed applying some Device Owner policies", e);
        }
    }

    /**
     * Synchronizes LockTask kiosk features + StatusBar curtain block according to whether
     * a family member currently opened the 15-minute technician maintenance window.
     */
    public static void enforceKioskShield(Context c) {
        DevicePolicyManager dpm = (DevicePolicyManager) c.getSystemService(Context.DEVICE_POLICY_SERVICE);
        if (dpm == null || !dpm.isDeviceOwnerApp(c.getPackageName())) return;
        ComponentName admin = component(c);
        boolean maintenance = LazarilloStore.isMaintenanceModeActive(c);
        try {
            if (maintenance) {
                dpm.setLockTaskPackages(admin, new String[0]);
                try {
                    dpm.setStatusBarDisabled(admin, false);
                } catch (RuntimeException ignored) {}
                dpm.clearUserRestriction(admin, UserManager.DISALLOW_INSTALL_APPS);
                dpm.clearUserRestriction(admin, UserManager.DISALLOW_UNINSTALL_APPS);
            } else {
                // Lista dinámica: base + extra_apps de la familia - DENIED (nunca Play Store).
                java.util.List<String> kiosk =
                        KioskPackages.resolve(c, LazarilloStore.profileOverrides(c));
                dpm.setLockTaskPackages(admin, kiosk.toArray(new String[0]));
                reconcileHiddenApps(dpm, admin, kiosk);
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    // Keep ONLY Home ('O') and Power menu; omit OVERVIEW ('|||'), NOTIFICATIONS & KEYGUARD!
                    dpm.setLockTaskFeatures(admin,
                            DevicePolicyManager.LOCK_TASK_FEATURE_HOME
                                    | DevicePolicyManager.LOCK_TASK_FEATURE_GLOBAL_ACTIONS);
                }
                try {
                    dpm.setStatusBarDisabled(admin, true);
                } catch (RuntimeException ignored) {}
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "Could not update kiosk shield", e);
        }
    }

    /**
     * Oculta el bloatware salvo lo permitido por la familia y desoculta lo permitido.
     * Idempotente: se puede llamar tras cada sync de profile_overrides.
     */
    private static void reconcileHiddenApps(DevicePolicyManager dpm, ComponentName admin,
                                            java.util.List<String> whitelist) {
        for (String junk : BLOATWARE) {
            try {
                dpm.setApplicationHidden(admin, junk, !whitelist.contains(junk));
            } catch (RuntimeException ignored) {}
        }
        for (String pkg : whitelist) {
            try {
                dpm.setApplicationHidden(admin, pkg, false);
            } catch (RuntimeException ignored) {}
        }
    }

    /** Opens or closes the 15-minute family technician window (allows Android Settings & app setup). */
    public static void setFamilyMaintenanceMode(Context c, boolean unlocked) {
        LazarilloStore.setMaintenanceMinutes(c, unlocked ? 15 : 0);
        enforceKioskShield(c);
    }

    /** Emergency clean exit from Device Owner without wiping the grandparent's phone. */
    @SuppressWarnings("deprecation")
    public static boolean releaseDeviceOwner(Context c) {
        DevicePolicyManager dpm = (DevicePolicyManager) c.getSystemService(Context.DEVICE_POLICY_SERVICE);
        if (dpm == null || !dpm.isDeviceOwnerApp(c.getPackageName())) return false;
        ComponentName admin = component(c);
        try {
            for (String r : SAFE_RESTRICTIONS) {
                dpm.clearUserRestriction(admin, r);
            }
            dpm.clearUserRestriction(admin, UserManager.DISALLOW_INSTALL_APPS);
            dpm.clearUserRestriction(admin, UserManager.DISALLOW_UNINSTALL_APPS);
            dpm.clearPackagePersistentPreferredActivities(admin, c.getPackageName());
            try {
                dpm.setStatusBarDisabled(admin, false);
                dpm.setLockTaskPackages(admin, new String[0]);
                dpm.setKeyguardDisabled(admin, false);
                dpm.setApplicationHidden(admin, "com.android.stk", false);
            } catch (RuntimeException ignored) {}
            dpm.clearDeviceOwnerApp(c.getPackageName());
            return true;
        } catch (RuntimeException e) {
            Log.e(TAG, "Could not release Device Owner", e);
            return false;
        }
    }
}
