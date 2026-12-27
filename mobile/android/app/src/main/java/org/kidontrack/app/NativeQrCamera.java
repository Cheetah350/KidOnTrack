package org.kidontrack.app;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.app.AlertDialog;
import android.graphics.ImageFormat;
import android.graphics.Matrix;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Gravity;
import android.view.TextureView;
import android.view.WindowManager;
import android.widget.FrameLayout;
import java.util.List;
import java.util.function.Consumer;

/**
 * Short, foreground-only preview. The platform Camera compatibility API supplies
 * contiguous NV21 frames, including on legacy Android 8 devices. The camera and
 * the decoder share a single worker, with only one outstanding frame.
 */
@SuppressWarnings("deprecation")
final class NativeQrCamera implements TextureView.SurfaceTextureListener {
    private final Activity activity;
    private final TextureView preview;
    private final AlertDialog dialog;
    private final Consumer<String> result;
    private final HandlerThread thread = new HandlerThread("kot-camera");
    private final Handler worker;
    private final int rotation;
    private volatile boolean closed;
    private Camera camera; // worker only

    NativeQrCamera(Activity activity, Consumer<String> result) {
        this.activity = activity;
        this.result = result;
        rotation = activity.getWindowManager().getDefaultDisplay().getRotation() * 90;
        FrameLayout frame = new FrameLayout(activity);
        preview = new TextureView(activity);
        preview.setSurfaceTextureListener(this);
        preview.setContentDescription(activity.getString(R.string.qr_aim));
        android.util.DisplayMetrics metrics = activity.getResources().getDisplayMetrics();
        int side = Math.min(metrics.widthPixels * 3 / 4, metrics.heightPixels / 2);
        frame.addView(preview, new FrameLayout.LayoutParams(side, side, Gravity.CENTER));
        dialog = new AlertDialog.Builder(activity).setMessage(R.string.qr_aim).setView(frame)
                .setNegativeButton(android.R.string.cancel, null).create();
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.setOnDismissListener(ignored -> close());
        thread.start();
        worker = new Handler(thread.getLooper());
        dialog.show();
    }

    void close() {
        if (closed) return;
        closed = true;
        dialog.dismiss();
        worker.post(() -> {
            try {
                if (camera != null) camera.release();
            } finally {
                camera = null;
                thread.quitSafely();
            }
        });
    }

    private void finish(String payload) {
        activity.runOnUiThread(() -> {
            if (closed || !dialog.isShowing()) return;
            close();
            result.accept(payload);
        });
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture texture, int width, int height) {
        worker.post(() -> start(texture));
    }

    private void start(SurfaceTexture texture) {
        if (closed) return;
        try {
            Camera.CameraInfo info = new Camera.CameraInfo();
            for (int id = 0; id < Camera.getNumberOfCameras(); id++) {
                Camera.getCameraInfo(id, info);
                if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) {
                    if (activity.checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                        finish(null);
                        return;
                    }
                    camera = Camera.open(id);
                    break;
                }
            }
            if (camera == null || closed) { finish(null); return; }
            camera.setErrorCallback((code, source) -> finish(null));
            Camera.Parameters params = camera.getParameters();
            params.setPreviewFormat(ImageFormat.NV21);
            Camera.Size size = params.getSupportedPreviewSizes().stream()
                    .filter(s -> s.width <= 1920 && s.height <= 1920)
                    .max(java.util.Comparator.comparingInt(s -> Math.min(s.width, s.height))).orElseThrow(
                            () -> new IllegalStateException("Preview unavailable"));
            params.setPreviewSize(size.width, size.height);
            List<String> modes = params.getSupportedFocusModes();
            if (modes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            else if (modes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO);
            camera.setParameters(params);
            int angle = (info.orientation - rotation + 360) % 360;
            camera.setDisplayOrientation(angle);
            activity.runOnUiThread(() -> {
                if (closed) return;
                float side = Math.min(size.width, size.height);
                Matrix crop = new Matrix();
                crop.setScale((angle % 180 == 0 ? size.width : size.height) / side,
                        (angle % 180 == 0 ? size.height : size.width) / side,
                        preview.getWidth() / 2f, preview.getHeight() / 2f);
                preview.setTransform(crop);
            });
            camera.setPreviewTexture(texture);
            camera.startPreview();
            requestFrame(size, 0, Camera.Parameters.FOCUS_MODE_AUTO.equals(params.getFocusMode()));
        } catch (java.io.IOException | RuntimeException unavailable) {
            finish(null);
        }
    }

    private void requestFrame(Camera.Size size, int count, boolean focus) {
        if (closed) return;
        try {
            if (focus && count % 12 == 0) camera.autoFocus((success, source) -> {});
            camera.setOneShotPreviewCallback((frame, source) -> {
                if (closed) return;
                String decoded = NativeQrFrame.decode(frame, size.width, size.height);
                if (decoded != null) finish(decoded);
                else worker.postDelayed(() -> requestFrame(size, count + 1, focus), 110);
            });
        } catch (RuntimeException unavailable) {
            finish(null);
        }
    }

    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture texture, int width, int height) {}
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture texture) { close(); return true; }
    @Override public void onSurfaceTextureUpdated(SurfaceTexture texture) {}
}
