package org.bb.bbv4;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Glass bubble over other apps. Its microphone service keeps wake listening alive. */
public class BubbleService extends Service {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static BubbleService instance;
    private static String last = "Listening. Say BB";

    private WindowManager manager;
    private WindowManager.LayoutParams params;
    private LinearLayout bubble;
    private TextView text;
    private final Runnable shrink = new Runnable() {
        public void run() { if (text != null) text.setVisibility(View.GONE); }
    };

    public static void show(final String message) {
        MAIN.post(new Runnable() {
            public void run() {
                last = message;
                if (instance != null) instance.update();
            }
        });
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    private void update() {
        if (text == null) return;
        text.setText(last);
        text.setVisibility(View.VISIBLE);
        MAIN.removeCallbacks(shrink);
        MAIN.postDelayed(shrink, 7000);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        NotificationChannel channel = new NotificationChannel(
                "bb_listen", "BB listening", NotificationManager.IMPORTANCE_LOW);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
        startForeground(77, new Notification.Builder(this, "bb_listen")
                .setContentTitle("BB is listening")
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .build());
        if (!Settings.canDrawOverlays(this)) return;

        bubble = new LinearLayout(this);
        bubble.setGravity(Gravity.CENTER_VERTICAL);
        bubble.setPadding(dp(8), dp(8), dp(8), dp(8));
        GradientDrawable glass = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[] {Color.argb(215, 70, 70, 82), Color.argb(190, 24, 24, 30)});
        glass.setCornerRadius(dp(24));
        glass.setStroke(dp(1), Color.argb(110, 255, 255, 255));
        bubble.setBackground(glass);

        TextView orb = new TextView(this);
        orb.setText("BB");
        orb.setTextColor(Color.WHITE);
        orb.setTextSize(13);
        orb.setGravity(Gravity.CENTER);
        GradientDrawable dot = new GradientDrawable();
        dot.setShape(GradientDrawable.OVAL);
        dot.setColor(Color.rgb(217, 119, 87));
        orb.setBackground(dot);
        bubble.addView(orb, dp(32), dp(32));

        text = new TextView(this);
        text.setTextColor(Color.WHITE);
        text.setTextSize(12);
        text.setMaxWidth(dp(220));
        text.setMaxLines(4);
        text.setPadding(dp(8), 0, dp(4), 0);
        bubble.addView(text);

        params = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.TOP | Gravity.START;
        params.x = dp(8);
        params.y = dp(90);

        bubble.setOnTouchListener(new View.OnTouchListener() {
            private float downX, downY;
            private int startX, startY;

            public boolean onTouch(View v, MotionEvent e) {
                if (e.getAction() == MotionEvent.ACTION_DOWN) {
                    downX = e.getRawX(); downY = e.getRawY();
                    startX = params.x; startY = params.y;
                } else if (e.getAction() == MotionEvent.ACTION_MOVE) {
                    params.x = startX + (int) (e.getRawX() - downX);
                    params.y = startY + (int) (e.getRawY() - downY);
                    manager.updateViewLayout(bubble, params);
                } else if (e.getAction() == MotionEvent.ACTION_UP
                        && Math.abs(e.getRawX() - downX) + Math.abs(e.getRawY() - downY) < dp(10)) {
                    Intent open = getPackageManager().getLaunchIntentForPackage(getPackageName());
                    open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(open);
                }
                return true;
            }
        });
        manager = (WindowManager) getSystemService(WINDOW_SERVICE);
        manager.addView(bubble, params);
        instance = this;
        update();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        instance = null;
        MAIN.removeCallbacks(shrink);
        if (bubble != null && manager != null) manager.removeView(bubble);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
