package io.github.russianranger.trasc;

import android.app.*;
import android.content.*;
import android.os.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

public final class ServerService extends Service {
    static final String STOP="io.github.russianranger.trasc.STOP";
    private PowerManager.WakeLock lock;
    private final ExecutorService shutdown=Executors.newSingleThreadExecutor();
    private final AtomicBoolean stopping=new AtomicBoolean();
    @Override public void onCreate(){
        super.onCreate();
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("server","Local server",NotificationManager.IMPORTANCE_LOW));
        PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,ServerService.class).setAction(STOP),PendingIntent.FLAG_IMMUTABLE);
        Notification n=new Notification.Builder(this,"server").setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("TRASC Server Preview").setContentText("Local runtime active · tap to manage")
            .setContentIntent(open).addAction(new Notification.Action.Builder(null,"Shut down",stop).build()).setOngoing(true).build();
        startForeground(1,n);
        lock=((PowerManager)getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"TRASC:runtime");lock.acquire();
    }
    @Override public int onStartCommand(Intent intent,int flags,int startId){
        if(intent!=null&&STOP.equals(intent.getAction())&&stopping.compareAndSet(false,true)){
            RuntimeManager runtime=RuntimeManager.get(this);ClientRuntime client=ClientRuntime.get(this);
            if(runtime.sessionBusy){stopping.set(false);android.util.Log.i("TRASC","Session transfer owns shutdown; use Cancel in the launcher before stopping.");return START_NOT_STICKY;}
            String profile=runtime.profiles.current();
            shutdown.execute(()->{
            try(WorldProfiles.Lease ignored=runtime.profiles.enter(profile)){
                try{client.stop();}catch(Exception e){runtime.recordFailure("notification_client_stop",e);}
                try{runtime.stop();}catch(Exception e){runtime.status=e.getMessage();runtime.recordFailure("notification_runtime_stop",e);}
            }catch(Exception e){android.util.Log.w("TRASC","Notification shutdown no longer matches the selected profile",e);}
            new Handler(Looper.getMainLooper()).post(()->{
                stopping.set(false);
                if(!client.alive()&&!client.busy&&!runtime.alive()&&!runtime.installing&&!runtime.archiveBusy&&!runtime.sessionBusy)stopSelf();
            });
        });
        }
        return START_NOT_STICKY;
    }
    @Override public void onDestroy(){shutdown.shutdown();if(lock!=null&&lock.isHeld())lock.release();super.onDestroy();}
    @Override public IBinder onBind(Intent intent){return null;}
}
