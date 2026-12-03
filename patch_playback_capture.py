from pathlib import Path
import sys
root=Path(sys.argv[1])
j=root/'app/src/main/java/org/dubstudio/app/MainActivity.java'
s=j.read_text()
def rep(s,a,b):
    if s.count(a)!=1: raise RuntimeError("Unexpected source: "+a[:100])
    return s.replace(a,b,1)
s=rep(s,'    private String saveId;', '''    private String playbackPermissionId;
    private void askPlaybackCapture(String id,int seconds) {
        if(android.os.Build.VERSION.SDK_INT<29) {reply(id,false,"Android 10 یا جدیدتر لازم است.");return;}
        if(playbackPermissionId!=null || PlaybackCapture.running || nativeRecorder!=null) {reply(id,false,"ضبط دیگری در جریان است.");return;}
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED) {
            playbackPermissionId=id; pendingCaptureSeconds=seconds;
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},12);
        } else {
            playbackPermissionId=id; pendingCaptureSeconds=seconds;
            try {
                android.media.projection.MediaProjectionManager mgr=(android.media.projection.MediaProjectionManager)getSystemService(MEDIA_PROJECTION_SERVICE);
                startActivityForResult(mgr.createScreenCaptureIntent(),40);
            } catch(Exception e) {playbackPermissionId=null;reply(id,false,e.toString());}
        }
    }
    private int pendingCaptureSeconds=20;
    private void stopPlaybackCapture() {
        if(android.os.Build.VERSION.SDK_INT>=29) {
            PlaybackCapture.running=false;
            stopService(new Intent(this,PlaybackCapture.class));
        }
    }
    private String saveId;''')
s=rep(s,'    public class Bridge {','''    public class Bridge {
        @JavascriptInterface public void startPlaybackCapture(String id,int seconds) {
            runOnUiThread(() -> askPlaybackCapture(id,Math.max(10,Math.min(60,seconds))));
        }
        @JavascriptInterface public String playbackStatus() {
            if(android.os.Build.VERSION.SDK_INT<29)return "unsupported";
            return PlaybackCapture.state;
        }
        @JavascriptInterface public String nextPlaybackChunk() {
            if(android.os.Build.VERSION.SDK_INT<29)return "";
            byte[] data=PlaybackCapture.chunks.poll();
            return data==null?"":Base64.encodeToString(data,Base64.NO_WRAP);
        }
        @JavascriptInterface public int playbackDropped() {return PlaybackCapture.dropped.get();}
        @JavascriptInterface public int playbackSilent() {return PlaybackCapture.silent.get();}
        @JavascriptInterface public void stopPlaybackCapture() {runOnUiThread(() -> MainActivity.this.stopPlaybackCapture());}
''')
s=rep(s,'        super.onRequestPermissionsResult(code,p,g);','''        super.onRequestPermissionsResult(code,p,g);
        if(code==12 && playbackPermissionId!=null) {
            String id=playbackPermissionId;playbackPermissionId=null;
            if(g.length>0&&g[0]==PackageManager.PERMISSION_GRANTED)askPlaybackCapture(id,pendingCaptureSeconds);
            else reply(id,false,"مجوز ضبط صدا داده نشد.");
        }''')
s=rep(s,'        super.onActivityResult(code,result,data);','''        super.onActivityResult(code,result,data);
        if(code==40 && playbackPermissionId!=null) {
            String id=playbackPermissionId;playbackPermissionId=null;
            if(result!=RESULT_OK||data==null){reply(id,false,"مجوز ضبط داخلی لغو شد.");return;}
            try {
                PlaybackCapture.state="starting";
                PlaybackCapture.chunks.clear();PlaybackCapture.dropped.set(0);PlaybackCapture.silent.set(0);
                Intent service=new Intent(this,PlaybackCapture.class).putExtra("consent",data).putExtra("resultCode",result).putExtra("seconds",pendingCaptureSeconds);
                startForegroundService(service);
                reply(id,true,"OK");
            } catch(Exception e){PlaybackCapture.state="error: "+e;reply(id,false,e.toString());}
        }''')
s=rep(s,'    @Override protected void onStop() {','''    @Override protected void onStop() {
        if(PlaybackCapture.running || "starting".equals(PlaybackCapture.state))stopPlaybackCapture();''')
s=rep(s,'    @Override protected void onDestroy() {','''    @Override protected void onDestroy() {
        stopPlaybackCapture();''')
