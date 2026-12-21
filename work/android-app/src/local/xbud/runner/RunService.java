package local.xbud.runner;
import android.app.*;import android.content.*;import android.os.*;import org.json.*;import java.util.concurrent.*;import java.util.concurrent.atomic.*;
public class RunService extends Service {
 public static final String CHANNEL="local_run";ScheduledExecutorService worker;
 public void onCreate(){super.onCreate();NotificationManager nm=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);nm.createNotificationChannel(new NotificationChannel(CHANNEL,"本地运行状态",NotificationManager.IMPORTANCE_LOW));}
 Notification notification(String title,String detail){
  PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
  PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,RunService.class).setAction("STOP"),PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
  return new Notification.Builder(this,CHANNEL).setSmallIcon(android.R.drawable.ic_media_play).setContentTitle(title).setContentText(detail).setContentIntent(open).setOngoing(true).addAction(new Notification.Action.Builder(android.R.drawable.ic_media_pause,"暂停任务",stop).build()).build();
 }
 public int onStartCommand(Intent intent,int flags,int id){
  final String action=intent==null?"CHECK":intent.getAction();final boolean force=intent!=null&&intent.getBooleanExtra("force",false);final String instanceSerial=intent==null?null:intent.getStringExtra("instance_serial");
  final AtomicBoolean commandDone=new AtomicBoolean(false);final AtomicInteger failures=new AtomicInteger(0);
  startForeground(17,notification("正在连接电脑后台","正在检查本地运行环境"));
  if(worker!=null)worker.shutdownNow();worker=Executors.newSingleThreadScheduledExecutor();
  worker.execute(()->{for(int attempt=0;attempt<8;attempt++){try{JSONObject body=new JSONObject();if(instanceSerial!=null&&!instanceSerial.isEmpty())body.put("instance_serial",Long.parseLong(instanceSerial));body.put("force",force);body.put("automatic","AUTO".equals(action));body.put("new_attempt","RERUN".equals(action));Api.call(this,"STOP".equals(action)?"/stop":"CHECK".equals(action)?"/check":"RESUME".equals(action)?"/resume":"/start",body);commandDone.set(true);return;}catch(Exception e){if(attempt<7){try{Thread.sleep(2000);}catch(InterruptedException interrupted){Thread.currentThread().interrupt();return;}}else{commandDone.set(true);((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).notify(17,notification("无法连接电脑后台","请在电脑运行一次环境配置程序"));stopSelf();}}}});
  worker.scheduleWithFixedDelay(()->{try{JSONObject s=Api.call(this,"/state",null);failures.set(0);String phase=s.optString("phase");((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).notify(17,notification(s.optString("title"),s.optString("detail")));boolean readyStop=phase.equals("ready")&&("CHECK".equals(action)||"AUTO".equals(action)||"STOP".equals(action));if(commandDone.get()&&(phase.equals("completed")||phase.equals("error")||phase.equals("paused")||phase.equals("needs_review")||phase.equals("setup_required")||readyStop)){stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}}catch(Exception e){if(failures.incrementAndGet()>=15){stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}}},2,2,TimeUnit.SECONDS);
  return START_NOT_STICKY;
 }
 public IBinder onBind(Intent i){return null;}
 public void onDestroy(){if(worker!=null)worker.shutdownNow();super.onDestroy();}
}
