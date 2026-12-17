package org.choralbook.qr;

public interface QrScanCallback {
    void onResult(String payload);
}