j.write_text(s)
(j.parent/'PlaybackCapture.java').write_text('''package org.dubstudio.app;
import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.media.*;
import android.media.projection.*;
import android.os.*;
import java.nio.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class PlaybackCapture extends Service {
    static volatile boolean running=false;
    static volatile String state="idle";
    static final ArrayBlockingQueue<byte[]> chunks=new ArrayBlockingQueue<>(2);
    static final AtomicInteger dropped=new AtomicInteger(),silent=new AtomicInteger();
    private MediaProjection projection;
    private AudioRecord record;
    private Thread worker;
    private volatile boolean closing=false;
    @Override public IBinder onBind(Intent intent){return null;}
    @Override public int onStartCommand(Intent intent,int flags,int startId) {
        if(intent==null || "STOP".equals(intent.getAction())){stopSelf();return START_NOT_STICKY;}
        if(worker!=null)return START_NOT_STICKY;
        try {
            NotificationManager nm=getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel("dub_capture","DubStudio audio capture",NotificationManager.IMPORTANCE_LOW));
            PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,PlaybackCapture.class).setAction("STOP"),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
            Notification n=new Notification.Builder(this,"dub_capture").setSmallIcon(android.R.drawable.ic_btn_speak_now).setContentTitle("DubStudio — ضبط صدای داخلی").setContentText("برای توقف، دکمه توقف را بزنید.").setOngoing(true).addAction(new Notification.Action.Builder(null,"توقف",stop).build()).build();
            startForeground(23,n,ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
            MediaProjectionManager manager=getSystemService(MediaProjectionManager.class);
            Intent consent=intent.getParcelableExtra("consent");
            projection=manager.getMediaProjection(intent.getIntExtra("resultCode",Activity.RESULT_CANCELED),consent);
            if(projection==null)throw new IllegalStateException("MediaProjection unavailable");
            projection.registerCallback(new MediaProjection.Callback(){@Override public void onStop(){stopSelf();}},new Handler(Looper.getMainLooper()));
            AudioPlaybackCaptureConfiguration config=new AudioPlaybackCaptureConfiguration.Builder(projection)
                .addMatchingUsage(AudioAttributes.USAGE_MEDIA).addMatchingUsage(AudioAttributes.USAGE_GAME)
                .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN).excludeUid(android.os.Process.myUid()).build();
            int rate=48000;
            AudioFormat format=new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(rate).setChannelMask(AudioFormat.CHANNEL_IN_STEREO).build();
            int min=AudioRecord.getMinBufferSize(rate,AudioFormat.CHANNEL_IN_STEREO,AudioFormat.ENCODING_PCM_16BIT);
            record=new AudioRecord.Builder().setAudioFormat(format).setBufferSizeInBytes(Math.max(min,rate*4/2)).setAudioPlaybackCaptureConfig(config).build();
            if(record.getState()!=AudioRecord.STATE_INITIALIZED)throw new IllegalStateException("AudioRecord not initialized");
            record.startRecording();
            if(record.getRecordingState()!=AudioRecord.RECORDSTATE_RECORDING)throw new IllegalStateException("AudioRecord did not start");
            int seconds=Math.max(10,Math.min(60,intent.getIntExtra("seconds",20)));
            running=true;state="running";
            final AudioRecord source=record;
            worker=new Thread(()->capture(source,seconds),"dub-playback");worker.start();
        }catch(Exception e){state="error: "+e;stopSelf();}
        return START_NOT_STICKY;
    }
    private void capture(AudioRecord source,int seconds){
        try {
            int samples=16000*seconds;
            short[] mono=new short[samples], input=new short[4800];
            int pos=0,phase=0;long sum=0;
            while(running&&!closing){
                int n=source.read(input,0,input.length,AudioRecord.READ_BLOCKING);
                if(n<0){if(running)throw new IllegalStateException("AudioRecord read "+n);break;}
                for(int i=0;i+1<n;i+=2){
                    int value=(input[i]+input[i+1])/2;
                    sum+=value;phase++;
                    if(phase==3){
                        mono[pos++]=(short)(sum/3);phase=0;sum=0;
                        if(pos==samples){
                            double power=0;for(short v:mono)power+=(double)v*v;
                            if(Math.sqrt(power/samples)<12){silent.incrementAndGet();}
                            else {
                                byte[] wav=wav(mono);
                                if(!chunks.offer(wav)){chunks.poll();dropped.incrementAndGet();chunks.offer(wav);}
                            }
                            pos=0;
                        }
                    }
                }
            }
        }catch(Exception e){if(running)state="error: "+e;}
        finally {new Handler(Looper.getMainLooper()).post(()->stopSelf());}
    }
    private static byte[] wav(short[] mono){
        ByteBuffer b=ByteBuffer.allocate(44+mono.length*2).order(ByteOrder.LITTLE_ENDIAN);
        b.putInt(0x46464952).putInt(36+mono.length*2).putInt(0x45564157);
        b.putInt(0x20746d66).putInt(16).putShort((short)1).putShort((short)1).putInt(16000).putInt(32000).putShort((short)2).putShort((short)16);
        b.putInt(0x61746164).putInt(mono.length*2);for(short v:mono)b.putShort(v);return b.array();
    }
    @Override public void onDestroy(){
        closing=true;running=false;
        if(!state.startsWith("error"))state="stopped";
        if(record!=null){try{record.stop();}catch(Exception ignored){}}
        if(worker!=null){try{worker.join(1000);}catch(InterruptedException ignored){}}
        if(record!=null){try{record.release();}catch(Exception ignored){}record=null;}
        if(projection!=null){try{projection.stop();}catch(Exception ignored){}projection=null;}
        chunks.clear();stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();
    }
}
''')
m=root/'app/src/main/AndroidManifest.xml'
s=m.read_text().replace('    <queries>','    <uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>\n    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MEDIA_PROJECTION"/>\n    <queries>').replace('android:allowBackup="false"','android:allowBackup="false" android:allowAudioPlaybackCapture="false"').replace('      <activity','      <service android:name=".PlaybackCapture" android:exported="false" android:foregroundServiceType="mediaProjection"/>\n      <activity',1)
m.write_text(s)
h=root/'app/src/main/assets/index.html'
s=h.read_text()
s=rep(s,'    <!-- ورودی متنی اختیاری -->','''    <div class="card mic-section">
      <strong>دوبله پیوسته صدای داخلی (آزمایشی ۱٫۲)</strong>
      <div class="hint">فیلم را به صورت شناور پخش کنید و استودیو را باز نگه دارید. صوت رسانه‌های مجاز پس از تأیید شما به Gemini ارسال می‌شود. ترجمه و صدای آفلاین روی گوشی انجام می‌شود. این قابلیت برای تماس‌ها یا محتوای مسدودشده نیست.</div>
      <label for="liveSeconds">طول هر بخش صوت (ثانیه)</label>
      <select id="liveSeconds"><option value="15">۱۵ – سریع‌تر</option><option value="20" selected>۲۰ – متعادل</option><option value="30">۳۰ – سهمیه کمتر</option><option value="60">۶۰ – تأخیر بیشتر</option></select>
      <button class="mic-btn" id="liveStart">▶ شروع دوبله خودکار صدای داخلی</button>
      <button class="secondary-btn" id="liveStop" disabled>■ توقف دوبله خودکار</button>
      <label for="liveVolume">بلندی صدای فارسی</label><input id="liveVolume" type="range" min="0" max="100" value="100">
      <div id="liveStatus" class="hint" role="status">آماده</div>
      <div id="liveText" dir="rtl" style="white-space:pre-wrap;max-height:210px;overflow:auto;line-height:1.8"></div>
    </div>

    <!-- ورودی متنی اختیاری -->''')
