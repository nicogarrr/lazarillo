package org.lazarillo.os;

import android.annotation.SuppressLint;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.location.LocationRequest;
import android.media.AudioManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Unified background guardian:
 * 1. Keeps ringer, call, notification & alarm at 100% (unless in Church/Clinic geofence or 1h quiet mode,
 *    where it switches to Vibrate and automatically restores 100% once they leave!).
 * 2. Enforces minimum screen brightness >= 45% (115/255) so screen never looks "dead/black".
 * 3. Records invisible "Buenos días" morning check-in when elder first touches the phone.
 * 4. Periodically syncs contacts, reminders, geofences & GPS/battery telemetry with Supabase.
 */
public final class LazarilloCoreService extends Service {
    private static final String TAG = "LazarilloCore";
    private static final String CHANNEL_ID = "lazarillo_guardian";
    private static final int NOTIF_ID = 1001;
    private static final int MIN_BRIGHTNESS = 115; // ~45% of 255
    private static final long TICK_MS = 30_000L;
    /** Margen de la marca de llamada-alarma (C): cubre desde que el screening
     *  rompe el silencio hasta que el timbre suena de verdad (Telecom tarda en
     *  poner el modo RINGTONE). */
    public static final long LLAMADA_ALARMA_MARGEN_MS = 45_000L;
    private static final long SYNC_INTERVAL_MS = 180_000L; // 3 min
    /** A2: en modo exterior se publica a la familia cada 1 min (los fixes
     *  llegan a su propia cadencia, ~10 min [medido]: no es GPS en directo). */
    private static final long SYNC_INTERVAL_OUTDOOR_MS = 60_000L; // 1 min

    private static final int[] LOUD_STREAMS = {
            AudioManager.STREAM_RING,
            AudioManager.STREAM_NOTIFICATION,
            AudioManager.STREAM_ALARM,
            AudioManager.STREAM_VOICE_CALL,
            AudioManager.STREAM_MUSIC,
            AudioManager.STREAM_SYSTEM,
            AudioManager.STREAM_DTMF
    };

    private final Handler handler = new Handler(Looper.getMainLooper());
    /**
     * The service's own safe-state checks (tick, broadcasts, settings changes, starts) run here,
     * off the main thread and coalesced (CoalescedRunner, importado de AbueloOS v0.3.0): each
     * check is a burst of calls into system services, and our own volume sets fire the receiver
     * and the settings observer again, so one change used to queue several full checks on the
     * main thread. Created in onCreate right after startInForeground, before the receiver,
     * observer and tick that ask for checks are registered. Other classes still call the static
     * enforceSafeState directly and synchronously (medication alarm, incoming call, TTS, volume
     * keys): those paths do not change.
     */
    private HandlerThread safeStateThread;
    private CoalescedRunner safeStateRunner;
    /**
     * Process-wide: stream limits are read once (StreamLimitCache), not on every background
     * check. The call stream's min is read live: newer Android may move it while a Bluetooth
     * call device comes and goes (AOSP main, not checked on Android 9-15). Only the service's
     * own background checks use the cache; the synchronous static path reads max fresh, as
     * before.
     */
    private static final StreamLimitCache STREAM_LIMITS =
            new StreamLimitCache(AudioManager.STREAM_VOICE_CALL);
    private long lastCloudSyncAt = 0L;
    /** Newest fix this service asked for itself; last-known locations stay null on a phone
     *  where no other app requests positions, so without this the family never sees one. */
    private volatile Location ownFix;
    /** True once requestLocationUpdates succeeded; until then every tick retries (the permission
     *  may arrive after the service started, e.g. when device-owner setup grants it). */
    private boolean locationStarted;

    /** A full class, not a lambda: before Android 11 the three provider/status callbacks have
     *  no default body, and a lambda listener crashes the whole launcher (AbstractMethodError)
     *  the first time Android calls one of them, e.g. when location is switched off. */
    private final LocationListener fixListener = new LocationListener() {
        @Override
        public void onLocationChanged(Location loc) {
            ownFix = loc;
        }

        @Override
        public void onProviderEnabled(String provider) {}

        @Override
        public void onProviderDisabled(String provider) {
            ownFix = null; // location switched off: stop trusting the old fix
        }

        @Override
        public void onStatusChanged(String provider, int status, Bundle extras) {}
    };

    /** The family map only gets positions this recent; older ones are sent as "no position". */
    private static final long MAP_FIX_MAX_AGE_MS = 30 * 60_000L;
    /** A church/clinic quiet zone keeps trusting a fix this long (signal is poor indoors);
     *  after that, without a newer fix, the phone goes back to ringing. */
    private static final long QUIET_FIX_MAX_AGE_MS = 3 * 60 * 60_000L;

