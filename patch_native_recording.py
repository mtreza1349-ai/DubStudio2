from pathlib import Path
import sys
root=Path(sys.argv[1])
j=root/'app/src/main/java/org/dubstudio/app/MainActivity.java'
s=j.read_text()
def replace(s,a,b):
    if s.count(a)!=1: raise RuntimeError('Unexpected source: '+a[:90])
    return s.replace(a,b,1)
s=replace(s,'    private String saveId;', '''    private android.media.MediaRecorder nativeRecorder;
    private File nativeAudioFile;
    private String nativePermissionId;
    private void clearNativeRecording() {
        if (nativeRecorder != null) {
            try { nativeRecorder.release(); } catch(Exception ignored) {}
            nativeRecorder = null;
        }
        if (nativeAudioFile != null) { nativeAudioFile.delete(); nativeAudioFile = null; }
    }
    private void startNativeRecording(String id) {
        if (nativeRecorder != null) { reply(id,false,"ضبط دیگری در جریان است."); return; }
        clearNativeRecording();
        try {
            nativeAudioFile=File.createTempFile("record-", ".m4a", getCacheDir());
            nativeRecorder = android.os.Build.VERSION.SDK_INT >= 31 ?
                new android.media.MediaRecorder(this) : new android.media.MediaRecorder();
            nativeRecorder.setAudioSource(android.media.MediaRecorder.AudioSource.MIC);
            nativeRecorder.setOutputFormat(android.media.MediaRecorder.OutputFormat.MPEG_4);
            nativeRecorder.setAudioEncoder(android.media.MediaRecorder.AudioEncoder.AAC);
            nativeRecorder.setAudioChannels(1);
            nativeRecorder.setAudioSamplingRate(44100);
            nativeRecorder.setAudioEncodingBitRate(64000);
            nativeRecorder.setOutputFile(nativeAudioFile.getAbsolutePath());
            nativeRecorder.prepare();
            nativeRecorder.start();
            reply(id,true,"OK");
        } catch(Exception e) { clearNativeRecording(); reply(id,false,"ضبط بومی اندروید: "+e); }
    }
    private String saveId;''')
s=replace(s,'    public class Bridge {','''    public class Bridge {
        @JavascriptInterface public void startRecording(String id) {
            runOnUiThread(() -> {
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED) {
                    if(nativePermissionId!=null) { reply(id,false,"درخواست مجوز دیگری در جریان است."); return; }
                    nativePermissionId=id;
                    requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 11);
                } else startNativeRecording(id);
            });
        }
        @JavascriptInterface public void stopRecording(String id) {
            runOnUiThread(() -> {
                if(nativeRecorder==null) { reply(id,false,"ضبط فعال نیست."); return; }
                try {
                    nativeRecorder.stop();
                    nativeRecorder.release(); nativeRecorder=null;
                    long size=nativeAudioFile.length();
                    if(size<500 || size>18*1024*1024) throw new IOException("حجم صوت نامعتبر است؛ ضبط کوتاه‌تری انجام دهید.");
                    reply(id,true,Long.toString(size));
                } catch(Exception e) { clearNativeRecording(); reply(id,false,"توقف ضبط: "+e); }
            });
        }
        @JavascriptInterface public String recordingChunk(int offset) {
            if(nativeAudioFile==null || nativeRecorder!=null || offset<0) return "";
            try(RandomAccessFile f=new RandomAccessFile(nativeAudioFile,"r")) {
                if(offset>=f.length())return "";
                f.seek(offset);
                byte[] bytes=new byte[(int)Math.min(49152,f.length()-offset)];
                f.readFully(bytes);
                return Base64.encodeToString(bytes,Base64.NO_WRAP);
            } catch(Exception e) { return ""; }
        }
        @JavascriptInterface public void releaseRecording() {
            runOnUiThread(() -> { if(nativeRecorder==null) clearNativeRecording(); });
        }
''')
s=replace(s,'        super.onRequestPermissionsResult(code,p,g);','''        super.onRequestPermissionsResult(code,p,g);
        if(code==11 && nativePermissionId!=null) {
            String id=nativePermissionId; nativePermissionId=null;
            if(g.length>0&&g[0]==PackageManager.PERMISSION_GRANTED) startNativeRecording(id);
            else reply(id,false,"مجوز میکروفون داده نشد.");
        }''')
