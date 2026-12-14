/*
 * Videollamadas familiares: portado de AbueloOS 3.4 (htsecurity/movil-abuelos,
 * commit 6267447) y adaptado a Lazarillo (paquete, nube propia y flag apagado
 * por defecto). AbueloOS es MIT: Copyright (c) 2026 AbueloOS contributors;
 * licencia completa en LICENSES/AbueloOS-MIT.txt de este repo.
 */
package org.lazarillo.os;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.*;
import android.widget.*;
import org.json.JSONObject;

/** A single foreground call. No exported entry, room link, saved media or incoming auto-answer. */
public final class VideoActivity extends Activity {
    private static final String ORIGIN = "https://family-video.invalid";
    private WebView web;
    private PermissionRequest pending;
    private boolean started,owned,ended;
    LinearLayout root;
    TextView stop;
    @Override public boolean onKeyDown(int code,android.view.KeyEvent e){
        if(code==android.view.KeyEvent.KEYCODE_ENDCALL&&stop!=null&&!ended){stop.performClick();return true;}
        return super.onKeyDown(code,e);
    }
    void finished(String text){
        if(ended||isFinishing())return;
        ended=true;stopRing(false);
        if(web!=null)web.setVisibility(android.view.View.GONE);
        stop.setVisibility(android.view.View.GONE);
        root.addView(Lines.text(this,text,24,0xffffffff),new LinearLayout.LayoutParams(-1,0,1));
        TextView back=Lines.button(this,"Volver",0xff16506a,this::leaveScreen);
        root.addView(back);back.setEnabled(false);back.postDelayed(()->back.setEnabled(true),1300);
    }
    private String watching;
    private final Runnable guard=new Runnable(){
        public void run(){
            if(watching==null||isFinishing())return;
            if(CallBell.instance==null||!CallBell.instance.isCurrent(watching)){finish();return;}
            CallBell.ui.postDelayed(this,300);
        }
    };
    void stopRing(boolean decline){
        if(watching!=null&&CallBell.instance!=null&&watching.equals(CallBell.instance.ring))CallBell.instance.clear(decline);
        watching=null;CallBell.ui.removeCallbacks(guard);
    }
    private static final String[] PERMS = {android.Manifest.permission.CAMERA, android.Manifest.permission.RECORD_AUDIO};

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if(!Lines.enabled(this)){finish();return;} // flag apagado: ni cámara ni red
        getWindow().getDecorView().setSystemUiVisibility(8192);
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE
                | android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setOnApplyWindowInsetsListener((v,i)->{
            v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),
                    i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(root);
        String id=getIntent().getStringExtra("line");
        Lines.Line line=Lines.find(this,id);
        if(line==null||CallBell.busy()){finish();return;}
        CallBell.active=true;owned=true;
        try {
            JSONObject cfg=line.config(this);
            String ring=getIntent().getStringExtra("ring");
            if(ring!=null){
                CallBell service=CallBell.instance;
                if(service==null||!service.isCurrent(ring)||!id.equals(service.line)){finish();return;}
                if(android.os.Build.VERSION.SDK_INT>=27){setShowWhenLocked(true);setTurnScreenOn(true);}else getWindow().addFlags(0x00280000);
                if(getSystemService(android.app.KeyguardManager.class).isKeyguardLocked())cfg.put("name","Tu familia");
                cfg.put("ticket",new JSONObject().put("id",ring).put("from",service.from).put("left",service.expires-android.os.SystemClock.elapsedRealtime()));
                cfg.put("answer",getIntent().getBooleanExtra("answer",false));
                watching=ring;CallBell.ui.postDelayed(guard,300);
            }else if(state==null&&getIntent().getBooleanExtra("dial",false)){
                cfg.put("dial",true);getIntent().removeExtra("dial");
            }
            String html=page(this);
            web=new WebView(this);
            root.setBackgroundColor(0xff101b32);
            web.setContentDescription("Videollamada con "+cfg.optString("name","tu familia"));
            root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
            stop=Lines.button(this,"Colgar",0xffb71632,()->{
                if(web==null||ended)return;
                stop.setEnabled(false);
                web.evaluateJavascript("end('Llamada finalizada.')",null);
                stop.postDelayed(()->finished("Llamada finalizada."),950);
            });
            root.addView(stop);cfg.put("nativeButtons",true);
            WebSettings settings=web.getSettings();
            settings.setJavaScriptEnabled(true);
            settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);
            settings.setMediaPlaybackRequiresUserGesture(false);
            web.addJavascriptInterface(new Host(),"VideoHost");
            web.setWebViewClient(new WebViewClient(){
                @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){return true;}
                @Override public void onPageFinished(WebView w,String url){
                    if(!started && web==w && ORIGIN.equals(url.replaceAll("/+$",""))){
                        started=true;
                        w.evaluateJavascript("connect("+cfg+").catch(()=>VideoHost.failed())",null);
                    }
                }
            });
            web.setWebChromeClient(new WebChromeClient(){
                @Override public void onPermissionRequest(PermissionRequest r){
                    if(web==null||isFinishing()||pending!=null||!ORIGIN.equals(r.getOrigin().toString().replaceAll("/+$",""))){
                        r.deny();return;
                    }
                    for(String kind:r.getResources())if(!kind.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
                            && !kind.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE)){r.deny();return;}
                    if(granted()) r.grant(r.getResources());
                    else {pending=r;requestPermissions(PERMS,42);}
                }
                @Override public void onPermissionRequestCanceled(PermissionRequest r){if(pending==r)pending=null;}
            });
            web.loadDataWithBaseURL(ORIGIN+"/",html,"text/html","UTF-8",null);
        } catch(Exception e){failure();}
    }
    private boolean granted(){
        for(String p:PERMS)if(checkSelfPermission(p)!=PackageManager.PERMISSION_GRANTED)return false;
        return true;
    }
    @Override public void onRequestPermissionsResult(int request,String[] perms,int[] result){
        super.onRequestPermissionsResult(request,perms,result);
        if(request==42 && pending!=null){
            PermissionRequest r=pending;pending=null;
            if(granted()&&!isFinishing())r.grant(r.getResources());else r.deny();
        }
    }
    private void failure(){Toast.makeText(this,"No se pudo abrir la videollamada. Vuelve a intentarlo.",Toast.LENGTH_LONG).show();finish();}
    private void leaveScreen(){ if(getIntent().hasExtra("ring")){finish();return;} startActivity(new Intent(this,HomeActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP)); finish(); }
    public final class Host {
        @JavascriptInterface public void picked(){runOnUiThread(()->stopRing(false));}
        @JavascriptInterface public void done(String text){runOnUiThread(()->finished(text));}
        @JavascriptInterface public void leave(){runOnUiThread(VideoActivity.this::leaveScreen);}
        @JavascriptInterface public void retry(){runOnUiThread(VideoActivity.this::recreate);}
        @JavascriptInterface public void failed(){runOnUiThread(VideoActivity.this::failure);}
    }
    @Override public void onBackPressed(){if(ended){leaveScreen();return;}if(web!=null)web.evaluateJavascript("document.getElementById('back').click()",null);else leaveScreen();}
    @Override protected void onStop(){
        super.onStop();
        if(pending!=null||watching!=null)return;
        if(web!=null)web.evaluateJavascript("end('Llamada finalizada.')",null);
        if(!isChangingConfigurations())finish();
    }
    @Override protected void onDestroy(){
        if(web!=null){
            web.removeJavascriptInterface("VideoHost");
            web.removeJavascriptInterface("CallIce");
            if(web.getParent() instanceof android.view.ViewGroup)
                ((android.view.ViewGroup)web.getParent()).removeView(web);
            web.destroy();web=null;
        }
        stopRing(true);if(owned)CallBell.active=false;super.onDestroy();
    }

    static JSONObject options(String code,String base,String anon,String role,String name) throws Exception {
        return new JSONObject().put("role",role).put("name",name)
                .put("key",VideoLineCore.derive(code,"key")).put("channel",VideoLineCore.derive(code,"channel"))
                .put("url","wss"+base.substring(5).replaceAll("/+$","")+
                        "/realtime/v1/websocket?apikey="+Uri.encode(anon)+"&vsn=1.0.0");
    }
    private static String page(Activity a) throws Exception {
            String html;
            try(java.io.InputStream in=a.getResources().openRawResource(R.raw.family_video);
                java.util.Scanner scanner=new java.util.Scanner(in,"UTF-8")) {
                html=scanner.useDelimiter("\\A").next();
            }
            return html;
    }

}