    private final Runnable periodicTick = new Runnable() {
        @Override
        public void run() {
            requestSafeState();
            ensureLocationUpdates();
            // Pulsera (mejora 4/P1): si el aprovisionamiento trajo band_mac y
            // ya hay permisos BLE, arranca el puente; si no, queda inactivo.
            try {
                org.lazarillo.os.band.BandManager.ensureStarted(LazarilloCoreService.this);
            } catch (RuntimeException ex) {
                android.util.Log.w(TAG, "pulsera BLE no arrancó", ex);
            }
            checkGeofencesAndSync();
            // C3: el AlertEngine avanza en segundo plano (auditoría 9 dic: el
            // tick solo corría con la pantalla SOS abierta y un reinicio lo
            // perdía todo). 30 s bastan: con la pantalla SOS abierta, ella
            // misma hace tick cada 1 s. Nunca lanza: un fallo aquí no puede
            // tumbar las guardias del kiosk.
            try {
                org.lazarillo.os.alerts.AlertCenter.tick(LazarilloCoreService.this,
                        System.currentTimeMillis() / 1000L, SystemClock.elapsedRealtime() / 1000L);
            } catch (RuntimeException ex) {
                // C3b (auditor): nunca un catch mudo. Un fallo del motor no
                // puede tumbar las guardias del kiosk, pero tampoco morir
                // sin dejar rastro: Log.e + contador persistente (visible
                // en LazarilloStore.alertTickErrors para el diagnóstico).
                android.util.Log.e("LazarilloCore", "tick del motor de alertas falló", ex);
                LazarilloStore.incrAlertTickErrors(LazarilloCoreService.this);
            }
            // Escalado de medicinas sin confirmar (027): mismo tick de 30 s.
            // Tras flag de familia apagado por defecto: sin flag es un no-op
            // inmediato. Nunca lanza: un fallo aquí no tumba las guardias.
            try {
                MedEscalationRunner.tick(LazarilloCoreService.this);
            } catch (RuntimeException ex) {
                android.util.Log.e("LazarilloCore", "tick de escalado de medicinas falló", ex);
                LazarilloStore.incrAlertTickErrors(LazarilloCoreService.this);
            }
            handler.postDelayed(this, TICK_MS);
        }
    };

    private final android.database.ContentObserver settingsVolumeGuard =
            new android.database.ContentObserver(new Handler(Looper.getMainLooper())) {
                @Override
                public void onChange(boolean selfChange) {
                    requestSafeState();
                }
            };

