using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using System.Diagnostics;

class CameraBridge {
    const int Port = 19481;
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 16384 };
    static readonly HashSet<string> Allowed = new HashSet<string> {"Hips","Chest","LeftKnee","RightKnee","LeftAnkle","RightAnkle","LeftFoot","RightFoot"};
    static StreamReader br; static StreamWriter bw;
    static Dictionary<string,object> Obj(string s) { return Json.Deserialize<Dictionary<string,object>>(s); }
    static Dictionary<string,object> Call(Dictionary<string,object> d) {
        bw.WriteLine(Json.Serialize(d)); string line=br.ReadLine();
        if(line==null) throw new IOException("KineForge disconnected"); return Obj(line);
    }
    static Dictionary<string,object> Cmd(string s) { return new Dictionary<string,object>{{"cmd",s}}; }
    static bool Ok(Dictionary<string,object> d) { return d.ContainsKey("ok") && d["ok"] is bool && (bool)d["ok"]; }
    static void Main() {
        string pipe=Environment.GetEnvironmentVariable("KF_PLUGIN_PIPE");
        if(String.IsNullOrEmpty(pipe)) { Console.Error.WriteLine("Start through KineForge Extensions."); return; }
        string folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"KineForgeCameraManager");
        Directory.CreateDirectory(folder); string tokenPath=Path.Combine(folder,"bridge.token");
        byte[] bytes=new byte[32]; using(var rng=RandomNumberGenerator.Create()) rng.GetBytes(bytes);
        string token=Convert.ToBase64String(bytes); var listener=new TcpListener(IPAddress.Loopback,Port); bool ownToken=false;
        try {
            using(var p=new NamedPipeClientStream(".",pipe,PipeDirection.InOut)) {
                p.Connect(8000); br=new StreamReader(p,new UTF8Encoding(false)); bw=new StreamWriter(p,new UTF8Encoding(false)){AutoFlush=true};
                if(!Ok(Call(Cmd("hello")))) throw new Exception("Plugin handshake failed");
                listener.Server.ExclusiveAddressUse=true; listener.Start(); File.WriteAllText(tokenPath,token,new UTF8Encoding(false)); ownToken=true;
                Console.WriteLine("Local camera bridge ready");
                var clock=Stopwatch.StartNew(); long last=-1000; string previousFrame=null; long lastFrameClock=-1000;
                while(true) {
                    using(var client=listener.AcceptTcpClient()) {
                        client.ReceiveTimeout=3000; client.SendTimeout=3000; client.NoDelay=true;
                        try { using(var stream=client.GetStream()) using(var rd=new StreamReader(stream,new UTF8Encoding(false))) using(var wr=new StreamWriter(stream,new UTF8Encoding(false)){AutoFlush=true}) {
                            while(true) {
                                // Read bounded line to avoid oversized local requests.
                                var sb=new StringBuilder(); int ch; while((ch=rd.Read())!=-1 && ch!='\n') { if(sb.Length>=12000) throw new IOException("Request too large"); sb.Append((char)ch); }
                                if(ch==-1) break; var req=Obj(sb.ToString());
                                if(!req.ContainsKey("token") || !String.Equals(req["token"] as string,token,StringComparison.Ordinal)) break;
                                if(clock.ElapsedMilliseconds-last<85) { wr.WriteLine("{\"ok\":false,\"error\":\"rate limited\"}"); continue; }
                                last=clock.ElapsedMilliseconds; var pose=Call(Cmd("readPose")); int sent=0;
                                string frame=pose.ContainsKey("frame")?Convert.ToString(pose["frame"]):null; if(frame!=null && frame!=previousFrame){previousFrame=frame;lastFrameClock=clock.ElapsedMilliseconds;}
                                bool live=clock.ElapsedMilliseconds-lastFrameClock<350 && Ok(pose) && pose.ContainsKey("simulated") && !Convert.ToBoolean(pose["simulated"]); bool head=false;
                                if(live && pose.ContainsKey("joints")) foreach(object raw in (IEnumerable)pose["joints"]) { var j=raw as Dictionary<string,object>; if(j!=null && (string)j["name"]=="Head" && (string)j["source"]=="HMD" && Convert.ToBoolean(j["valid"])) head=true; }
                                if(head && req.ContainsKey("observations")) {
                                    foreach(object raw in (IEnumerable)req["observations"]) {
                                        if(sent>=8) break; var o=raw as Dictionary<string,object>; if(o==null || !o.ContainsKey("joint") || !Allowed.Contains(o["joint"] as string) || !o.ContainsKey("position") || !o.ContainsKey("confidence")) continue;
                                        var enumerable=o["position"] as IEnumerable; if(enumerable==null || o["position"] is string) continue; var a=new ArrayList(); foreach(object v in enumerable) a.Add(v); if(a.Count!=3) continue; bool good=true; foreach(object v in a){double x=Convert.ToDouble(v); if(Double.IsNaN(x)||Double.IsInfinity(x)||Math.Abs(x)>30) good=false;}
                                        double cf=Convert.ToDouble(o["confidence"]); if(!good||Double.IsNaN(cf)||cf<0.55||cf>0.85)continue;
                                        var request=new Dictionary<string,object>{{"cmd","submitObservation"},{"joint",o["joint"]},{"position",a},{"confidence",cf},{"source","tracker"}};
                                        if(Ok(Call(request)))sent++;
                                    }
                                }
                                pose["sent"]=sent; wr.WriteLine(Json.Serialize(pose));
                            }
                        }} catch(IOException){} catch(SocketException){} catch(Exception e){Console.Error.WriteLine("Camera client: "+e.Message);}
                    }
                }
            }
        } catch(Exception e){Console.Error.WriteLine(e.Message);} finally{listener.Stop(); if(ownToken && File.Exists(tokenPath) && File.ReadAllText(tokenPath)==token)File.Delete(tokenPath);}
    }
}
