package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.text.InputFilter;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import java.util.*;

/** Per-world choices shared by the launcher's Settings page and in-game gear menu. */
final class CompanionOptions {
    static final String[] PAGES = {"map", "inventory", "class", "hotkeys"};
    static final String[] TITLES = {"Map", "Inventory", "Class", "Hotkeys"};
    static final String[] DEFAULTS = {"Digit1","Digit2","Digit3","Digit4","Digit5","Digit6",
                                      "Digit7","Digit8","Digit9","Digit0","Minus","Equal"};
    static final List<String> KEYS;
    static {
        ArrayList<String> keys = new ArrayList<>(Arrays.asList(DEFAULTS));
        for (int i=1; i<=12; i++) keys.add("F"+i);
        for (char c='A'; c<='Z'; c++) keys.add("Key"+c);
        Collections.addAll(keys,"Tab","Space","Escape","Insert","Home","End","PageUp","PageDown","Off");
        KEYS = Collections.unmodifiableList(keys);
    }
    final SharedPreferences store;
    final String prefix;

    CompanionOptions(Context context, String profile) {
        store=context.getSharedPreferences("client-controls", Context.MODE_PRIVATE);
        prefix=profile+".second.";
    }

    boolean enabled() { return Boolean.TRUE.equals(store.getAll().get(prefix+"enabled")); }
    boolean dark() { return Boolean.TRUE.equals(store.getAll().get(prefix+"dark")); }
    String read(String key,String fallback) {
        Object value=store.getAll().get(prefix+key);
        return value instanceof String ? (String)value : fallback;
    }
    int startPage() {
        String page=read("start","last");
        if ("last".equals(page)) page=read("last","map");
        return Math.max(0, Arrays.asList(PAGES).indexOf(page));
    }
    void remember(int index) { store.edit().putString(prefix+"last",PAGES[index]).apply(); }
    String binding(int index) {
        String key=read("key"+index,DEFAULTS[index]);
        return KEYS.contains(key)?key:DEFAULTS[index];
    }
    String caption(int index) {
        String text=read("label"+index,"").trim();
        return text.length()<=16?text:"";
    }
    static String keyName(String action) {
        if (action.startsWith("Digit")) return action.substring(5);
        if (action.startsWith("Key")) return action.substring(3);
        if (action.equals("Minus")) return "−";
        if (action.equals("Equal")) return "=";
        if (action.equals("PageUp")) return "PgUp";
        if (action.equals("PageDown")) return "PgDn";
        if (action.equals("Escape")) return "Esc";
        return action;
    }

    private static Spinner picker(Activity a,List<String> titles,int selected) {
        Spinner p=new Spinner(a);
        ArrayAdapter<String> adapter=new ArrayAdapter<>(a,android.R.layout.simple_spinner_item,titles);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        p.setAdapter(adapter);
        p.setSelection(selected);
        return p;
    }
    private static LinearLayout form(Activity a) {
        LinearLayout l=new LinearLayout(a);l.setOrientation(LinearLayout.VERTICAL);
        int pad=Math.round(18*a.getResources().getDisplayMetrics().density);
        l.setPadding(pad,pad/3,pad,pad/3);
        return l;
    }
    private static TextView line(LinearLayout l, String text) {
        TextView t=new TextView(l.getContext());
        t.setText(text);t.setTextSize(15);t.setPadding(0,8,0,8);l.addView(t);return t;
    }
    private static ScrollView scroll(LinearLayout l) {
        ScrollView s=new ScrollView(l.getContext());s.addView(l);return s;
    }
    void show(Activity a,CompanionDisplay display,Runnable applied) {
        LinearLayout l=form(a);
        Switch on=new Switch(a);on.setText("Use second screen");on.setChecked(enabled());
        on.setMinHeight((int)(48*a.getResources().getDisplayMetrics().density));l.addView(on);
        line(l,display.status());
        line(l,"Style");
        Spinner style=picker(a,Arrays.asList("Classic StoneUI","Dark fantasy"),dark()?1:0);
        style.setContentDescription("Second screen style");l.addView(style);
        line(l,"Open on");
        Spinner start=picker(a,Arrays.asList("Last used","Map","Inventory","Class icon","Hotkeys"),
                1+Arrays.asList(PAGES).indexOf(read("start","last")));
        start.setContentDescription("Opening view");l.addView(start);
        Button edit=new Button(a);edit.setAllCaps(false);edit.setText("Customize hotkeys");
        edit.setOnClickListener(v->editKeys(a,display));l.addView(edit);
        line(l,"Use an extended display with touch. Close the gear menu before using game controls. "
                +"Inventory and Game map share the live game window. Use I or M to toggle the matching window in EQ.");
        new AlertDialog.Builder(a).setTitle("Second screen").setView(scroll(l))
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Apply",(d,w)->{
                int selected=start.getSelectedItemPosition();
                store.edit().putBoolean(prefix+"enabled",on.isChecked()).putBoolean(prefix+"dark",style.getSelectedItemPosition()==1)
                     .putString(prefix+"start",selected>0?PAGES[selected-1]:"last").apply();
                applied.run();
            }).show();
    }

    private void editKeys(Activity a, CompanionDisplay display) {
        LinearLayout l=form(a);
        line(l,"Each button sends one key to EQ. Match your game bindings and give the buttons short names.");
        List<String> labels=new ArrayList<>();
        for(String k:KEYS) labels.add(keyName(k));
        Spinner[] keys=new Spinner[12];
        EditText[] names=new EditText[12];
        for(int i=0;i<12;i++) {
            LinearLayout row=new LinearLayout(a);row.setGravity(Gravity.CENTER_VERTICAL);
            line(row,(i+1)+"  ");
            keys[i]=picker(a,labels,KEYS.indexOf(binding(i)));
            keys[i].setContentDescription("Key for slot "+(i+1));
            row.addView(keys[i],new LinearLayout.LayoutParams(0,-2,1));
            names[i]=new EditText(a);
            names[i].setSingleLine(true);names[i].setHint("Label "+(i+1));
            names[i].setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            names[i].setFilters(new InputFilter[]{new InputFilter.LengthFilter(16)});
            names[i].setText(caption(i));row.addView(names[i],new LinearLayout.LayoutParams(0,-2,1.5f));
            l.addView(row);
        }
        Button reset=new Button(a);reset.setText("Restore default bindings");reset.setAllCaps(false);
        reset.setOnClickListener(v->{for(int i=0;i<12;i++){keys[i].setSelection(i);names[i].setText("");}});
        l.addView(reset);
        new AlertDialog.Builder(a).setTitle("Second screen hotkeys").setView(scroll(l))
            .setNegativeButton("Cancel",null).setPositiveButton("Save",(d,w)->{
                SharedPreferences.Editor editor=store.edit();
                for(int i=0;i<12;i++) {
                    editor.putString(prefix+"key"+i,KEYS.get(keys[i].getSelectedItemPosition()));
                    editor.putString(prefix+"label"+i,names[i].getText().toString().trim());
                }
                editor.apply();
                if(display.showing()) display.rebuild();
            }).show();
    }
}
