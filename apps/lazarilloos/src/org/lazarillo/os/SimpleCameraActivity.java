package org.lazarillo.os;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Matrix;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.SurfaceTexture;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.os.Bundle;
import android.os.Environment;
import android.util.Log;
import android.view.Gravity;
import android.view.Surface;
import android.view.TextureView;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.Collections;
import java.util.Date;
import java.util.Locale;

/**
 * Ultra-Simple 2-Button Camera & Lighted Pharmacy Magnifier:
 * - Zero modes, zero carousels, zero settings.
 * - Button 1: "HACER FOTO" (saves straight to Album)
 * - Button 2: "LUPA CON LUZ" (3x zoom + torch + freeze frame to read small print)
 */
public final class SimpleCameraActivity extends Activity {
    private static final String TAG = "LazarilloCamera";

    private TextureView textureView;
    private ImageView frozenView;
    private TextView statusLabel;
    private TextView btnAction1;
    private TextView btnAction2;

    private CameraDevice cameraDevice;
    private CameraCaptureSession captureSession;
    private CaptureRequest.Builder previewBuilder;
    private Rect sensorRect;
    private boolean magnifierMode = false;
    private boolean frameFrozen = false;
    private Bitmap frozenBitmap;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.band));
        Ui.applySafeInsets(root, 12, 10, 12);

        statusLabel = Ui.text(this, "📷 CÁMARA SENCILLA", 24, R.color.band_accent, Ui.WEIGHT_HEAVY);
        statusLabel.setGravity(Gravity.CENTER);
        root.addView(statusLabel);

        FrameLayout viewfinder = new FrameLayout(this);
        textureView = new TextureView(this);
        frozenView = new ImageView(this);
        frozenView.setScaleType(ImageView.ScaleType.FIT_CENTER);
        frozenView.setVisibility( android.view.View.GONE);
        viewfinder.addView(textureView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        viewfinder.addView(frozenView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        vlp.topMargin = Ui.dp(this, 10);
        vlp.bottomMargin = Ui.dp(this, 10);
        root.addView(viewfinder, vlp);

        btnAction1 = Ui.text(this, "📸  HACER FOTO", 25, R.color.on_green, Ui.WEIGHT_HEAVY);
        btnAction1.setGravity(Gravity.CENTER);
        btnAction1.setMinHeight(Ui.dp(this, 84));
        Ui.styleColoredCard(btnAction1, R.color.call_green, R.color.band_ok, 22f, this::onPrimaryButton);
        root.addView(btnAction1, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        btnAction2 = Ui.text(this, "🔍  LUPA CON LUZ", 21, R.color.amber_ink, Ui.WEIGHT_HEAVY);
        btnAction2.setGravity(Gravity.CENTER);
        btnAction2.setMinHeight(Ui.dp(this, 74));
        Ui.styleColoredCard(btnAction2, R.color.amber_bg, R.color.amber, 20f, this::onSecondaryButton);
        LinearLayout.LayoutParams b2lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        b2lp.topMargin = Ui.dp(this, 10);
        b2lp.bottomMargin = Ui.dp(this, 10);
        root.addView(btnAction2, b2lp);

        root.addView(Ui.buildHomeButton(this), new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        setContentView(root);

        textureView.setSurfaceTextureListener(new TextureView.SurfaceTextureListener() {
            @Override
            public void onSurfaceTextureAvailable(SurfaceTexture surface, int width, int height) {
                configureTransform(width, height);
                openRearCamera();
            }
            @Override
            public void onSurfaceTextureSizeChanged(SurfaceTexture surface, int width, int height) {
                configureTransform(width, height);
            }
            @Override
            public boolean onSurfaceTextureDestroyed(SurfaceTexture surface) {
                closeCamera();
                return true;
            }
            @Override
            public void onSurfaceTextureUpdated(SurfaceTexture surface) {}
        });
    }

    /** Center-crops the 4:3 (960x1280 portrait) camera stream so text/faces never look stretched. */
    private void configureTransform(int viewWidth, int viewHeight) {
        if (textureView == null || viewWidth <= 0 || viewHeight <= 0) return;
        float previewW = 960f;
        float previewH = 1280f;
        float viewRatio = (float) viewWidth / (float) viewHeight;
        float previewRatio = previewW / previewH;
        float scaleX = 1f;
        float scaleY = 1f;
        if (viewRatio > previewRatio) {
            scaleY = viewRatio / previewRatio;
        } else {
            scaleX = previewRatio / viewRatio;
        }
        Matrix matrix = new Matrix();
        matrix.setScale(scaleX, scaleY, viewWidth / 2f, viewHeight / 2f);
        textureView.setTransform(matrix);
    }

    @Override
    protected void onPause() {
        closeCamera();
        super.onPause();
    }

    private void onPrimaryButton() {
        if (!magnifierMode) {
            // Take & save photo immediately from viewfinder bitmap (fast, zero shutter lag!)
            Bitmap bmp = textureView.getBitmap();
            if (bmp == null) return;
            File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DCIM), "Camera");
            if (!dir.exists() && !dir.mkdirs()) {
                dir = getExternalFilesDir("family_photos");
            }
            String name = "LAZARILLO_" + new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(new Date()) + ".jpg";
            File out = new File(dir, name);
            try (FileOutputStream fos = new FileOutputStream(out)) {
                bmp.compress(Bitmap.CompressFormat.JPEG, 92, fos);
                statusLabel.setText("✅ ¡FOTO GUARDADA EN TU ÁLBUM!");
                VoiceSpeaker.speak(this, "Foto guardada.");
            } catch (IOException e) {
                Log.w(TAG, "Photo save failed", e);
                // Antes el fallo solo iba al log: la persona veía el mismo
                // aspecto que una foto guardada. Ahora se le dice en pantalla
                // y en voz alta, sin prometer que se puede recuperar.
                statusLabel.setText("No se pudo guardar la foto. Avisa a tu familia.");
                VoiceSpeaker.speak(this, "No se pudo guardar la foto. Avisa a tu familia.");
            }
        } else if (!frameFrozen) {
            // Freeze frame so shaking hands can read quietly on the table
            frozenBitmap = textureView.getBitmap();
            if (frozenBitmap != null) {
                frameFrozen = true;
                frozenView.setImageBitmap(frozenBitmap);
                frozenView.setVisibility(android.view.View.VISIBLE);
                statusLabel.setText("🔍 IMAGEN FIJA · LÉELA TRANQUILO");
                btnAction1.setText("🔄  VOLVER A ENFOCAR");
                btnAction2.setText("📷  VOLVER A CÁMARA NORMAL");
            }
        } else {
            frameFrozen = false;
            frozenView.setVisibility(android.view.View.GONE);
            statusLabel.setText("🔍 LUPA 3X CON LUZ ACTIVADA");
            btnAction1.setText("❄️  FIJAR IMAGEN PARA LEER");
        }
    }

    private void onSecondaryButton() {
        if (!magnifierMode) {
            magnifierMode = true;
            frameFrozen = false;
            frozenView.setVisibility(android.view.View.GONE);
            statusLabel.setText("🔍 LUPA 3X CON LUZ ACTIVADA");
            btnAction1.setText("❄️  FIJAR IMAGEN PARA LEER");
            btnAction2.setText("📷  VOLVER A CÁMARA NORMAL");
            applyZoomAndTorch(true);
        } else {
            magnifierMode = false;
            frameFrozen = false;
            frozenView.setVisibility(android.view.View.GONE);
            statusLabel.setText("📷 CÁMARA SENCILLA");
            btnAction1.setText("📸  HACER FOTO");
            btnAction2.setText("🔍  LUPA CON LUZ");
            applyZoomAndTorch(false);
        }
    }

    @SuppressLint("MissingPermission")
    private void openRearCamera() {
        try {
            CameraManager cm = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            if (cm == null) {
                cameraUnavailable();
                return;
            }
            String rearId = null;
            for (String id : cm.getCameraIdList()) {
                CameraCharacteristics cc = cm.getCameraCharacteristics(id);
                Integer facing = cc.get(CameraCharacteristics.LENS_FACING);
                if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK) {
                    rearId = id;
                    sensorRect = cc.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE);
                    break;
                }
            }
            if (rearId == null) {
                cameraUnavailable();
                return;
            }
            cm.openCamera(rearId, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice camera) {
                    cameraDevice = camera;
                    startPreview();
                }
                @Override
                public void onDisconnected(CameraDevice camera) {
                    camera.close();
                    cameraDevice = null;
                }
                @Override
                public void onError(CameraDevice camera, int error) {
                    camera.close();
                    cameraDevice = null;
                    cameraUnavailable();
                }
            }, null);
        } catch (CameraAccessException | RuntimeException e) {
            Log.w(TAG, "Camera open error", e);
            cameraUnavailable();
        }
    }

    /** Sin cámara o sin permiso: se dice en pantalla y en voz, no se deja una pantalla negra. */
    private void cameraUnavailable() {
        if (statusLabel != null) {
            statusLabel.setText("No se pudo abrir la cámara. Avisa a tu familia.");
        }
        VoiceSpeaker.speak(this, "No se pudo abrir la cámara. Avisa a tu familia.");
    }

    @SuppressWarnings("deprecation")
    private void startPreview() {
        if (cameraDevice == null || !textureView.isAvailable()) return;
        try {
            SurfaceTexture st = textureView.getSurfaceTexture();
            if (st == null) return;
            st.setDefaultBufferSize(1280, 960);
            Surface surface = new Surface(st);
            previewBuilder = cameraDevice.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
            previewBuilder.addTarget(surface);
            previewBuilder.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE);

            cameraDevice.createCaptureSession(Collections.singletonList(surface),
                    new CameraCaptureSession.StateCallback() {
                        @Override
                        public void onConfigured(CameraCaptureSession session) {
                            captureSession = session;
                            applyZoomAndTorch(magnifierMode);
                        }
                        @Override
                        public void onConfigureFailed(CameraCaptureSession session) {}
                    }, null);
        } catch (CameraAccessException | RuntimeException e) {
            Log.w(TAG, "Preview error", e);
        }
    }

    private void applyZoomAndTorch(boolean magnify) {
        if (captureSession == null || previewBuilder == null) return;
        try {
            previewBuilder.set(CaptureRequest.FLASH_MODE,
                    magnify ? CaptureRequest.FLASH_MODE_TORCH : CaptureRequest.FLASH_MODE_OFF);
            if (sensorRect != null) {
                if (magnify) {
                    int w = sensorRect.width() / 3;
                    int h = sensorRect.height() / 3;
                    int left = (sensorRect.width() - w) / 2;
                    int top = (sensorRect.height() - h) / 2;
                    previewBuilder.set(CaptureRequest.SCALER_CROP_REGION, new Rect(left, top, left + w, top + h));
                } else {
                    previewBuilder.set(CaptureRequest.SCALER_CROP_REGION, sensorRect);
                }
            }
            captureSession.setRepeatingRequest(previewBuilder.build(), null, null);
        } catch (CameraAccessException | RuntimeException e) {
            Log.w(TAG, "Torch/Zoom update failed", e);
        }
    }

    private void closeCamera() {
        try {
            if (captureSession != null) {
                captureSession.close();
                captureSession = null;
            }
            if (cameraDevice != null) {
                cameraDevice.close();
                cameraDevice = null;
            }
        } catch (RuntimeException ignored) {}
    }

    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        return Ui.blockVolumeKeys(this, event) || super.dispatchKeyEvent(event);
    }
}