s=replace(s,'    @Override protected void onDestroy() {','''    @Override protected void onStop() {
        if(nativeRecorder!=null) {
            clearNativeRecording();
            if(web!=null) web.evaluateJavascript("window.nativeRecordingInterrupted && window.nativeRecordingInterrupted()",null);
        }
        super.onStop();
    }
    @Override protected void onDestroy() {
        clearNativeRecording();''')
j.write_text(s)
h=root/'app/src/main/assets/index.html'
s=h.read_text()
s=s.replace('🎙️ ضبط مستقیم صدا در مرورگر','🎙️ ضبط مستقیم صدا (اندروید)')
s=replace(s,'    recordBtn.addEventListener("click", async () => {','''    let nativeRecordingBusy = false;
    function resetNativeRecordUI() {
      isRecording=false;
      clearInterval(recordTimer);
      recordBtn.classList.remove("recording");
      recordBtn.innerHTML="<span>🎙️ ضبط مستقیم صدا (اندروید)</span>";
    }
    window.nativeRecordingInterrupted=()=> {
      resetNativeRecordUI();
      setStatus("ضبط با خروج از برنامه متوقف شد.","error");
    };
    recordBtn.addEventListener("click", async () => {
      if(window.DubNative && typeof window.DubNative.startRecording==="function") {
        if(nativeRecordingBusy)return;
        nativeRecordingBusy=true;
        recordBtn.disabled=true;
        try {
          if(isRecording) {
            resetNativeRecordUI();
            const size=Number(await nativeCall("stopRecording"));
            const parts=[];
            try {
              for(let offset=0;offset<size;offset+=49152) {
                const b64=window.DubNative.recordingChunk(offset);
                if(!b64)throw new Error("خواندن فایل ضبط‌شده ناموفق بود.");
                const raw=atob(b64);
                const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
                if(bytes.length!==Math.min(49152,size-offset)) throw new Error("فایل ضبط‌شده ناقص است.");
                parts.push(bytes);
              }
            } finally {window.DubNative.releaseRecording();}
            await processMediaFile(new Blob(parts,{type:"audio/mp4"}));
          } else {
            getApiKey();
            stopDubAudio(); originalPlayer.pause();
            await nativeCall("startRecording");
            clearStatus();
            isRecording=true;recordSeconds=0;
            recordBtn.classList.add("recording");
            recordBtn.textContent="⏹️ توقف و دوبله (۰ ثانیه)";
            recordTimer=setInterval(()=>{
              recordSeconds++;
              recordBtn.textContent="⏹️ توقف و دوبله ("+toFaDigits(recordSeconds)+" ثانیه)";
              if(recordSeconds>=300 && !nativeRecordingBusy)recordBtn.click();
            },1000);
          }
        } catch(e) {resetNativeRecordUI();setStatus("خطای میکروفون: "+e.message,"error");}
        finally {nativeRecordingBusy=false;recordBtn.disabled=false;}
        return;
      }''')
s=replace(s,'      ttsEngineSelect.value = safeGet("dub_tts_engine") || "native";','''      ttsEngineSelect.value = safeGet("dub_tts_engine") || "native";
      for(const el of [sourceLangEl,targetLangEl,textModelSelect,ttsModelSelect,voiceSelect]) {
        const saved=safeGet("dub_"+el.id);
        if([...el.options].some(o=>o.value===saved))el.value=saved;
        el.addEventListener("change",()=>safeSet("dub_"+el.id,el.value));
      }''')
s=replace(s,'      targetLangEl.value = tmp;','''      targetLangEl.value = tmp;
      safeSet("dub_"+sourceLangEl.id,sourceLangEl.value);
      safeSet("dub_"+targetLangEl.id,targetLangEl.value);''')
h.write_text(s)
g=root/'app/build.gradle'
s=g.read_text().replace("versionCode 1; versionName '1.0'","versionCode 2; versionName '1.1'")
g.write_text(s)
