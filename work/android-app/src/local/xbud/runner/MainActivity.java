package local.xbud.runner;
import android.app.*;import android.content.*;import android.content.res.*;import android.graphics.*;import android.graphics.drawable.*;import android.os.*;import android.view.*;import android.widget.*;import org.json.*;import java.util.concurrent.*;

public class MainActivity extends Activity {
 LinearLayout root,body,metricsBox;TextView title,detail,environment,result,logs,school;TextView[] metricValues=new TextView[3];ProgressBar progress;Button primary,secondary,campusButton;TextView rules;JSONArray campuses=new JSONArray();String campusId="";boolean profileReady=false,canSelectCampus=false;String phase="disconnected",action="run";int bg,ink,muted,accent,onAccent,outline,surface,error;boolean alive,canResume=false,canRerun=false;
 private final ScheduledExecutorService requests = Executors.newSingleThreadScheduledExecutor();
 private ScheduledFuture<?> poll;
 private Button instanceButton;
 private String instanceSerial = "";
 boolean activePhase(){return phase.equals("running")||phase.equals("preparing")||phase.equals("finishing")||phase.equals("checking");}
 boolean openOriginal(){return phase.equals("paused")||phase.equals("needs_review")||action.equals("open-app");}
 int dp(float n){return Math.round(n*getResources().getDisplayMetrics().density);}
 TextView text(String value,int size,int color,boolean bold){TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(color);t.setFontFeatureSettings("tnum");t.setLineSpacing(dp(3),1);if(bold)t.setTypeface(null,Typeface.BOLD);return t;}
 LinearLayout.LayoutParams lp(int w,int h){return new LinearLayout.LayoutParams(w<0?w:dp(w),h<0?h:dp(h));}
 GradientDrawable shape(int fill,int stroke,int radius){GradientDrawable d=new GradientDrawable();d.setColor(fill);d.setCornerRadius(dp(radius));if(stroke!=0)d.setStroke(dp(1),stroke);return d;}
 void gap(int height){View v=new View(this);body.addView(v,lp(1,height));}
 Button button(String value,boolean filled){Button b=new Button(this);b.setText(value);b.setTextSize(16);b.setAllCaps(false);b.setMinHeight(dp(56));b.setTextColor(filled?onAccent:accent);b.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf((accent&0x00ffffff)|0x22000000),shape(filled?accent:bg,filled?0:outline,20),null));b.setPadding(dp(12),0,dp(12),0);return b;}
 public void onCreate(Bundle state){super.onCreate(state);build();receive(getIntent());}
 protected void onNewIntent(Intent intent){super.onNewIntent(intent);setIntent(intent);receive(intent);}
 void receive(Intent intent) {
  String token = intent.getStringExtra("connection_token");
  if (token != null && !token.isEmpty()) getSharedPreferences("connection", 0).edit().putString("token", token).apply();
  instanceSerial = getSharedPreferences("settings", 0).getString("instance_serial", "");
  if (Api.token(this).isEmpty()) return;
  if (intent.getBooleanExtra("verify_only", false)) start("CHECK", false);
  else if (!instanceSerial.isEmpty() && getSharedPreferences("settings", 0).getBoolean("auto_selected", false)) start("AUTO", false);
 }

 void start(String action, boolean force) {
  Intent intent = new Intent(this, RunService.class).setAction(action).putExtra("force", force);
  if (!instanceSerial.isEmpty()) intent.putExtra("instance_serial", instanceSerial);
  startForegroundService(intent);
 }
 void build(){
  boolean dark=(getResources().getConfiguration().uiMode&Configuration.UI_MODE_NIGHT_MASK)==Configuration.UI_MODE_NIGHT_YES;
  bg=Color.parseColor(dark?"#111B16":"#F8FAF7");ink=Color.parseColor(dark?"#E1EAE3":"#16241E");muted=Color.parseColor(dark?"#BCCBC0":"#506359");accent=Color.parseColor(dark?"#77D9B3":"#006B4F");onAccent=Color.parseColor(dark?"#003828":"#FFFFFF");outline=Color.parseColor(dark?"#47564C":"#D1DCD4");surface=Color.parseColor(dark?"#1C2B22":"#E4F2E9");error=Color.parseColor(dark?"#FFB4AB":"#BA1A1A");
  getWindow().setStatusBarColor(bg);getWindow().setNavigationBarColor(bg);getWindow().getDecorView().setSystemUiVisibility(dark?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
  root=new LinearLayout(this);root.setOrientation(1);root.setBackgroundColor(bg);root.setPadding(dp(24),dp(8),dp(24),dp(16));setContentView(root);
  root.setOnApplyWindowInsetsListener((v,insets)->{root.setPadding(dp(24),insets.getSystemWindowInsetTop()+dp(8),dp(24),insets.getSystemWindowInsetBottom()+dp(16));return insets;});root.requestApplyInsets();
  LinearLayout bar=new LinearLayout(this);bar.setGravity(Gravity.CENTER_VERTICAL);TextView appTitle=text("校园跑助手",22,ink,true);bar.addView(appTitle,new LinearLayout.LayoutParams(0,dp(56),1));appTitle.setGravity(Gravity.CENTER_VERTICAL);
  ImageButton settings=new ImageButton(this);settings.setImageResource(android.R.drawable.ic_menu_manage);settings.setImageTintList(android.content.res.ColorStateList.valueOf(ink));settings.setBackgroundColor(Color.TRANSPARENT);settings.setContentDescription("设置");bar.addView(settings,lp(48,48));settings.setOnClickListener(v->settings());root.addView(bar,lp(-1,56));
  ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));body=new LinearLayout(this);body.setOrientation(1);scroll.addView(body,new ScrollView.LayoutParams(-1,-2));
  school=text("校区信息：等待连接",16,ink,true);body.addView(school);gap(6);
  rules=text("连接后显示所选校区的跑步要求。",14,muted,false);body.addView(rules);gap(8);
  campusButton=button("选择学校与校区",false);campusButton.setEnabled(false);body.addView(campusButton,lp(-1,-2));campusButton.setOnClickListener(v->chooseCampus());gap(8);
  instanceButton=button("选择小步点",false);body.addView(instanceButton,lp(-1,-2));instanceButton.setOnClickListener(v->chooseInstance(false));gap(20);
  title=text("正在连接电脑后台",26,ink,true);title.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);body.addView(title);gap(8);
  detail=text("首次使用会自动检查并安装所需组件。",16,muted,false);body.addView(detail);gap(18);
  progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(100);progress.setProgressTintList(android.content.res.ColorStateList.valueOf(accent));progress.setProgressBackgroundTintList(android.content.res.ColorStateList.valueOf(outline));body.addView(progress,lp(-1,5));gap(24);
  metricsBox=new LinearLayout(this);String[] labels={"里程 / 公里","平均配速","步频 / 分钟"};for(int k=0;k<3;k++){LinearLayout cell=new LinearLayout(this);cell.setOrientation(1);TextView value=text("—",24,ink,true);metricValues[k]=value;cell.addView(value);TextView label=text(labels[k],12,muted,false);cell.addView(label);metricsBox.addView(cell,new LinearLayout.LayoutParams(0,-2,1));}body.addView(metricsBox);gap(12);
  result=text("尚未开始运动",14,muted,false);body.addView(result);gap(24);
  View divider=new View(this);divider.setBackgroundColor(outline);body.addView(divider,lp(-1,1));gap(18);
  TextView envTitle=text("运行环境",16,ink,true);body.addView(envTitle);gap(8);environment=text("电脑后台：连接中\nMuMu 与组件：等待检查",15,muted,false);body.addView(environment);gap(24);
  TextView logTitle=text("运行记录",16,ink,true);body.addView(logTitle);gap(8);logs=text("连接后会显示准备进度与任务状态。",14,muted,false);logs.setTextIsSelectable(true);body.addView(logs);gap(20);
  LinearLayout actions=new LinearLayout(this);actions.setPadding(0,dp(12),0,0);primary=button("检查并运行",true);secondary=button("暂停任务",false);actions.addView(primary,new LinearLayout.LayoutParams(0,dp(56),1));LinearLayout.LayoutParams other=new LinearLayout.LayoutParams(0,dp(56),1);other.leftMargin=dp(12);actions.addView(secondary,other);root.addView(actions);
  primary.setOnClickListener(v -> {
   if (Api.token(this).isEmpty()) showConnectionError();
   else if (canResume) start("RESUME", false);
   else if (canRerun) start("RERUN", false);
   else if (openOriginal()) openSelectedApp();
   else chooseInstance(true);
  });
  secondary.setOnClickListener(v -> {
   if (activePhase()) start("STOP", false);
   else if (canResume || canRerun) openSelectedApp();
   else start("CHECK", false);
  });
 }
 @Override protected void onResume() {
  super.onResume();
  alive = true;
  poll = requests.scheduleWithFixedDelay(this::refreshState, 0, 2, TimeUnit.SECONDS);
 }

 @Override protected void onPause() {
  alive = false;
  poll.cancel(false);
  super.onPause();
 }

 @Override protected void onDestroy() {
  requests.shutdownNow();
  super.onDestroy();
 }

 private void refreshState() {
  if (Api.token(this).isEmpty()) {
   runOnUiThread(this::showConnectionError);
   return;
  }
  try {
   JSONObject data = Api.call(this, "/state", null);
   runOnUiThread(() -> render(data));
  } catch (Exception e) {
   runOnUiThread(this::showConnectionError);
  }
 }
 void showConnectionError(){if(!alive)return;phase="disconnected";action="run";profileReady=false;canSelectCampus=false;campusButton.setEnabled(false);school.setText("校区信息：等待连接");rules.setText("重新连接后显示所选校区的跑步要求。");canResume=false;canRerun=false;title.setText("等待电脑后台");title.setTextColor(ink);detail.setText("请在电脑运行一次“校园跑助手-一键部署-v1.3.13-直装版.exe”。配置完成后，MuMu 里的应用会自动连接。");environment.setText("电脑后台：未连接\n应用与账号：暂未检查");progress.setProgress(0);primary.setText("重新连接");primary.setEnabled(true);primary.setAlpha(1f);secondary.setText("检查环境");}
 void render(JSONObject s){if(!alive)return;
  instanceSerial = String.valueOf(s.optLong("instance_serial", 0));
  getSharedPreferences("settings",0).edit().putString("instance_serial",instanceSerial).apply();
  instanceButton.setText(s.optString("instance_name","选择小步点") + " · 切换");
  instanceButton.setEnabled(s.optBoolean("can_select_instance",false));
canResume=s.optBoolean("can_resume",false);canRerun=s.optBoolean("can_rerun",false);phase=s.optString("phase","idle");action=s.optString("action","run");campusId=s.optString("campus_id","");JSONArray choices=s.optJSONArray("campuses");campuses=choices==null?new JSONArray():choices;profileReady=s.optBoolean("profile_ready",false);canSelectCampus=s.optBoolean("can_select_campus",false);campusButton.setEnabled(canSelectCampus);campusButton.setAlpha(canSelectCampus?1f:.5f);school.setText((s.optBoolean("simulation",false)?"界面验证 · ":"")+s.optString("school","尚未选择校区"));rules.setText(s.optString("rules_summary","尚未配置跑步规则"));title.setText(s.optString("title"));title.setTextColor(phase.equals("error")?error:ink);detail.setText(s.optString("detail"));progress.setProgress(s.optInt("progress"));
  JSONObject m=s.optJSONObject("metrics");if(m!=null){metricValues[0].setText(String.format(java.util.Locale.ROOT,"%.2f",m.optDouble("distance_km")));metricValues[1].setText(m.optString("pace","—"));metricValues[2].setText(String.valueOf(m.optInt("cadence")));}else{for(TextView value:metricValues)value.setText("—");}
  JSONObject r=s.optJSONObject("result");int total=s.optInt("required_checkpoints",5);if(r!=null&&phase.equals("completed"))result.setText(r.optInt("checkpoints",total)+" 个点位已完成 · 次数 "+r.optInt("count_before")+" → "+r.optInt("count_after"));else if(!profileReady)result.setText("点位名称与路线待校准 · 尚不能开始");else result.setText("已完成 "+s.optInt("passed")+" / "+total+" 个点位");
  JSONObject env=s.optJSONObject("environment");environment.setText("电脑后台：已连接\nMuMu 与组件："+(env==null?"等待检查":"已就绪 · 无需 Root"));JSONArray lines=s.optJSONArray("logs");if(lines!=null&&lines.length()>0){StringBuilder b=new StringBuilder();for(int i=Math.max(0,lines.length()-6);i<lines.length();i++){if(b.length()>0)b.append("\n");b.append(lines.optString(i));}logs.setText(b.toString());}
  if(!profileReady){primary.setText("路线待校准");primary.setEnabled(false);primary.setAlpha(.5f);secondary.setText(activePhase()?"暂停任务":"检查环境");}
  else{primary.setText(canResume?"继续当前记录":canRerun?"再跑一次":openOriginal()?(phase.equals("completed")?"查看小步点":"打开小步点"):"选择并开始跑步");primary.setEnabled(!activePhase());primary.setAlpha(primary.isEnabled()?1f:.5f);secondary.setText((canResume||canRerun)?"打开小步点":activePhase()?"暂停任务":"检查环境");}
  
 }
 void chooseCampus(){
  if(!canSelectCampus||campuses.length()==0)return;
  String[] labels=new String[campuses.length()];int selected=-1;
  for(int i=0;i<campuses.length();i++){JSONObject item=campuses.optJSONObject(i);labels[i]=item.optString("name")+(item.optBoolean("ready")?"":"（路线待校准）");if(item.optString("id").equals(campusId))selected=i;}
  final JSONArray choices=campuses;
  new AlertDialog.Builder(this).setTitle("选择学校与校区").setSingleChoiceItems(labels,selected,(dialog,which)->{
   dialog.dismiss();campusButton.setEnabled(false);
   final String id=choices.optJSONObject(which).optString("id");
   requests.execute(() -> {
    try {
     JSONObject body = new JSONObject().put("campus_id", id);
     JSONObject state = Api.call(this, "/campus", body);
     runOnUiThread(() -> render(state));
    } catch (Exception e) {
     runOnUiThread(() -> {
      if (alive) {
       new AlertDialog.Builder(this).setTitle("无法切换校区")
        .setMessage(e.getMessage()).setPositiveButton("确定", null).show();
      }
     });
     refreshState();
    }
   });
  }).setNegativeButton("取消",null).show();
 }
 private void chooseInstance(boolean startAfterSelection) {
  if (activePhase()) return;
  instanceButton.setEnabled(false);
  requests.execute(() -> {
   try {
    JSONObject response = Api.call(this, "/instances", null);
    JSONArray entries = response.getJSONArray("instances");
    if (entries.length() == 0) throw new IllegalStateException("未找到小步点，请确认主版或分身已启用。");
    String[] labels = new String[entries.length()];
    for (int i = 0; i < entries.length(); i++) labels[i] = entries.getJSONObject(i).getString("name");
    runOnUiThread(() -> {
     if (!alive) return;
     new AlertDialog.Builder(this)
      .setTitle(startAfterSelection ? "选择并开始跑步" : "选择使用的小步点")
      .setItems(labels, (dialog, which) -> {
       try { selectInstance(entries.getJSONObject(which).getLong("serial"), startAfterSelection); }
       catch (JSONException error) { showOperationError(error); }
      }).setNegativeButton("取消", null).show();
    });
   } catch (Exception error) {
    runOnUiThread(() -> showOperationError(error));
   } finally {
    refreshState();
   }
  });
 }

 private void selectInstance(long serial, boolean startAfterSelection) {
  requests.execute(() -> {
   try {
    JSONObject body = new JSONObject().put("instance_serial", serial);
    JSONObject state = Api.call(this, "/instance", body);
    runOnUiThread(() -> {
     if (!alive) return;
     render(state);
     if (startAfterSelection) start(canResume ? "RESUME" : canRerun ? "RERUN" : "RUN", false);
    });
   } catch (Exception error) {
    runOnUiThread(() -> showOperationError(error));
   }
  });
 }

 private void openSelectedApp() {
  requests.execute(() -> {
   try { Api.call(this, "/open-app", new JSONObject()); }
   catch (Exception error) { runOnUiThread(() -> showOperationError(error)); }
  });
 }

 private void showOperationError(Exception error) {
  if (!alive) return;
  new AlertDialog.Builder(this).setTitle("无法执行操作").setMessage(error.getMessage())
   .setPositiveButton("确定", null).show();
 }

 void settings() {
  LinearLayout layout = new LinearLayout(this);
  layout.setOrientation(1);layout.setPadding(dp(24),dp(12),dp(24),dp(12));
  Switch automatic = new Switch(this);
  automatic.setText("打开助手时自动运行已选小步点");
  automatic.setTextColor(ink);automatic.setTextSize(16);automatic.setMinHeight(dp(56));
  automatic.setChecked(getSharedPreferences("settings",0).getBoolean("auto_selected",false));
  automatic.setOnCheckedChangeListener((button,on)->getSharedPreferences("settings",0).edit().putBoolean("auto_selected",on).apply());
  layout.addView(automatic);
  new AlertDialog.Builder(this).setTitle("运行设置").setView(layout)
   .setNeutralButton("打开所选小步点",(dialog,which)->openSelectedApp()).setPositiveButton("完成",null).show();
 }
}
