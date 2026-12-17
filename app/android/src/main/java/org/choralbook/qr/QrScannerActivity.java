package org.choralbook.qr;

import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Bundle;
import android.util.Log;
import android.util.Size;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.TextView;

import androidx.activity.ComponentActivity;
import androidx.camera.core.CameraSelector;
import androidx.camera.core.ImageAnalysis;
import androidx.camera.core.ImageProxy;
import androidx.camera.core.Preview;
import androidx.camera.lifecycle.ProcessCameraProvider;
import androidx.camera.view.PreviewView;
import androidx.core.content.ContextCompat;

import com.google.common.util.concurrent.ListenableFuture;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.BarcodeFormat;
import com.google.zxing.DecodeHintType;
import com.google.zxing.MultiFormatReader;
import com.google.zxing.NotFoundException;
import com.google.zxing.Result;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.LuminanceSource;

import java.nio.ByteBuffer;
import java.util.Collections;
import java.util.EnumMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

public final class QrScannerActivity extends ComponentActivity {
    private static final String TAG = "ChoralBookQrScanner";
    private final AtomicBoolean completed = new AtomicBoolean(false);
    private ExecutorService analyzerExecutor;
    private ProcessCameraProvider cameraProvider;
    private PreviewView previewView;
    private MultiFormatReader reader;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        analyzerExecutor = Executors.newSingleThreadExecutor();
        reader = createReader();
        setContentView(createContentView());

        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
                != PackageManager.PERMISSION_GRANTED) {
            finishWithResult(null);
            return;
        }
        bindCamera();
    }

    private FrameLayout createContentView() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);

        previewView = new PreviewView(this);
        previewView.setScaleType(PreviewView.ScaleType.FILL_CENTER);
        root.addView(previewView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));

        TextView instruction = new TextView(this);
        instruction.setText("Pointez la caméra vers un QR Code");
        instruction.setTextColor(Color.WHITE);
        instruction.setTextSize(17);
        instruction.setGravity(Gravity.CENTER);
        instruction.setBackgroundColor(0x66000000);
        FrameLayout.LayoutParams instructionParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP
        );
        instructionParams.setMargins(24, 48, 24, 0);
        root.addView(instruction, instructionParams);

        Button cancel = new Button(this);
        cancel.setText("Annuler");
        cancel.setOnClickListener(view -> finishWithResult(null));
        FrameLayout.LayoutParams cancelParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL
        );
        cancelParams.setMargins(16, 0, 16, 32);
        root.addView(cancel, cancelParams);
        return root;
    }

    private void bindCamera() {
        ListenableFuture<ProcessCameraProvider> providerFuture =
                ProcessCameraProvider.getInstance(this);
        providerFuture.addListener(() -> {
            try {
                if (isFinishing() || isDestroyed()) {
                    return;
                }
                cameraProvider = providerFuture.get();
                Preview preview = new Preview.Builder().build();
                preview.setSurfaceProvider(previewView.getSurfaceProvider());

                ImageAnalysis analysis = new ImageAnalysis.Builder()
                        .setTargetResolution(new Size(640, 480))
                        .setBackpressureStrategy(
                                ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST
                        )
                        .build();
                analysis.setAnalyzer(analyzerExecutor, this::analyzeFrame);
                cameraProvider.unbindAll();
                cameraProvider.bindToLifecycle(
                        this, CameraSelector.DEFAULT_BACK_CAMERA, preview, analysis
                );
            } catch (Exception exception) {
                Log.e(TAG, "Unable to initialize CameraX.", exception);
                finishWithResult(null);
            }
        }, ContextCompat.getMainExecutor(this));
    }

    private static MultiFormatReader createReader() {
        MultiFormatReader result = new MultiFormatReader();
        Map<DecodeHintType, Object> hints =
                new EnumMap<>(DecodeHintType.class);
        hints.put(DecodeHintType.POSSIBLE_FORMATS,
                Collections.singletonList(BarcodeFormat.QR_CODE));
        hints.put(DecodeHintType.TRY_HARDER, Boolean.TRUE);
        result.setHints(hints);
        return result;
    }

    private void analyzeFrame(ImageProxy image) {
        try {
            if (completed.get() || image.getPlanes().length == 0) {
                return;
            }
            ImageProxy.PlaneProxy plane = image.getPlanes()[0];
            LuminanceSource source = new YPlaneLuminanceSource(
                    plane.getBuffer(),
                    image.getWidth(),
                    image.getHeight(),
                    plane.getRowStride(),
                    plane.getPixelStride()
            );
            Result result = reader.decodeWithState(
                    new BinaryBitmap(new HybridBinarizer(source))
            );
            if (result != null && result.getText() != null) {
                runOnUiThread(() -> finishWithResult(result.getText()));
            }
        } catch (NotFoundException ignored) {
            reader.reset();
        } catch (RuntimeException exception) {
            Log.w(TAG, "Unable to decode the current camera frame.", exception);
            reader.reset();
        } finally {
            image.close();
        }
    }

    private void finishWithResult(String payload) {
        if (!completed.compareAndSet(false, true)) {
            return;
        }
        if (cameraProvider != null) {
            cameraProvider.unbindAll();
        }
        QrScannerBridge.deliver(payload);
        finish();
    }

    @Override
    protected void onDestroy() {
        if (cameraProvider != null) {
            cameraProvider.unbindAll();
        }
        if (analyzerExecutor != null) {
            analyzerExecutor.shutdownNow();
        }
        super.onDestroy();
    }

    private static final class YPlaneLuminanceSource extends LuminanceSource {
        private final ByteBuffer buffer;
        private final int bufferOffset;
        private final int rowStride;
        private final int pixelStride;

        YPlaneLuminanceSource(
                ByteBuffer source,
                int width,
                int height,
                int rowStride,
                int pixelStride
        ) {
            super(width, height);
            this.buffer = source.duplicate();
            this.bufferOffset = this.buffer.position();
            this.rowStride = rowStride;
            this.pixelStride = pixelStride;
        }

        @Override
        public byte[] getRow(int y, byte[] row) {
            if (y < 0 || y >= getHeight()) {
                throw new IllegalArgumentException("Requested row is outside the image.");
            }
            byte[] result = row == null || row.length < getWidth()
                    ? new byte[getWidth()] : row;
            int offset = bufferOffset + y * rowStride;
            for (int x = 0; x < getWidth(); x++) {
                result[x] = buffer.get(offset + x * pixelStride);
            }
            return result;
        }

        @Override
        public byte[] getMatrix() {
            byte[] matrix = new byte[getWidth() * getHeight()];
            for (int y = 0; y < getHeight(); y++) {
                getRow(y, matrix, y * getWidth());
            }
            return matrix;
        }

        private void getRow(int y, byte[] destination, int destinationOffset) {
            int sourceOffset = bufferOffset + y * rowStride;
            for (int x = 0; x < getWidth(); x++) {
                destination[destinationOffset + x] =
                        buffer.get(sourceOffset + x * pixelStride);
            }
        }
    }
}
