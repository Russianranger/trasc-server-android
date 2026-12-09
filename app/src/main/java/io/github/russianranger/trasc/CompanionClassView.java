package io.github.russianranger.trasc;

import android.content.Context;
import android.util.TypedValue;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.File;
import java.util.Locale;

/** Cosmetic icon selection belongs to the current Custom character, never to the server record. */
final class CompanionClassView extends FrameLayout {
    private final CompanionOptions options;
    private final CompanionChrome skin;
    private final String profile;
    private final boolean custom;
    private final LinearLayout card;
    private final TextView hero, subtitle, choose;
    private final CompanionEmblem emblem;
    private String character = "", preference;
    private int reported, override, level;
    private View picker;

    CompanionClassView(Context context, CompanionGame game, CompanionOptions options, File work, CompanionChrome skin) {
        super(context);
        this.options = options;
        this.profile = game.profile;
        custom = "custom".equals(game.family);
        this.skin = skin;
        card = column();
        addView(card, new LayoutParams(-1, -1));
        hero = label(26);
        card.addView(hero, new LinearLayout.LayoutParams(-1, skin.dp(42)));
        emblem = new CompanionEmblem(context, skin.dark);
        if (work != null) emblem.setProfileWork(work);
        card.addView(emblem, new LinearLayout.LayoutParams(-1, 0, 1));
        LinearLayout footer = new LinearLayout(context);
        subtitle = label(20);
        subtitle.setTextColor(skin.accent);
        footer.addView(subtitle, new LinearLayout.LayoutParams(0, -1, 1));
        choose = skin.key("Choose icon", "Choose class icon", false);
        choose.setOnClickListener(v -> openPicker());
        footer.addView(choose, new LinearLayout.LayoutParams(skin.dp(112), -1));
        card.addView(footer, new LinearLayout.LayoutParams(-1, skin.dp(45)));
        update(null);
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(getContext());
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private TextView label(int size) {
        TextView t = skin.label("", size, true);
        t.setSingleLine(true);
        t.setAutoSizeTextTypeUniformWithConfiguration(10, size, 1, TypedValue.COMPLEX_UNIT_DIP);
        t.setPadding(skin.dp(6), 0, skin.dp(6), 0);
        return t;
    }

    void update(JSONObject data) {
        if (data != null && !profile.equals(data.optString("profile", profile))) data = null;
        String name = data == null ? "" : data.optString("character", "");
        if (!name.matches("[a-zA-Z][a-zA-Z0-9_]{0,63}")) name = "";
        if (!name.equals(character)) {
            closePicker();
            character = name;
            preference = custom && !name.isEmpty() ?
                    "classIcon." + name.toLowerCase(Locale.ROOT) : null;
            String saved = preference == null ? "" : options.read(preference, "");
            override = saved.matches("[1-9]|1[0-6]") ? Integer.parseInt(saved) : 0;
        }
        reported = name.isEmpty() ? 0 : data.optInt("class_id", 0);
        if (reported < 1 || reported > 16) reported = 0;
        level = name.isEmpty() ? 0 : data.optInt("level", 0);
        render();
    }

    private void render() {
        int id = override != 0 ? override : reported;
        hero.setText(character.isEmpty() ? "Waiting for character" : character);
        String title = CompanionEmblem.className(id);
        subtitle.setText(id == 0 ? (character.isEmpty() ? "Enter the world to see your class." : "Waiting for class") :
                (level > 0 ? "Level " + level + "   ·   " : "") + title);
        emblem.setClassId(id);
        emblem.setContentDescription(id == 0 ? "No class selected" : title + " class icon");
        choose.setVisibility(preference == null ? GONE : VISIBLE);
    }

    private void select(int id) {
        if (preference == null || picker == null) return;
        String key = options.prefix + preference;
        if (id == 0) options.store.edit().remove(key).apply();
        else options.store.edit().putString(key, Integer.toString(id)).apply();
        override = id;
        closePicker();
        render();
    }

    private void closePicker() {
        if (picker == null) return;
        removeView(picker);
        picker = null;
        card.setVisibility(VISIBLE);
    }

    // Keep the choice inside the touch-only presentation. An Android dialog here
    // could take keyboard and controller focus away from the main game window.
    private void openPicker() {
        if (preference == null || picker != null) return;
        LinearLayout panel = column();
        LinearLayout title = new LinearLayout(getContext());
        TextView header = label(18);
        header.setText("Icon for " + character);
        title.addView(header, new LinearLayout.LayoutParams(0, -1, 1));
        TextView close = skin.key("Cancel", "Cancel class icon selection", false);
        close.setOnClickListener(v -> closePicker());
        title.addView(close, new LinearLayout.LayoutParams(skin.dp(78), -1));
        panel.addView(title, new LinearLayout.LayoutParams(-1, skin.dp(42)));

        ScrollView scroll = new ScrollView(getContext());
        LinearLayout grid = column();
        int gap = skin.dp(3);
        for (int row = 0; row < 4; row++) {
            LinearLayout line = new LinearLayout(getContext());
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, skin.dp(48));
            lp.topMargin = gap;
            grid.addView(line, lp);
            for (int col = 0; col < 4; col++) {
                int id = row * 4 + col + 1;
                String name = CompanionEmblem.className(id);
                TextView item = skin.key(name, "Select " + name + " icon", false);
                item.setSelected(id == override);
                item.setOnClickListener(v -> select(id));
                LinearLayout.LayoutParams cell = new LinearLayout.LayoutParams(0, -1, 1);
                if (col > 0) cell.leftMargin = gap;
                line.addView(item, cell);
            }
        }
        String server = reported == 0 ? "Use server class" : "Use server class · " + CompanionEmblem.className(reported);
        TextView reset = skin.key(server, "Use server class", false);
        reset.setOnClickListener(v -> select(0));
        reset.setSelected(override == 0);
        LinearLayout.LayoutParams full = new LinearLayout.LayoutParams(-1, skin.dp(46));
        full.topMargin = gap;
        grid.addView(reset, full);
        TextView note = skin.label("Only the displayed icon changes. Your character keeps all classes.", 13, false);
        note.setPadding(gap, skin.dp(6), gap, skin.dp(6));
        grid.addView(note);
        scroll.addView(grid);
        panel.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        picker = panel;
        card.setVisibility(GONE);
        addView(panel, new LayoutParams(-1, -1));
    }
}
