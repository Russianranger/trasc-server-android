package io.github.russianranger.trasc;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;

/** Per-world, temporary SAF access. The source archive is never modified or retained. */
final class CompanionArtPicker {
    private static final int REQUEST=4612;
    private static final String SAVED="companion.art.pending.world";
    private final Activity host;
    private final WorldProfiles profiles;
    private final String world;
    private final File work;
    private final CompanionDisplay display;
    private TextView status;
    private Button choose,clear;
    private boolean picking,closed;
    private Thread worker;
    private String message;

    CompanionArtPicker(Activity host, WorldProfiles profiles, String world, File work, CompanionDisplay display, Bundle saved){
        this.host=host;this.profiles=profiles;this.world=world;this.work=work;this.display=display;
        picking=saved!=null&&world.equals(saved.getString(SAVED));
        if(CompanionArtImport.needsRecovery(work))start(null,true);
    }

    void addTo(LinearLayout layout){
        status=new TextView(host);status.setTextSize(14);status.setPadding(0,10,0,6);
        layout.addView(status);
        choose=new Button(host);choose.setText("Import StoneUI art ZIP");choose.setAllCaps(false);
        choose.setOnClickListener(v->pick());
        layout.addView(choose);
        clear=new Button(host);clear.setText("Use installed artwork");clear.setAllCaps(false);
        clear.setOnClickListener(v->new AlertDialog.Builder(host).setTitle("Use installed artwork?")
            .setMessage("Remove this world’s imported second-screen textures and use the client’s artwork or built-in icons. Your original ZIP and game files stay unchanged.")
            .setNegativeButton("Cancel",null).setPositiveButton("Use installed artwork",(d,w)->start(null,false)).show());
        layout.addView(clear);
        update();
    }

    private void update(){
        if(status==null)return;
        boolean installed=CompanionArtImport.installed(work);
        status.setText(message!=null?message:installed?"Imported StoneUI artwork is active for this world.":
                "Import a StoneUI ZIP for animated class icons. This changes only the second screen. The client’s own artwork is used when available.");
        choose.setEnabled(!picking&&worker==null);
        clear.setEnabled(!picking&&worker==null);
        clear.setVisibility(installed?Button.VISIBLE:Button.GONE);
    }
    private void pick(){
        if(closed||picking||worker!=null)return;
        Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        picking=true;message="Choose the original or RoF2 StoneUI ZIP.";update();
        try{host.startActivityForResult(intent,REQUEST);}
        catch(RuntimeException unavailable){picking=false;message="No document picker is available.";update();}
    }

    void save(Bundle out){if(picking)out.putString(SAVED,world);}
    boolean result(int request,int resultCode,Intent data){
        if(request!=REQUEST)return false;
        if(!picking||closed)return true;
        picking=false;message=null;
        if(resultCode!=Activity.RESULT_OK){update();return true;}
        Uri uri=data==null?null:data.getData();
        if(uri==null||!"content".equals(uri.getScheme())){
            message="Choose a ZIP from the Android document picker.";update();return true;
        }
        start(uri,false);
        return true;
    }

    private void start(Uri uri,boolean recovery){
        if(closed||worker!=null)return;
        message=recovery?"Checking second-screen artwork…":uri==null?"Removing imported textures…":
                "Checking StoneUI animations and icons…";
        worker=new Thread(()->{
            boolean success=false;
            String detail;
            try(WorldProfiles.Lease held=profiles.enter(world)){
                if(recovery){
                    CompanionArtImport.recover(work);detail=null;
                }else if(uri==null){
                    CompanionArtImport.clear(work);detail="Using client artwork or built-in icons.";
                }else{
                    try(InputStream in=host.getContentResolver().openInputStream(uri)){
                        if(in==null)throw new IOException("Could not open this document.");
                        int count=CompanionArtImport.install(work,host.getCacheDir(),in);
                        detail="StoneUI artwork imported for all 16 classes ("+count+" textures).";
                    }
                }
                success=true;
            }catch(IOException|RuntimeException ex){
                String reason=ex.getMessage();
                detail=(recovery?"Could not recover companion artwork. ":"Could not change companion artwork. ")+
                        (reason==null||reason.length()>160?"Check your files and available space.":reason);
            }
            final boolean done=success;
            final String note=detail;
            host.runOnUiThread(()->{
                worker=null;
                if(closed||host.isFinishing()||host.isDestroyed())return;
                message=note;update();
                if(done&&display.showing())display.rebuild();
                if(note!=null)Toast.makeText(host,note,Toast.LENGTH_LONG).show();
            });
        },"TRASC companion artwork");
        update();worker.start();
    }

    void close(){
        closed=true;status=null;choose=clear=null;
        if(worker!=null)worker.interrupt();
    }
}
