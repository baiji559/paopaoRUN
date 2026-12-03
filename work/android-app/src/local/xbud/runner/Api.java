package local.xbud.runner;
import android.content.*;import org.json.*;import java.net.*;import java.io.*;
public final class Api {
 public static String token(Context c){return c.getSharedPreferences("connection",0).getString("token","");}
 public static JSONObject call(Context c,String path,JSONObject data)throws Exception{
  HttpURLConnection h=(HttpURLConnection)new URL("http://127.0.0.1:38261"+path).openConnection();h.setConnectTimeout(3500);h.setReadTimeout(12000);h.setRequestProperty("X-Xbud-Token",token(c));
  try{if(data!=null){h.setRequestMethod("POST");h.setDoOutput(true);h.setRequestProperty("Content-Type","application/json; charset=utf-8");byte[] bytes=data.toString().getBytes("UTF-8");h.setFixedLengthStreamingMode(bytes.length);try(OutputStream s=h.getOutputStream()){s.write(bytes);}}
   int code=h.getResponseCode();InputStream in=code<400?h.getInputStream():h.getErrorStream();ByteArrayOutputStream b=new ByteArrayOutputStream();byte[] buf=new byte[4096];int n;while(in!=null&&(n=in.read(buf))!=-1){b.write(buf,0,n);if(b.size()>1048576)throw new IOException("响应过大");}JSONObject result=new JSONObject(b.toString("UTF-8"));if(code>=400)throw new IOException(result.optString("error","连接失败"));return result;
  }finally{h.disconnect();}
 }
}