    private final BroadcastReceiver instantGuards = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (Intent.ACTION_USER_PRESENT.equals(intent.getAction())
                    || Intent.ACTION_SCREEN_ON.equals(intent.getAction())) {
                String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
                LazarilloStore.recordMorningActivity(context, today);
            }
            if (Intent.ACTION_SCREEN_OFF.equals(intent.getAction())) {
                ReturnHome.onScreenOff(context);
                return; // nothing to enforce while the screen is off
            } else if (Intent.ACTION_SCREEN_ON.equals(intent.getAction())) {
                ReturnHome.onScreenOn(context);
            }
            requestSafeState();
        }
    };

    static final String ACTION_SYNC_NOW = "org.lazarillo.os.SYNC_NOW";

    /** Runs a cloud sync right away (e.g. just after the credentials arrive over ADB). */
    public static void requestSyncNow(Context c) {
        try {
            c.startForegroundService(new Intent(c, LazarilloCoreService.class).setAction(ACTION_SYNC_NOW));
        } catch (RuntimeException e) {
            Log.w(TAG, "Could not start service for sync, running it here", e);
            final Context app = c.getApplicationContext();
            // Sin fix que emparejar: exterior solo puede declararse sin_posicion.
            final String modo = OutdoorCore.modoPosicionSync(
                    LazarilloStore.outdoorExterior(app), false);
            new Thread(() -> FamilySyncClient.syncAll(app, null, modo),
                    "lazarillo-sync-now").start();
        }
    }

    public static void start(Context c) {
        try {
            c.startForegroundService(new Intent(c, LazarilloCoreService.class));
        } catch (RuntimeException e) {
            Log.w(TAG, "Could not start foreground service", e);
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        startInForeground();
        safeStateThread = new HandlerThread("lazarillo-safe-state");
        safeStateThread.start();
        final Handler safeStateHandler = new Handler(safeStateThread.getLooper());
        safeStateRunner = new CoalescedRunner(safeStateHandler::post, this::runSafeState);
        // Off the main thread and off the safe-state thread: each setPermissionGrantState waits
        // for the permission controller (up to 20 s a call on Android 13+, AbueloOS v0.3.0),
        // which made «executing service» ANRs at start-up when this ran in onCreate. Nothing
        // below needs the grants at once: location is retried every tick, and Home sets the
        // kiosk itself (enforceKioskShield) before startLockTask.
        final Context app = getApplicationContext();
        new Thread(() -> LazarilloDeviceAdminReceiver.applyPoliciesIfOwner(app),
                "lazarillo-policies").start();
        // Un force-stop o un reinicio puede haber borrado la alarma del SOS:
        // si había un deadline pendiente, se rearma al arrancar el servicio.
        SosScheduler.rescheduleIfPending(this);
        ReturnHome.startTracking(this);

        IntentFilter f = new IntentFilter();
        f.addAction("android.media.VOLUME_CHANGED_ACTION");
        f.addAction(AudioManager.RINGER_MODE_CHANGED_ACTION);
        f.addAction(NotificationManager.ACTION_INTERRUPTION_FILTER_CHANGED);
        f.addAction(Intent.ACTION_SCREEN_ON);
        // SCREEN_OFF only reaches receivers registered in code (never the manifest).
        f.addAction(Intent.ACTION_SCREEN_OFF);
        f.addAction(Intent.ACTION_USER_PRESENT);
        registerReceiver(instantGuards, f, Context.RECEIVER_EXPORTED);
        try {
            getContentResolver().registerContentObserver(
                    Settings.System.CONTENT_URI, true, settingsVolumeGuard);
        } catch (RuntimeException ignored) {}

        handler.post(periodicTick); // its first run starts location updates (see ensureLocationUpdates)

        // D: detector de caídas por acelerómetro (declara CANDIDATO al motor;
        // nunca confirma). ~20 Hz (SENSOR_DELAY_GAME) para ver la caída libre
        // sin cebar la batería [sin verificar] consumo en móvil real. Sin
        // acelerómetro (o si el registro falla), el resto del servicio sigue.
        try {
            SensorManager sm = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
            Sensor acc = sm == null ? null : sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
            if (acc != null) {
                fallDetector = new FallDetectorCore();
                sm.registerListener(fallListener, acc, SensorManager.SENSOR_DELAY_GAME);
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "sin acelerómetro: detector de caídas apagado", e);
        }
    }

    /** D: cada muestra va al FallDetectorCore; lo que declare va al motor. */
    private volatile FallDetectorCore fallDetector;
    /** B: dentro/fuera de cada geocerca con histéresis; declara al motor. */
    private final FenceCore fenceCore = new FenceCore();
    /** A2: modo exterior (geocerca de salida 'home' + pulsera sin posición confirmada). */
    private final OutdoorCore outdoorCore = new OutdoorCore();
    /** A2: fence dedicado del modo exterior: solo lo alimentan fixes aptos. */
    private final FenceCore outdoorFenceCore = new FenceCore();
    /** Marca monotónica (elapsedRealtime ms) del último fix apto evaluado;
     *  OutdoorCore la compara con orden estrictamente creciente. */
    private long outdoorFixMonoMs = -1;
    private boolean outdoorStateLoaded;
    private final SensorEventListener fallListener = new SensorEventListener() {
        @Override
        public void onSensorChanged(SensorEvent e) {
            FallDetectorCore detector = fallDetector;
            if (detector == null || e.values == null || e.values.length < 3) return;
            FallDetectorCore.Resultado r;
            try {
                r = detector.muestra(e.timestamp / 1_000_000L,
                        e.values[0], e.values[1], e.values[2]);
            } catch (RuntimeException ex) {
                return; // una muestra mala nunca tumba las guardias
            }
            if (r == FallDetectorCore.Resultado.NADA) return;
            try {
                long t = System.currentTimeMillis() / 1000L;
                org.lazarillo.os.alerts.AlertEngine.Event ev =
                        new org.lazarillo.os.alerts.AlertEngine.Event();
                ev.source = "movil";
                ev.type = r == FallDetectorCore.Resultado.CANDIDATO
                        ? "fall_candidate" : "fall_normal";
                ev.tag = org.lazarillo.os.alerts.AlertCenter.sosTag(LazarilloCoreService.this);
                ev.evidenceT = t;
                long mono = SystemClock.elapsedRealtime() / 1000L;
                org.lazarillo.os.alerts.AlertCenter.procesar(LazarilloCoreService.this, ev, t, mono,
                        org.lazarillo.os.alerts.AlertCenter.bootCount(LazarilloCoreService.this));
                org.lazarillo.os.alerts.AlertCenter.tick(LazarilloCoreService.this, t, mono);
            } catch (RuntimeException ex) {
                Log.w(TAG, "evento de caída no procesado", ex);
            }
        }

        @Override
        public void onAccuracyChanged(Sensor sensor, int accuracy) {}
    };

    private static final long FIX_INTERVAL_MS = 10 * 60_000L;

    private boolean hasLocationPermission() {
        return checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    /** Starts position updates as soon as there is permission; cheap to call every tick. */
    private void ensureLocationUpdates() {
        if (locationStarted || !hasLocationPermission()) return;
        // Android 14+: the foreground service may have started without the location type
        // (no permission then); claim it now so updates keep coming in the background.
        if (Build.VERSION.SDK_INT >= 34) startInForeground();
        startLocationUpdates();
    }

    /** A position every 10 min at balanced power (Wi-Fi / cell, GPS only if needed): enough for
     *  the family map and the church/clinic quiet zones without keeping GPS on. No minimum
     *  distance, so a fix keeps arriving while they stay at home and the map stays current.
     *  Android 12+ uses the fused provider; older phones the network provider, or GPS. */
    @SuppressLint("MissingPermission")
    private void startLocationUpdates() {
        try {
            LocationManager lm = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
            if (lm == null) return;
            lm.removeUpdates(fixListener); // never registered twice
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
                    && lm.hasProvider(LocationManager.FUSED_PROVIDER)) {
                LocationRequest req = new LocationRequest.Builder(FIX_INTERVAL_MS)
                        .setQuality(LocationRequest.QUALITY_BALANCED_POWER_ACCURACY)
                        .build();
                lm.requestLocationUpdates(LocationManager.FUSED_PROVIDER, req,
                        getMainExecutor(), fixListener);
            } else {
                String provider = lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
                        ? LocationManager.NETWORK_PROVIDER : LocationManager.GPS_PROVIDER;
                lm.requestLocationUpdates(provider, FIX_INTERVAL_MS, 0f, fixListener,
                        Looper.getMainLooper());
            }
            locationStarted = true;
        } catch (RuntimeException e) { // no permission yet, or provider missing: retried next tick
            Log.w(TAG, "Location updates unavailable", e);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        requestSafeState();
        if (intent != null && ACTION_SYNC_NOW.equals(intent.getAction())) {
            startInForeground(); // answers this startForegroundService call even if already running
            lastCloudSyncAt = 0L;
            handler.post(this::checkGeofencesAndSync);
        }
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        handler.removeCallbacks(periodicTick);
        if (safeStateRunner != null) safeStateRunner.shutdown();
        if (safeStateThread != null) safeStateThread.quitSafely();
        try {
            LocationManager lm = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
            if (lm != null) lm.removeUpdates(fixListener);
        } catch (RuntimeException ignored) {}
        try {
            unregisterReceiver(instantGuards);
        } catch (RuntimeException ignored) {}
        // D (reserva de auditoría): soltar el acelerómetro al morir el
        // servicio; sin esto el listener quedaba registrado (fuga real).
        try {
            SensorManager sm = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
            if (sm != null) sm.unregisterListener(fallListener);
        } catch (RuntimeException ignored) {}
        try {
            getContentResolver().unregisterContentObserver(settingsVolumeGuard);
        } catch (RuntimeException ignored) {}
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void startInForeground() {
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID, "Protección Familiar LazarilloOS", NotificationManager.IMPORTANCE_MIN);
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
        Notification notif = new Notification.Builder(this, CHANNEL_ID)
                .setContentTitle("LazarilloOS activo")
                .setContentText("Sonido, brillo y conexión familiar protegidos")
                .setSmallIcon(android.R.drawable.ic_lock_idle_lock)
                .setOngoing(true)
                .build();
        if (Build.VERSION.SDK_INT >= 34) {
            // Android 14+ checks every type claimed: asking for "location" without the location
            // permission throws, the service never becomes foreground and Android then kills the
            // whole app (it is the launcher). So claim location only when it is allowed.
            int types = ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE;
            if (hasLocationPermission()) types |= ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION;
            try {
                startForeground(NOTIF_ID, notif, types);
                return;
            } catch (RuntimeException e) {
                Log.w(TAG, "Foreground with types " + types + " refused, retrying special use only", e);
            }
            try {
                startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            } catch (RuntimeException e) {
                Log.w(TAG, "Foreground start failed", e);
            }
            return;
        }
        try {
            startForeground(NOTIF_ID, notif);
        } catch (RuntimeException e) {
            Log.w(TAG, "Foreground start fallback", e);
        }
    }

    /**
     * Asks for one check on the service's own thread; a burst (its own volume sets fire the
     * receiver and the settings observer again) folds into one run, and a request during a run
     * gets exactly one more (CoalescedRunner). No-op before onCreate creates the runner.
     */
    private void requestSafeState() {
        CoalescedRunner runner = safeStateRunner;
        if (runner != null) runner.request();
    }

    /** One background check. Caught here: an uncaught throw on this thread would kill the launcher. */
    private void runSafeState() {
        try {
            enforceSafeState(this, "service", true);
        } catch (RuntimeException e) {
            Log.w(TAG, "Safe state check failed: " + e.getClass().getSimpleName());
        }
    }

    /** Synchronous check, as before: medication alarm, incoming call, TTS and volume keys. */
    public static void enforceSafeState(Context c, String reason) {
        enforceSafeState(c, reason, false);
    }

    private static void enforceSafeState(Context c, String reason, boolean useStreamLimitCache) {
        AudioManager audio = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);

        // 1. Disable Do Not Disturb
        if (nm != null && nm.isNotificationPolicyAccessGranted()
                && nm.getCurrentInterruptionFilter() != NotificationManager.INTERRUPTION_FILTER_ALL) {
            try {
                nm.setInterruptionFilter(NotificationManager.INTERRUPTION_FILTER_ALL);
            } catch (RuntimeException ignored) {}
        }

        // 2. Volume or Automatic Church/Doctor Vibration Mode
        if (audio != null) {
            // Llamada-alarma (C): con la marca viva NO se vuelve a vibración
            // hasta que el timbre suena de verdad. El margen de la marca
            // (~45 s) cubre el hueco entre el screening y que Telecom ponga
            // el modo RINGTONE: sin él, esta guardia vería modo NORMAL justo
            // después de romper el silencio y devolvería el móvil a vibración
            // ANTES del primer timbre (auditoría 9 dic, medido). Se limpia al
            // terminar la llamada (ya sonó y el modo vuelve a NORMAL) o al
            // agotarse el margen sin timbre, y entonces cae abajo, donde
            // isTemporaryQuietActive decide vibración o 100%.
            boolean alarmaProtegida = false;
            long alarmaHasta = LazarilloStore.llamadaAlarmaHasta(c);
            if (alarmaHasta > 0) {
                boolean sonando = audio.getMode() != AudioManager.MODE_NORMAL;
                if (sonando) {
                    LazarilloStore.setLlamadaAlarmaSono(c, true);
                    alarmaProtegida = true;
                } else if (LazarilloStore.llamadaAlarmaSono(c)
                        || System.currentTimeMillis() >= alarmaHasta) {
                    LazarilloStore.setLlamadaAlarma(c, 0);
                } else {
                    alarmaProtegida = true;
                }
            }
            if (!alarmaProtegida) {
                if (LazarilloStore.isTemporaryQuietActive(c)) {
                    if (audio.getRingerMode() != AudioManager.RINGER_MODE_VIBRATE) {
                        try {
                            audio.setRingerMode(AudioManager.RINGER_MODE_VIBRATE);
                        } catch (RuntimeException ignored) {}
                    }
                } else {
                    if (audio.getRingerMode() != AudioManager.RINGER_MODE_NORMAL) {
                        try {
                            audio.setRingerMode(AudioManager.RINGER_MODE_NORMAL);
                        } catch (RuntimeException ignored) {}
                    }
                    if (LazarilloStore.remoteVolumeEnabled(c)) {
                        enforceRemoteVolume(c, audio, useStreamLimitCache);
                    } else {
                        VolumeLevels.Streams cachedLimits = useStreamLimitCache
                                ? STREAM_LIMITS.over(new AndroidStreams(audio)) : null;
                        for (int stream : LOUD_STREAMS) {
                            int max = cachedLimits != null
                                    ? cachedLimits.max(stream)
                                    : audio.getStreamMaxVolume(stream);
                            if (audio.getStreamVolume(stream) < max) {
                                try {
                                    audio.setStreamVolume(stream, max, 0);
                                } catch (RuntimeException ignored) {}
                            }
                        }
                    }
                }
            }
        }

        // 3. Minimum Screen Brightness Floor (>= 45%) so screen never goes dark
        if (Settings.System.canWrite(c)) {
            try {
                int cur = Settings.System.getInt(c.getContentResolver(),
                        Settings.System.SCREEN_BRIGHTNESS, MIN_BRIGHTNESS);
                if (cur < MIN_BRIGHTNESS) {
                    Settings.System.putInt(c.getContentResolver(),
                            Settings.System.SCREEN_BRIGHTNESS, MIN_BRIGHTNESS);
                }
            } catch (RuntimeException ignored) {}
        }
    }

    /** VolumeLevels.Streams on the real AudioManager; min and max go through STREAM_LIMITS. */
    private static final class AndroidStreams implements VolumeLevels.Streams {
        private final AudioManager audio;

        AndroidStreams(AudioManager audio) {
            this.audio = audio;
        }

        /** Lowest index Android allows for the stream (API 28+). Throws when it cannot say:
         *  StreamLimitCache then uses 0 for this check and does not keep it. */
        @Override public int min(int stream) {
            return audio.getStreamMinVolume(stream);
        }

        @Override public int max(int stream) {
            return audio.getStreamMaxVolume(stream);
        }

        @Override public int get(int stream) {
            return audio.getStreamVolume(stream);
        }

        @Override public void set(int stream, int index) {
            audio.setStreamVolume(stream, index, 0);
        }

        @Override public void failed(int stream, RuntimeException e) {
            Log.w(TAG, "Volume not set for stream " + stream + ": "
                    + e.getClass().getSimpleName());
        }
    }

    /**
     * Volumen mínimo remoto (PR3, tras flag): aplica los mínimos de la
     * familia con suelo de emergencia (RemoteVolume/VolumeLevels), solo
     * sube salvo la aplicación exacta de unos mínimos nuevos, la alarma va
     * siempre al máximo y un grupo forzado a la baja se restaura y se
     * encola UN aviso por grupo y día para la familia. Solo se llama fuera
     * de silencio temporal (la rama de vibración de arriba manda).
     */
    private static void enforceRemoteVolume(Context c, AudioManager audio,
            boolean useStreamLimitCache) {
        // Background checks serve min/max from STREAM_LIMITS (read once per process);
        // the synchronous static path reads them fresh, as before PR6.
        VolumeLevels.Streams streams = useStreamLimitCache
                ? STREAM_LIMITS.over(new AndroidStreams(audio))
                : new AndroidStreams(audio);
        VolumeLevels levels = LazarilloStore.volumeLevels(c);
        boolean pending = LazarilloStore.volumeApplyPending(c);
        int[][] groupStreams = {
                {AudioManager.STREAM_RING, AudioManager.STREAM_NOTIFICATION,
                        AudioManager.STREAM_SYSTEM, AudioManager.STREAM_DTMF},
                {AudioManager.STREAM_VOICE_CALL},
                {AudioManager.STREAM_MUSIC}};
        int[] currentPct = new int[RemoteVolume.GROUPS];
        for (int g = 0; g < RemoteVolume.GROUPS; g++) {
            int lowest = -1;
            for (int stream : groupStreams[g]) {
                try {
                    int pct = RemoteVolume.pctOf(
                            audio.getStreamVolume(stream), streams.max(stream));
                    if (pct >= 0 && (lowest < 0 || pct < lowest)) lowest = pct;
                } catch (RuntimeException ignored) {}
            }
            currentPct[g] = lowest;
        }
        RemoteVolume.Plan plan = RemoteVolume.plan(levels, false, pending, currentPct);
        VolumeLevels.enforce(streams, new VolumeLevels.Groups(
                new int[]{AudioManager.STREAM_ALARM},
                groupStreams[RemoteVolume.RING],
                groupStreams[RemoteVolume.CALL],
                groupStreams[RemoteVolume.MEDIA]),
                RemoteVolume.effective(levels), plan.applyExact);
        if (pending && !plan.pendingAfter) {
            LazarilloStore.setVolumeApplyPending(c, false);
        }
        String day = new SimpleDateFormat("yyyy-MM-dd", Locale.ROOT).format(new Date());
        String time = new SimpleDateFormat("HH:mm", Locale.ROOT).format(new Date());
        for (int g = 0; g < RemoteVolume.GROUPS; g++) {
            if (plan.forced[g]) {
                LazarilloStore.recordVolumeForced(c, g, day, time);
            }
        }
    }

    @SuppressLint("MissingPermission")
    private void checkGeofencesAndSync() {
        Location last = bestLastLocation();
        long lastAge = last == null ? Long.MAX_VALUE : fixAgeMs(last);
        List<LazarilloStore.GeofenceZone> zones = LazarilloStore.geofences(this);
        // A2: geocerca de exterior. Tres estados distintos que no se mezclan:
        // - sin zona 'home' configurada: la función está APAGADA (y desactiva
        //   un exterior activo si la familia retira la última zona);
        // - fix viejo (>30 min, como el mapa de familia) o impreciso: SIN
        //   MUESTRA, no se evalúa y el modo se conserva (histéresis);
        // - fix fresco y apto: dentro/fuera de las zonas 'home'.
        int fenceOutdoor = OutdoorCore.FENCE_SIN_ZONA;
        for (LazarilloStore.GeofenceZone z : zones) {
            if ("home".equals(z.kind)) {
                fenceOutdoor = OutdoorCore.FENCE_SIN_MUESTRA;
                break;
            }
        }
        if (last != null && lastAge <= QUIET_FIX_MAX_AGE_MS) {
            boolean insideQuietZone = false;
            String zoneName = "";
            for (LazarilloStore.GeofenceZone z : zones) {
                if ("church".equals(z.kind) || "clinic".equals(z.kind)) {
                    float[] dist = new float[1];
                    Location.distanceBetween(last.getLatitude(), last.getLongitude(), z.lat, z.lon, dist);
                    // Hysteresis: enter within radius, exit past radius + 40m
                    if (dist[0] <= z.radiusMeters) {
                        insideQuietZone = true;
                        zoneName = z.name;
                        break;
                    }
                }
            }
            LazarilloStore.setInChurchGeofence(this, insideQuietZone, zoneName);

            // B: fence del móvil — TODAS las geocercas (la 011 de Nico
            // añadirá el flag 'alarma' por zona; interino, toda salida
            // avisa). FenceCore declara con histéresis; el motor avisa por
            // la vía de siempre. Cadencia: la de este tick de fix
            // (~10 min): NO es un fence en tiempo real [medido].
            java.util.List<FenceCore.Zona> muestra = new java.util.ArrayList<>();
            for (LazarilloStore.GeofenceZone z : zones) {
                float[] d = new float[1];
                Location.distanceBetween(last.getLatitude(), last.getLongitude(), z.lat, z.lon, d);
                muestra.add(new FenceCore.Zona(z.name, d[0], z.radiusMeters));
            }
            for (FenceCore.Transicion tr : fenceCore.muestra(muestra)) {
                try {
                    long t = System.currentTimeMillis() / 1000L;
                    org.lazarillo.os.alerts.AlertEngine.Event ev =
                            new org.lazarillo.os.alerts.AlertEngine.Event();
                    ev.source = "movil";
                    ev.type = tr.evento == FenceCore.Evento.SALIDA ? "fence_exit" : "fence_enter";
                    ev.tag = org.lazarillo.os.alerts.AlertCenter.sosTag(this);
                    ev.zone = tr.zona;
                    ev.evidenceT = t;
                    long mono = SystemClock.elapsedRealtime() / 1000L;
                    org.lazarillo.os.alerts.AlertCenter.procesar(this, ev, t, mono,
                            org.lazarillo.os.alerts.AlertCenter.bootCount(this));
                    org.lazarillo.os.alerts.AlertCenter.tick(this, t, mono);
                } catch (RuntimeException ex) {
                    Log.w(TAG, "evento de fence no procesado", ex);
                }
            }
            // A2: la geocerca de salida son las zonas kind='home' y tiene su
            // PROPIO FenceCore: solo lo alimentan fixes FRESCOS (≤30 min, como
            // el mapa) y con precisión apta. Un fix viejo de la histéresis de
            // silencio (3 h) o impreciso jamás toca la evidencia de exterior.
            if (fenceOutdoor == OutdoorCore.FENCE_SIN_MUESTRA
                    && OutdoorCore.fixAptoParaExterior(lastAge,
                            last.hasAccuracy(), last.getAccuracy())) {
                java.util.List<FenceCore.Zona> muestraHome = new java.util.ArrayList<>();
                for (LazarilloStore.GeofenceZone z : zones) {
                    if (!"home".equals(z.kind)) continue;
                    float[] d = new float[1];
                    Location.distanceBetween(last.getLatitude(), last.getLongitude(),
                            z.lat, z.lon, d);
                    muestraHome.add(new FenceCore.Zona(z.name, d[0], z.radiusMeters));
                }
                outdoorFenceCore.muestra(muestraHome);
                boolean dentroDeAlgunaHome = false;
                for (FenceCore.Zona z : muestraHome) {
                    if (outdoorFenceCore.estaDentro(z.nombre)) {
                        dentroDeAlgunaHome = true;
                        break;
                    }
                }
                fenceOutdoor = dentroDeAlgunaHome
                        ? OutdoorCore.FENCE_DENTRO : OutdoorCore.FENCE_FUERA;
                // Marca MONOTÓNICA del fix (como bestLastLocation): el
                // reloj de pared puede saltar y GPS lo fija por satélite.
                outdoorFixMonoMs = last.getElapsedRealtimeNanos() / 1_000_000L;
            }
        } else {
            // No usable position (location off, no permission, or hours without a fix):
            // never leave the phone stuck on vibrate because of an old church/clinic fix.
            LazarilloStore.setInChurchGeofence(this, false, "");
        }

        long now = System.currentTimeMillis();

        // A2: modo exterior. Activación: ≥2 observaciones aptas distintas fuera
        // sostenidas ≥5 min + pérdida de pulsera CONFIRMADA y continua ≥5 min
        // (presente en el propio tick de activación). Vuelta: entrada en la
        // geocerca, pulsera 'ok' (la UWB manda sobre el GPS) o retirada de la
        // zona home. La marca monotónica deduplica con orden estrictamente
        // creciente: un fix releído o desordenado no es muestra nueva.
        if (!outdoorStateLoaded) {
            LazarilloStore.loadOutdoorState(this, outdoorCore,
                    org.lazarillo.os.alerts.AlertCenter.bootCount(this));
            outdoorStateLoaded = true;
        }
        if (outdoorCore.evaluar(fenceOutdoor, bandCloudEstado(now), outdoorFixMonoMs,
                SystemClock.elapsedRealtime(), now)) {
            Log.i(TAG, "modo exterior: " + (outdoorCore.esExterior() ? "activado" : "desactivado"));
        }
        LazarilloStore.setOutdoorState(this, outdoorCore,
                org.lazarillo.os.alerts.AlertCenter.bootCount(this));

        // Cadencia de sync: en exterior publicamos cada 1 min (en casa, 3 min).
        // OJO: esto NO aumenta la cadencia de los fixes (~10 min [medido]);
        // no es GPS en directo, solo publicación más frecuente del último fix.
        long syncInterval = outdoorCore.esExterior() ? SYNC_INTERVAL_OUTDOOR_MS : SYNC_INTERVAL_MS;
        if (now - lastCloudSyncAt >= syncInterval) {
            lastCloudSyncAt = now;
            // A2: el modo y el fix se EMPAREJAN en este tick. El sync corre en
            // otro hilo y no relee el modo del almacén: recibe el modo decidido
            // aquí junto con el fix que lo justifica, para no combinar un fix
            // viejo con un modo nuevo.
            final boolean exteriorSnap = outdoorCore.esExterior();
            final Location locSnapshot;
            if (exteriorSnap) {
                // MISMA puerta de aptitud que la geocerca de exterior: un fix
                // solo fresco (≤30 min) pero impreciso (p. ej. red con 700 m)
                // NO se publica como exterior_gps: se declara sin_posicion y
                // no se envían coordenadas que parezcan exteriores.
                boolean fixApto = last != null && OutdoorCore.fixAptoParaExterior(
                        lastAge, last.hasAccuracy(), last.getAccuracy());
                locSnapshot = fixApto ? last : null;
            } else {
                // Only recent positions reach the family map; otherwise the sync clears it.
                locSnapshot = lastAge <= MAP_FIX_MAX_AGE_MS ? last : null;
            }
            final String modoSnapshot = OutdoorCore.modoPosicionSync(
                    exteriorSnap, exteriorSnap && locSnapshot != null);
            new Thread(() -> FamilySyncClient.syncAll(
                    getApplicationContext(), locSnapshot, modoSnapshot),
                    "lazarillo-sync").start();
        }
    }

    /**
     * A2: estado de la pulsera según la nube, en tres valores que NO se
     * colapsan: pérdida CONFIRMADA (no_fix/offline fresco), señal viva (ok
     * fresco) o DESCONOCIDA (sin pulsera, fetch fallido —la caché se vacía
     * en FamilySyncClient— o dato caducado). Solo la pérdida confirmada
     * alimenta el reloj de OutdoorCore.
     */
    private int bandCloudEstado(long nowMs) {
        return OutdoorCore.estadoTagDesdeNube(
                LazarilloStore.bandCloudZoneState(this),
                FamilySyncClient.parseTimestampMs(LazarilloStore.bandCloudUpdatedAt(this)),
                nowMs);
    }

    @SuppressLint("MissingPermission")
    private Location bestLastLocation() {
        try {
            LocationManager lm = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
            if (lm == null) return null;
            Location gps = lm.getLastKnownLocation(LocationManager.GPS_PROVIDER);
            Location net = lm.getLastKnownLocation(LocationManager.NETWORK_PROVIDER);
            Location best = null;
            // Compare boot-time stamps: getTime() is wall-clock and GPS sets it from satellites,
            // so with a wrong phone clock an old GPS fix could beat a fresh one.
            for (Location l : new Location[]{ownFix, gps, net}) {
                if (l != null && (best == null
                        || l.getElapsedRealtimeNanos() > best.getElapsedRealtimeNanos())) best = l;
            }
            return best;
        } catch (RuntimeException e) {
            return null;
        }
    }

    private static long fixAgeMs(Location l) {
        return (SystemClock.elapsedRealtimeNanos() - l.getElapsedRealtimeNanos()) / 1_000_000L;
    }

    public static int currentBatteryPercent(Context c) {
        Intent s = c.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (s == null) return 100;
        int level = s.getIntExtra(BatteryManager.EXTRA_LEVEL, 100);
        int scale = s.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
        return scale > 0 ? Math.round(level * 100f / scale) : 100;
    }

    public static boolean isCharging(Context c) {
        Intent s = c.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        return s != null && s.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
    }
}