s=rep(s,'    // میکس و دانلود خروجی WAV','''    const liveStart=document.getElementById("liveStart"),liveStop=document.getElementById("liveStop"),
      liveStatus=document.getElementById("liveStatus"),liveText=document.getElementById("liveText"),
      liveVolume=document.getElementById("liveVolume");
    let liveSession=0,liveActive=false,liveAudio=new Audio(),liveURL=null,liveDone=null;
    const liveControls=[sourceLangEl,targetLangEl,swapBtn,voiceSelect,textModelSelect,ttsEngineSelect,ttsModelSelect,
      recordBtn,captureAudioInput,mediaFileInput,dubTextBtn,syncPlayBtn,exportMixBtn,apiKeyInput,saveSettingsBtn,document.getElementById("liveSeconds")];
    const delay=ms=>new Promise(r=>setTimeout(r,ms));
    liveVolume.oninput=()=>{liveAudio.volume=Number(liveVolume.value)/100;};
    function liveReset(message) {
      liveSession++;liveActive=false;
      try{window.DubNative.stopPlaybackCapture();}catch{}
      liveAudio.pause();if(liveDone)liveDone();
      if(liveURL){URL.revokeObjectURL(liveURL);liveURL=null;}
      liveControls.forEach(e=>{e.disabled=false;});liveStart.disabled=false;liveStop.disabled=true;
      liveStatus.textContent=message;
    }
    liveStop.onclick=()=>liveReset("دوبله پیوسته متوقف شد.");
    function playLive(blob,token) {
      return new Promise((resolve,reject)=>{
        if(token!==liveSession){resolve();return;}
        liveURL=URL.createObjectURL(blob);
        liveAudio.src=liveURL;liveAudio.volume=Number(liveVolume.value)/100;
        let timer;
        const finish=(error)=>{
          clearTimeout(timer);liveAudio.onended=null;liveAudio.onerror=null;liveDone=null;
          liveAudio.pause();if(liveURL){URL.revokeObjectURL(liveURL);liveURL=null;}
          error?reject(error):resolve();
        };
        liveDone=()=>finish();
        timer=setTimeout(()=>finish(new Error("پخش صوت بیش از حد طولانی شد.")),120000);
        liveAudio.onended=()=>finish();liveAudio.onerror=()=>finish(new Error("پخش صدای فارسی ناموفق بود."));
        liveAudio.play().catch(finish);
      });
    }
    liveStart.onclick=async()=>{
      if(liveActive||isRecording)return;
      try{
        getApiKey();
        if(ttsEngineSelect.value!=="native")throw new Error("برای دوبله پیوسته رایگان موتور آفلاین اندروید را انتخاب کنید.");
        if(!window.DubNative||typeof window.DubNative.startPlaybackCapture!=="function")throw new Error("نسخه نصب‌شده ۱٫۲ لازم است.");
      }catch(e){liveStatus.textContent=e.message;return;}
      const token=++liveSession;liveActive=true;
      liveStart.disabled=true;liveStop.disabled=false;liveControls.forEach(e=>{e.disabled=true;});
      stopDubAudio();originalPlayer.pause();liveText.textContent="";
      let count=0;
      try {
        liveStatus.textContent="مدل ترجمه را آماده می‌کنیم...";
        await offlineTranslate([""],sourceLangEl.value,targetLangEl.value);
        if(token!==liveSession)return;
        await nativeCall("startPlaybackCapture",Number(document.getElementById("liveSeconds").value));
        if(token!==liveSession){if(!liveActive)window.DubNative.stopPlaybackCapture();return;}
        for(let i=0;i<80&&window.DubNative.playbackStatus()==="starting"&&token===liveSession;i++)await delay(250);
        while(token===liveSession){
          const state=window.DubNative.playbackStatus();
          if(state!=="running")throw new Error(state.startsWith("error")?state:"دریافت صدای داخلی متوقف شد.");
          const stats=()=> " | بخش‌های دوبله: "+toFaDigits(count)+" | حذف به دلیل تأخیر: "+toFaDigits(window.DubNative.playbackDropped());
          const b64=window.DubNative.nextPlaybackChunk();
          if(!b64){
            liveStatus.textContent=(window.DubNative.playbackSilent()>0?"صدای داخلی قابل تشخیص نیست؛ پخش فیلم و اجازه ضبط منبع را بررسی کنید.":"در حال دریافت صدای داخلی...")+stats();
            await delay(500);continue;
          }
          liveStatus.textContent="تشخیص گفتار با Gemini و ترجمه روی گوشی..."+stats();
          const raw=atob(b64), bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
          const segs=await analyzeMediaSegments(new Blob([bytes],{type:"audio/wav"}));
          if(token!==liveSession)return;
          if(!segs.length)continue;
          const translated=segs.map(x=>x.translation).join(" ");
          if(!translated.trim())continue;
          liveText.textContent=(liveText.textContent+"\\n"+translated).slice(-18000);
          liveText.scrollTop=liveText.scrollHeight;
          const pieces=translated.match(/.{1,1500}(?:\\s|$)|.{1,1500}/gs)||[translated];
          for(const piece of pieces){
            if(token!==liveSession)return;
            liveStatus.textContent="ساخت و پخش خودکار صدای فارسی..."+stats();
            const wav=await synthesizeSegmentAudio(piece);
            if(token!==liveSession)return;
            if(!wav)throw new Error("موتور آفلاین فایل صوتی نداد.");
            await playLive(wav,token);
          }
          count++;
        }
      }catch(e){if(token===liveSession)liveReset("توقف: "+e.message);}
    };
    document.addEventListener("visibilitychange",()=>{if(document.hidden&&liveActive&&window.DubNative.playbackStatus()==="running")liveReset("برای دوبله پیوسته، استودیو را در پیش‌زمینه نگه دارید.");});

    // میکس و دانلود خروجی WAV''')
# Correct JS literal newline and regex escapes originating from the Python triple-quoted block.
h.write_text(s)
g=root/'app/build.gradle'
s=g.read_text().replace("versionCode 2; versionName '1.1'","versionCode 3; versionName '1.2'").replace("versionCode 1; versionName '1.0'","versionCode 3; versionName '1.2'")
g.write_text(s)
