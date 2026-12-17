package org.choralbook.qr;

import android.app.Activity;
import android.content.Intent;

public final class QrScannerBridge {
    private static volatile QrScanCallback callback;

    private QrScannerBridge() {}

    public static void launch(Activity activity, QrScanCallback resultCallback) {
        callback = resultCallback;
        activity.runOnUiThread(() -> {
            Intent intent = new Intent(activity, QrScannerActivity.class);
            activity.startActivity(intent);
        });
    }

    static void deliver(String payload) {
        QrScanCallback resultCallback = callback;
        callback = null;
        if (resultCallback != null) {
            resultCallback.onResult(payload);
        }
    }
}
