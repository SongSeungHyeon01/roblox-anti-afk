package io.github.antiafk;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.provider.Settings;
import android.util.TypedValue;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;

/** 처음 한 번 설정하는 화면. 평소에는 게임 위에 떠 있는 ON/OFF 버튼만 쓰면 된다. */
public class MainActivity extends Activity {

    private TextView status;
    private static final int[] MINUTES = {3, 5, 8};

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        SharedPreferences prefs = getSharedPreferences(TapService.PREFS, MODE_PRIVATE);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        root.setPadding(pad, pad, pad, pad);

        TextView title = text("잠수 방지", 26);
        title.setTextColor(Color.BLACK);
        root.addView(title);

        status = text("", 17);
        status.setPadding(0, dp(12), 0, dp(12));
        root.addView(status);

        Button open = new Button(this);
        open.setText("접근성 설정 열기");
        open.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        root.addView(open);

        root.addView(text(
                "\n처음 한 번만 설정\n"
                + "1. 위 버튼 → '설치된 앱'(또는 '다운로드한 앱') → '잠수 방지' → 사용 켜기\n"
                + "   · 회색으로 눌리지 않으면: 설정 → 애플리케이션 → 잠수 방지 → 오른쪽 위 ⋮ → '제한된 설정 허용' 후 다시 시도\n\n"
                + "사용법\n"
                + "2. 게임 화면에 동그란 OFF 버튼이 떠 있습니다.\n"
                + "3. 버튼을 끌어서 버튼이 하나도 없는 빈 곳(하늘·배경)에 둡니다.\n"
                + "   · 왼쪽 아래 이동 조작 영역, 점프 버튼, 메뉴 버튼 위는 피하세요.\n"
                + "4. 버튼을 한 번 누르면 초록색 ON. 몇 분마다 버튼 아래를 한 번 눌러 줍니다.\n"
                + "5. 다시 누르면 OFF.\n\n"
                + "ON인 동안에는 화면이 꺼지지 않습니다. 충전기를 연결해 두세요.\n\n"
                + "누르는 간격", 15));

        RadioGroup group = new RadioGroup(this);
        int saved = prefs.getInt(TapService.KEY_INTERVAL_MIN, TapService.DEFAULT_INTERVAL_MIN);
        for (int m : MINUTES) {
            RadioButton rb = new RadioButton(this);
            rb.setId(m);
            rb.setText(m + "분마다" + (m == TapService.DEFAULT_INTERVAL_MIN ? " (추천)" : ""));
            rb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
            group.addView(rb);
        }
        group.check(saved);
        group.setOnCheckedChangeListener((g, id) ->
                prefs.edit().putInt(TapService.KEY_INTERVAL_MIN, id).apply());
        root.addView(group);

        ScrollView scroll = new ScrollView(this);
        scroll.addView(root);
        setContentView(scroll);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (serviceEnabled()) {
            status.setText("✅ 준비 완료\n게임 화면에 떠 있는 버튼을 누르면 켜지고 꺼집니다.");
            status.setTextColor(0xFF2E7D32);
        } else {
            status.setText("❌ 아직 설정이 안 됐어요\n아래 '접근성 설정 열기'에서 '잠수 방지'를 켜 주세요.");
            status.setTextColor(0xFFC62828);
        }
    }

    private boolean serviceEnabled() {
        String enabled = Settings.Secure.getString(getContentResolver(),
                Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        if (enabled == null) return false;
        ComponentName me = new ComponentName(this, TapService.class);
        for (String s : enabled.split(":")) {
            ComponentName c = ComponentName.unflattenFromString(s);
            if (me.equals(c)) return true;
        }
        return false;
    }

    private TextView text(String s, int sp) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(0xFF333333);
        return t;
    }

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                getResources().getDisplayMetrics());
    }
}
