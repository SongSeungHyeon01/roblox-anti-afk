package io.github.antiafk;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ViewConfiguration;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.widget.TextView;

/**
 * 화면에 떠 있는 ON/OFF 버튼 하나로 동작하는 잠수 방지 서비스.
 *  - 버튼을 짧게 누르면 켜고 끈다.
 *  - 버튼을 끌면 위치를 옮긴다.
 *  - 켜져 있으면 정해 둔 간격마다 "버튼 바로 아래 위치"를 한 번 눌러 준다.
 *    (누르는 순간에만 버튼이 터치를 통과시키도록 바꿔서, 탭이 게임 화면에 들어가게 한다)
 */
public class TapService extends AccessibilityService {

    static final String TAG = "AntiAfk";
    static final String PREFS = "anti_afk";
    static final String KEY_INTERVAL_MIN = "interval_min";
    static final int DEFAULT_INTERVAL_MIN = 5;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private WindowManager wm;
    private TextView button;
    private WindowManager.LayoutParams lp;
    private SharedPreferences prefs;

    private boolean on = false;
    private long nextTapAt = 0;

    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            if (!on || button == null) return;
            long now = SystemClock.elapsedRealtime();
            if (now >= nextTapAt) {
                performTap();
                nextTapAt = now + intervalMs();
            }
            long left = Math.max(0, (nextTapAt - now) / 1000);
            button.setText(String.format("ON\n%d:%02d", left / 60, left % 60));
            handler.postDelayed(this, 1000);
        }
    };

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        createButton();
        Log.i(TAG, "service connected, button shown");
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) { /* 화면 내용은 쓰지 않음 */ }

    @Override
    public void onInterrupt() { }

    @Override
    public void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        if (button != null && wm != null) {
            try { wm.removeView(button); } catch (Exception ignored) { }
        }
        button = null;
        super.onDestroy();
    }

    /** 화면을 돌렸을 때(세로↔가로) 버튼이 화면 밖으로 나가지 않게 안쪽으로 당긴다 */
    @Override
    public void onConfigurationChanged(android.content.res.Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        if (button == null) return;
        handler.postDelayed(() -> {
            if (button == null) return;
            DisplayMetrics dm = getResources().getDisplayMetrics();
            int size = lp.width;
            lp.x = clamp(lp.x, 0, dm.widthPixels - size);
            lp.y = clamp(lp.y, 0, dm.heightPixels - size);
            wm.updateViewLayout(button, lp);
        }, 300);
    }

    private long intervalMs() {
        return prefs.getInt(KEY_INTERVAL_MIN, DEFAULT_INTERVAL_MIN) * 60_000L;
    }

    private int dp(float v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                getResources().getDisplayMetrics());
    }

    private void createButton() {
        int size = dp(68);
        DisplayMetrics dm = getResources().getDisplayMetrics();

        button = new TextView(this);
        button.setGravity(Gravity.CENTER);
        button.setTextColor(Color.WHITE);
        button.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        button.setIncludeFontPadding(false);

        lp = new WindowManager.LayoutParams(size, size,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.TOP | Gravity.START;
        lp.x = clamp(prefs.getInt("x", dm.widthPixels - size - dp(24)), 0, dm.widthPixels - size);
        lp.y = clamp(prefs.getInt("y", dp(120)), 0, dm.heightPixels - size);

        styleOff();
        button.setOnTouchListener(new DragOrTap());
        wm.addView(button, lp);
    }

    private static int clamp(int v, int lo, int hi) {
        return Math.max(lo, Math.min(hi, v));
    }

    private void style(int color, String text) {
        GradientDrawable bg = new GradientDrawable();
        bg.setShape(GradientDrawable.OVAL);
        bg.setColor(color);
        bg.setStroke(dp(3), Color.WHITE);
        button.setBackground(bg);
        button.setText(text);
    }

    private void styleOff() { style(0xCC555555, "OFF"); }

    private void styleOn() { style(0xDD2E9E44, "ON"); }

    private void toggle() {
        on = !on;
        handler.removeCallbacks(tick);
        if (on) {
            styleOn();
            lp.flags |= WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON;   // 켜져 있는 동안 화면 꺼짐 방지
            nextTapAt = SystemClock.elapsedRealtime() + 2000;              // 켜자마자 2초 뒤 한 번 눌러서 확인
            handler.post(tick);
        } else {
            styleOff();
            lp.flags &= ~WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON;
        }
        wm.updateViewLayout(button, lp);
        Log.i(TAG, on ? "ON" : "OFF");
    }

    private void performTap() {
        if (button == null) return;
        int[] loc = new int[2];
        button.getLocationOnScreen(loc);
        final float cx = loc[0] + button.getWidth() / 2f;
        final float cy = loc[1] + button.getHeight() / 2f;

        // 잠깐 버튼이 터치를 통과시키게 해서 탭이 아래 게임 화면으로 가게 한다
        lp.flags |= WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
        button.setAlpha(0.35f);
        wm.updateViewLayout(button, lp);

        handler.postDelayed(() -> {
            Path path = new Path();
            path.moveTo(cx, cy);
            GestureDescription gesture = new GestureDescription.Builder()
                    .addStroke(new GestureDescription.StrokeDescription(path, 0, 60))
                    .build();
            boolean sent = dispatchGesture(gesture, new GestureResultCallback() {
                @Override
                public void onCompleted(GestureDescription g) {
                    Log.i(TAG, "tap at " + (int) cx + "," + (int) cy);
                    handler.postDelayed(TapService.this::restoreTouch, 150);
                }

                @Override
                public void onCancelled(GestureDescription g) {
                    Log.w(TAG, "tap cancelled");
                    restoreTouch();
                }
            }, null);
            if (!sent) {
                Log.w(TAG, "dispatchGesture refused");
                restoreTouch();
            }
        }, 150);
    }

    private void restoreTouch() {
        if (button == null) return;
        lp.flags &= ~WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
        button.setAlpha(1f);
        wm.updateViewLayout(button, lp);
    }

    /** 짧게 누르면 켜기/끄기, 끌면 위치 이동 */
    private class DragOrTap implements android.view.View.OnTouchListener {
        private final int slop = ViewConfiguration.get(TapService.this).getScaledTouchSlop();
        private float downX, downY;
        private int startX, startY;
        private boolean dragging;

        @Override
        public boolean onTouch(android.view.View v, MotionEvent e) {
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    downX = e.getRawX();
                    downY = e.getRawY();
                    startX = lp.x;
                    startY = lp.y;
                    dragging = false;
                    return true;
                case MotionEvent.ACTION_MOVE:
                    float dx = e.getRawX() - downX, dy = e.getRawY() - downY;
                    if (!dragging && Math.hypot(dx, dy) > slop) dragging = true;
                    if (dragging) {
                        DisplayMetrics dm = getResources().getDisplayMetrics();
                        lp.x = clamp(startX + (int) dx, 0, dm.widthPixels - v.getWidth());
                        lp.y = clamp(startY + (int) dy, 0, dm.heightPixels - v.getHeight());
                        wm.updateViewLayout(v, lp);
                    }
                    return true;
                case MotionEvent.ACTION_UP:
                    if (dragging) {
                        prefs.edit().putInt("x", lp.x).putInt("y", lp.y).apply();
                    } else {
                        toggle();
                    }
                    return true;
                default:
                    return false;
            }
        }
    }
}
