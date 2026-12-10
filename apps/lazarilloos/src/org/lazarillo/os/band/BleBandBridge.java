package org.lazarillo.os.band;

import android.annotation.SuppressLint;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanResult;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

import java.util.UUID;

/**
 * Real BLE link to the bracelet (mejora 4). NO PROBADO: there is no bracelet
 * hardware yet, so this class is compile-checked only, nothing in the app
 * starts it by default, and the frame format in BleFrames is DISEÑO until it
 * meets the real firmware.
 *
 * What it does deliberately NOT do: scan without the runtime permission,
 * keep scanning forever (SCAN_TIMEOUT_MS stops a fruitless scan loudly), or
 * emit anything the bracelet did not send (malformed frames go to
 * onBridgeError; falls stay NOT_INFERRED unless the frame asserts them).
 */
public final class BleBandBridge implements BandBridge {

    /** GATT ids of the bracelet firmware (DISEÑO: fixed when the hardware exists). */
    public static final UUID SERVICE_UUID = UUID.fromString("6b0c0001-3f2a-4f3e-9b1a-7f2a4f3e9b1a");
    public static final UUID EVENT_CHAR_UUID = UUID.fromString("6b0c0002-3f2a-4f3e-9b1a-7f2a4f3e9b1a");
    private static final UUID CCC_DESCRIPTOR = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");

    /** A scan that finds nothing fails loudly after this, instead of hunting forever. */
    public static final long SCAN_TIMEOUT_MS = 30_000;

    /** Advertised name prefix of the bracelet (DISEÑO). */
    public static final String NAME_PREFIX = "LZL-BAND";

    private final Context app;
    /** MAC configurada (band_mac); null/vacía = buscar por nombre anunciado. */
    private final String mac;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private volatile Listener listener;
    private volatile boolean running;
    private BluetoothLeScanner scanner;
    private BluetoothGatt gatt;

    public BleBandBridge(Context c) {
        this(c, null);
    }

    public BleBandBridge(Context c, String mac) {
        this.app = c.getApplicationContext();
        this.mac = mac == null || mac.trim().isEmpty() ? null : mac.trim();
    }

    @Override public boolean isRunning() {
        return running;
    }

    @SuppressLint("MissingPermission")
    @Override public synchronized void start(Listener l) {
        if (running) return;
        listener = l;
        if (!hasBlePermission()) {
            error("falta el permiso Bluetooth del sistema (BLUETOOTH_SCAN/CONNECT)");
            return;
        }
        BluetoothManager bm = (BluetoothManager) app.getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bm == null ? null : bm.getAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            error("el Bluetooth del móvil está apagado");
            return;
        }
        scanner = adapter.getBluetoothLeScanner();
        if (scanner == null) {
            error("este móvil no puede buscar pulseras BLE");
            return;
        }
        running = true;
        handler.postDelayed(this::scanTimeout, SCAN_TIMEOUT_MS);
        scanner.startScan(scanCallback);
    }

    @SuppressLint("MissingPermission")
    @Override public synchronized void stop() {
        running = false;
        handler.removeCallbacksAndMessages(null);
        if (scanner != null) {
            try { scanner.stopScan(scanCallback); } catch (Exception ignored) {}
        }
        if (gatt != null) {
            try { gatt.disconnect(); gatt.close(); } catch (Exception ignored) {}
            gatt = null;
        }
        listener = null;
    }

    private boolean hasBlePermission() {
        if (Build.VERSION.SDK_INT < 31) return true;
        return app.checkSelfPermission(android.Manifest.permission.BLUETOOTH_SCAN)
                == PackageManager.PERMISSION_GRANTED
                && app.checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void error(String reason) {
        Listener l = listener;
        if (l != null) l.onBridgeError("puente BLE: " + reason);
    }

    private void scanTimeout() {
        if (!running) return;
        error("no se encontró la pulsera en " + (SCAN_TIMEOUT_MS / 1000) + " s");
        stop();
    }

    private final ScanCallback scanCallback = new ScanCallback() {
        @SuppressLint("MissingPermission")
        @Override public void onScanResult(int callbackType, ScanResult result) {
            if (!running || gatt != null) return;
            BluetoothDevice device = result.getDevice();
            if (mac != null) {
                // MAC del aprovisionamiento: no se conecta a otra pulsera
                // aunque anuncie el mismo prefijo.
                String address;
                try { address = device.getAddress(); } catch (SecurityException e) { return; }
                if (!mac.equalsIgnoreCase(address)) return;
            } else {
                String name;
                try { name = device.getName(); } catch (SecurityException e) { return; }
                if (name == null || !name.startsWith(NAME_PREFIX)) return;
            }
            handler.removeCallbacksAndMessages(null);
            gatt = device.connectGatt(app, false, gattCallback);
        }

        @Override public void onScanFailed(int errorCode) {
            error("la búsqueda BLE falló (código " + errorCode + ")");
            stop();
        }
    };

    private final BluetoothGattCallback gattCallback = new BluetoothGattCallback() {
        @SuppressLint("MissingPermission")
        @Override public void onConnectionStateChange(BluetoothGatt g, int status, int newState) {
            if (status != BluetoothGatt.GATT_SUCCESS) {
                error("la conexión con la pulsera falló (estado " + status + ")");
                stop();
                return;
            }
            if (newState == BluetoothGatt.STATE_CONNECTED) {
                g.discoverServices();
            } else if (newState == BluetoothGatt.STATE_DISCONNECTED) {
                error("la pulsera se desconectó");
                stop();
            }
        }

        @SuppressLint("MissingPermission")
        @Override public void onServicesDiscovered(BluetoothGatt g, int status) {
            BluetoothGattService svc = g.getService(SERVICE_UUID);
            BluetoothGattCharacteristic ch = svc == null ? null : svc.getCharacteristic(EVENT_CHAR_UUID);
            if (ch == null) {
                error("la pulsera no ofrece la característica de eventos esperada");
                stop();
                return;
            }
            g.setCharacteristicNotification(ch, true);
            BluetoothGattDescriptor d = ch.getDescriptor(CCC_DESCRIPTOR);
            if (d != null) {
                d.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
                g.writeDescriptor(d);
            }
        }

        @Override public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic ch) {
            byte[] value = ch.getValue();
            try {
                BandEvent event = BleFrames.parse(value);
                Listener l = listener;
                if (l != null && running) l.onBandEvent(event);
            } catch (BleFrames.ParseException e) {
                error("trama de la pulsera no válida: " + e.getMessage());
            }
        }
    };
}
