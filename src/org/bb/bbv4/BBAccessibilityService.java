package org.bb.bbv4;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.graphics.Rect;
import android.util.Log;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.List;

public class BBAccessibilityService extends AccessibilityService {

    private static final String TAG = "BBAccessibility";
    private static BBAccessibilityService instance;

    public static BBAccessibilityService getInstance() {
        return instance;
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        instance = this;
        Log.d(TAG, "BBAccessibilityService connected");
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // Intentionally empty - we pull screen state on demand from Python,
        // rather than reacting to every event, to keep this lightweight.
    }

    @Override
    public void onInterrupt() {
        Log.d(TAG, "BBAccessibilityService interrupted");
    }

    public static boolean isReady() {
        return instance != null;
    }

    /**
     * Returns a flat list of visible, meaningful nodes on screen as
     * "text|className|centerX|centerY|clickable" strings, one per node.
     * Python parses this - keeps the JNI boundary to simple strings.
     */
    public List<String> describeScreen() {
        List<String> results = new ArrayList<>();
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) {
            return results;
        }
        collectNodes(root, results);
        return results;
    }

    private void collectNodes(AccessibilityNodeInfo node, List<String> results) {
        if (node == null) return;

        CharSequence text = node.getText();
        CharSequence desc = node.getContentDescription();
        String label = null;
        if (text != null && text.length() > 0) {
            label = text.toString();
        } else if (desc != null && desc.length() > 0) {
            label = desc.toString();
        }

        if (label == null && node.isEditable()) {
            label = "(empty text box)";
        }

        if (label != null && node.isVisibleToUser()) {
            Rect bounds = new Rect();
            node.getBoundsInScreen(bounds);
            String className = node.getClassName() != null ? node.getClassName().toString() : "unknown";
            String safeLabel = label.replace("|", " ").replace("\n", " ").trim();
            results.add(safeLabel + "|" + className + "|" + bounds.centerX() + "|" + bounds.centerY() + "|" + node.isClickable());
        }

        for (int i = 0; i < node.getChildCount(); i++) {
            AccessibilityNodeInfo child = node.getChild(i);
            if (child != null) {
                collectNodes(child, results);
                child.recycle();
            }
        }
    }

    /**
     * Finds the first visible node whose text/description contains the
     * given query (case-insensitive) and taps its center point via a
     * gesture. Returns true if a match was found and tapped.
     */
    public boolean clickByText(String query) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;

        AccessibilityNodeInfo match = findNodeByText(root, query.toLowerCase());
        if (match == null) return false;

        Rect bounds = new Rect();
        match.getBoundsInScreen(bounds);
        int x = bounds.centerX();
        int y = bounds.centerY();

        return tap(x, y);
    }

    private AccessibilityNodeInfo findNodeByText(AccessibilityNodeInfo node, String queryLower) {
        if (node == null) return null;

        CharSequence text = node.getText();
        CharSequence desc = node.getContentDescription();
        String combined = ((text != null ? text.toString() : "") + " " +
                            (desc != null ? desc.toString() : "")).toLowerCase();

        if (combined.contains(queryLower) && node.isVisibleToUser()) {
            return node;
        }

        for (int i = 0; i < node.getChildCount(); i++) {
            AccessibilityNodeInfo child = node.getChild(i);
            if (child != null) {
                AccessibilityNodeInfo result = findNodeByText(child, queryLower);
                if (result != null) {
                    return result;
                }
                child.recycle();
            }
        }
        return null;
    }

    /** Taps a point that describeScreen() reported. */
    public boolean tapAt(int x, int y) {
        return tap(x, y);
    }

    /** Package name of the app in front. */
    public String currentApp() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        return root == null || root.getPackageName() == null ? "" : root.getPackageName().toString();
    }

    private boolean tap(int x, int y) {
        android.graphics.Path path = new android.graphics.Path();
        path.moveTo(x, y);

        android.accessibilityservice.GestureDescription.StrokeDescription stroke =
                new android.accessibilityservice.GestureDescription.StrokeDescription(path, 0, 50);

        android.accessibilityservice.GestureDescription gesture =
                new android.accessibilityservice.GestureDescription.Builder()
                        .addStroke(stroke)
                        .build();

        return dispatchGesture(gesture, null, null);
    }

    /** Types into the focused box. Never touches password fields. */
    public boolean typeText(String value) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        AccessibilityNodeInfo box = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (box == null || box.isPassword()) return false;
        android.os.Bundle args = new android.os.Bundle();
        args.putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, value);
        return box.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
    }

    /** Swipes up to scroll down, or down to scroll up. */
    public boolean scroll(boolean down) {
        android.util.DisplayMetrics size = getResources().getDisplayMetrics();
        float x = size.widthPixels / 2f;
        android.graphics.Path path = new android.graphics.Path();
        path.moveTo(x, size.heightPixels * (down ? 0.7f : 0.3f));
        path.lineTo(x, size.heightPixels * (down ? 0.3f : 0.7f));
        return dispatchGesture(new android.accessibilityservice.GestureDescription.Builder()
                .addStroke(new android.accessibilityservice.GestureDescription
                        .StrokeDescription(path, 0, 300))
                .build(), null, null);
    }

    /** Swipes the finger left, right, up or down. */
    public boolean swipe(String way) {
        android.util.DisplayMetrics size = getResources().getDisplayMetrics();
        float w = size.widthPixels, h = size.heightPixels;
        float x1 = w * 0.5f, y1 = h * 0.5f, x2 = x1, y2 = y1;
        if (way.equals("left")) { x1 = w * 0.85f; x2 = w * 0.15f; }
        else if (way.equals("right")) { x1 = w * 0.15f; x2 = w * 0.85f; }
        else if (way.equals("up")) { y1 = h * 0.7f; y2 = h * 0.3f; }
        else { y1 = h * 0.3f; y2 = h * 0.7f; }
        android.graphics.Path path = new android.graphics.Path();
        path.moveTo(x1, y1);
        path.lineTo(x2, y2);
        return dispatchGesture(new android.accessibilityservice.GestureDescription.Builder()
                .addStroke(new android.accessibilityservice.GestureDescription
                        .StrokeDescription(path, 0, 250))
                .build(), null, null);
    }

    /** Two quick taps in the middle: likes a video in TikTok and Instagram. */
    public boolean doubleTap() {
        android.util.DisplayMetrics size = getResources().getDisplayMetrics();
        android.graphics.Path path = new android.graphics.Path();
        path.moveTo(size.widthPixels * 0.5f, size.heightPixels * 0.45f);
        return dispatchGesture(new android.accessibilityservice.GestureDescription.Builder()
                .addStroke(new android.accessibilityservice.GestureDescription
                        .StrokeDescription(path, 0, 50))
                .addStroke(new android.accessibilityservice.GestureDescription
                        .StrokeDescription(path, 150, 50))
                .build(), null, null);
    }

    /** Taps a point given in thousandths of the full screen. */
    public boolean tapRelative(int x, int y) {
        android.util.DisplayMetrics size = new android.util.DisplayMetrics();
        ((android.view.WindowManager) getSystemService(WINDOW_SERVICE))
                .getDefaultDisplay().getRealMetrics(size);
        return tap(size.widthPixels * x / 1000, size.heightPixels * y / 1000);
    }

    private static volatile String captureState = "idle";

    public static String getCaptureState() {
        return captureState;
    }

    /** Saves a JPEG of the screen (Android 11+). Poll getCaptureState(). */
    public void captureScreen(final String path) {
        if (android.os.Build.VERSION.SDK_INT < 30) {
            captureState = "needs Android 11 or newer";
            return;
        }
        captureState = "busy";
        takeScreenshot(android.view.Display.DEFAULT_DISPLAY, getMainExecutor(),
                new TakeScreenshotCallback() {
            @Override
            public void onSuccess(ScreenshotResult shot) {
                try {
                    android.hardware.HardwareBuffer buffer = shot.getHardwareBuffer();
                    android.graphics.Bitmap image = android.graphics.Bitmap
                            .wrapHardwareBuffer(buffer, shot.getColorSpace())
                            .copy(android.graphics.Bitmap.Config.ARGB_8888, false);
                    buffer.close();
                    float scale = Math.min(1f, 1280f / Math.max(image.getWidth(), image.getHeight()));
                    image = android.graphics.Bitmap.createScaledBitmap(image,
                            Math.round(image.getWidth() * scale),
                            Math.round(image.getHeight() * scale), true);
                    java.io.FileOutputStream out = new java.io.FileOutputStream(path);
                    image.compress(android.graphics.Bitmap.CompressFormat.JPEG, 80, out);
                    out.close();
                    captureState = "ok";
                } catch (Exception e) {
                    captureState = e.toString();
                }
            }

            @Override
            public void onFailure(int code) {
                captureState = "error " + code;
            }
        });
    }
}
