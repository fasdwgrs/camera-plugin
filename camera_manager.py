"""Experimental local companion. No frames leave this machine."""
import json, os, sys, socket, threading, time, tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageTk
import mediapipe as mp
from tracking_math import relative, confidence, fit_alignment, candidates, fuse

ROOT=Path(__file__).resolve().parent
MODEL=ROOT/'pose_landmarker_lite.task'
CONFIG=(Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else ROOT)/'camera_settings.json'
TOKEN=Path(os.environ.get('LOCALAPPDATA', str(Path.home())))/'KineForgeCameraManager'/'bridge.token'
BACKENDS={'DirectShow':cv2.CAP_DSHOW,'Media Foundation':cv2.CAP_MSMF,'Auto':cv2.CAP_ANY}

class Bridge:
    def __init__(self):
        self.pose=None;self.status='Start Camera Manager in KineForge Extensions';self.out=[];self.sent=0
        self.lock=threading.Lock();self.closed=False;self.last_frame=None;self.frame_changed=0
        self.thread=threading.Thread(target=self.loop,daemon=True);self.thread.start()
    def queue(self, obs):
        with self.lock:self.out=(time.monotonic(),obs)
    def loop(self):
        while not self.closed:
            try:
                token=TOKEN.read_text(encoding='utf-8').strip()
                with socket.create_connection(('127.0.0.1',19481),timeout=1) as s:
                    s.settimeout(2)
                    with s.makefile('rwb') as f:
                        while not self.closed:
                            with self.lock:
                                item=self.out;self.out=[]
                            obs=item[1] if item and time.monotonic()-item[0]<.25 else []
                            f.write((json.dumps({'token':token,'observations':obs},allow_nan=False)+'\n').encode());f.flush()
                            line=f.readline(16000)
                            if not line:raise OSError('Disconnected')
                            j=json.loads(line)
                            now=time.monotonic()
                            if j.get('frame') != self.last_frame:
                                self.last_frame=j.get('frame');self.frame_changed=now
                            self.pose=(now,j) if j.get('ok') and now-self.frame_changed<.35 else None
                            self.sent=j.get('sent',0)
                            self.status='Connected to KineForge' if j.get('ok') else j.get('error','No live pose')
                            time.sleep(.11)
            except Exception as e:
                self.pose=None;self.sent=0;self.status='Bridge unavailable: '+str(e)
                time.sleep(.8)

def live_pose(bridge):
    p=bridge.pose
    if not p or time.monotonic()-p[0]>.35:return None
    data=p[1]
    if data.get('simulated') or not data.get('ok'):return None
    joints={j['name']:j for j in data.get('joints',[]) if j.get('valid')}
    if joints.get('Head',{}).get('source')!='HMD':return None
    return joints

class Camera:
    def __init__(self,index,backend,focus_auto,focus_value,width,height):
        self.index=index;self.backend=backend;self.width=width;self.height=height
        self.stop=threading.Event();self.frame=None;self.landmarks=None;self.status='Opening camera...'
        self.focus_request=(focus_auto,focus_value);self.focus_status='';self.alignment=None
        self.worker=threading.Thread(target=self.run,daemon=True);self.worker.start()
    def run(self):
        cap=None
        try:
            cap=cv2.VideoCapture(self.index,BACKENDS[self.backend])
            if not cap.isOpened():raise RuntimeError('Cannot open camera; check index, backend, or other apps.')
            cap.set(cv2.CAP_PROP_FRAME_WIDTH,self.width);cap.set(cv2.CAP_PROP_FRAME_HEIGHT,self.height);cap.set(cv2.CAP_PROP_FPS,30)
            cap.set(cv2.CAP_PROP_BUFFERSIZE,1)
            opts=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL)),
                     running_mode=mp.tasks.vision.RunningMode.VIDEO,num_poses=1,
                     min_pose_detection_confidence=.5,min_pose_presence_confidence=.5,min_tracking_confidence=.5)
            with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as model:
                last_ts=-1;last_infer=0;failures=0
                while not self.stop.is_set():
                    req=self.focus_request
                    if req is not None:
                        self.focus_request=None
                        auto,val=req
                        ok=cap.set(cv2.CAP_PROP_AUTOFOCUS,1 if auto else 0)
                        focus_ok=True if auto else cap.set(cv2.CAP_PROP_FOCUS,val)
                        self.focus_status=('Focus setting sent' if ok and focus_ok else 'Driver did not accept focus control')
                    ok,frame=cap.read()
                    captured=time.monotonic()
                    if not ok:
                        failures+=1;self.landmarks=None
                        if failures>30:raise RuntimeError('Camera stopped sending frames.')
                        time.sleep(.03);continue
                    failures=0
                    if captured-last_infer<.075:continue
                    last_infer=captured
                    rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                    ts=max(last_ts+1,int(captured*1000));last_ts=ts
                    res=model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),ts)
                    if res.pose_world_landmarks:
                        pts=np.array([[p.x,-p.y,-p.z,min(p.visibility if p.visibility is not None else 0,
                             p.presence if p.presence is not None else 1)] for p in res.pose_world_landmarks[0]],float)
                        self.landmarks=(captured,pts)
                        if res.pose_landmarks:
                            h,w=frame.shape[:2]
                            for p in res.pose_landmarks[0]:
                                if (p.visibility or 0)>.55:cv2.circle(frame,(int(p.x*w),int(p.y*h)),3,(60,240,80),-1)
                        self.status='Body detected'
                    else:self.landmarks=None;self.status='No body detected'
                    self.frame=cv2.cvtColor(cv2.resize(frame,(300,170)),cv2.COLOR_BGR2RGB)
        except Exception as e:self.status=str(e);self.landmarks=None
        finally:
            if cap is not None:cap.release()
            self.landmarks=None

class App:
    def __init__(self,root):
        self.root=root;root.title('KineForge Camera Manager • experimental 0.1');root.geometry('1020x700');root.minsize(900,640)
        self.bridge=Bridge();self.slots=[];self.cal=None;self.last_published=0;self.last_frames=None;self.scan_result=None;self.scanning=False
        try:self.saved=json.loads(CONFIG.read_text(encoding='utf-8'))
        except Exception:self.saved={}
        self.arm=tk.BooleanVar(value=False);self.knees=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value='Connect KineForge first.')
        self.note=tk.StringVar(value='Start one camera at a time. Align every camera separately.')
        ttk.Label(root,text='Camera Manager',font=('Segoe UI',19,'bold')).pack(anchor='w',padx=14,pady=(12,3))
        ttk.Label(root,text='Local camera previews, focus and per-camera alignment. No video is sent to the plugin.').pack(anchor='w',padx=14)
        panel=ttk.Frame(root);panel.pack(fill='both',expand=True,padx=10,pady=10)
        for i in range(3):
            panel.columnconfigure(i,weight=1);self.add_slot(panel,i)
        bar=ttk.Frame(root);bar.pack(fill='x',padx=14)
        ttk.Checkbutton(bar,text='Send body tracking to KineForge',variable=self.arm,command=self.on_arm).pack(side='left')
        ttk.Checkbutton(bar,text='Include knees and chest',variable=self.knees).pack(side='left',padx=14)
        ttk.Button(bar,text='Stop all',command=self.stop_all).pack(side='right')
        ttk.Button(bar,text='Find cameras',command=self.scan).pack(side='right',padx=8)
        ttk.Label(root,textvariable=self.status,wraplength=950).pack(anchor='w',padx=14,pady=6)
        ttk.Label(root,textvariable=self.note,wraplength=950).pack(anchor='w',padx=14,pady=(0,12))
        root.protocol('WM_DELETE_WINDOW',self.close);root.after(100,self.tick)
    def add_slot(self,parent,i):
        f=ttk.LabelFrame(parent,text=['Camera 1 • LifeCam','Camera 2 • phone','Camera 3 • tablet'][i]);f.grid(row=0,column=i,sticky='nsew',padx=4)
        saved=self.saved.get(str(i),{})
        index=tk.StringVar(value=saved.get('index',str(i)));backend=tk.StringVar(value=saved.get('backend','DirectShow'));res=tk.StringVar(value=saved.get('res','640x480'))
        auto=tk.BooleanVar(value=saved.get('auto',i!=0));focus=tk.DoubleVar(value=saved.get('focus',40))
        ttk.Label(f,text='Camera index').pack(anchor='w',padx=8,pady=(8,0))
        ttk.Spinbox(f,from_=0,to=15,textvariable=index,width=8).pack(anchor='w',padx=8)
        ttk.Label(f,text='Capture backend').pack(anchor='w',padx=8,pady=(8,0))
        ttk.Combobox(f,textvariable=backend,values=list(BACKENDS),state='readonly').pack(fill='x',padx=8)
        ttk.Combobox(f,textvariable=res,values=['640x480','1280x720','1920x1080'],state='readonly').pack(fill='x',padx=8,pady=6)
        s=dict(index=index,backend=backend,res=res,auto=auto,focus=focus,cam=None,img=None,stamp=None)
        buttons=ttk.Frame(f);buttons.pack(fill='x',padx=8)
        ttk.Button(buttons,text='Start',command=lambda:self.start(i)).pack(side='left')
        ttk.Button(buttons,text='Stop',command=lambda:self.stop(i)).pack(side='left')
        ttk.Checkbutton(f,text='Autofocus',variable=auto).pack(anchor='w',padx=8,pady=(8,0))
        # Driver focus units vary. Direct LifeCam often uses tens of units.
        ttk.Scale(f,from_=0,to=255,variable=focus).pack(fill='x',padx=8)
        ttk.Button(f,text='Apply focus',command=lambda:self.apply_focus(i)).pack(fill='x',padx=8,pady=4)
        preview=ttk.Label(f,text='Camera off',anchor='center');preview.pack(fill='both',expand=True,padx=3,pady=4);s['preview']=preview
        label=ttk.Label(f,text='Not aligned',wraplength=290);label.pack(fill='x',padx=8);s['label']=label
        ttk.Button(f,text='Align (3s + 8s)',command=lambda:self.begin_align(i)).pack(fill='x',padx=8,pady=8)
        self.slots.append(s)
    def scan(self):
        if self.scanning:return
        if any(s['cam'] and s['cam'].worker.is_alive() for s in self.slots):
            messagebox.showinfo('Find cameras','Stop all cameras first.');return
        self.scanning=True;self.note.set('Searching camera indices 0–5 (DirectShow and Media Foundation)...')
        def work():
            result=[]
            for backend in ('DirectShow','Media Foundation'):
                ids=[]
                for i in range(6):
                    cap=None
                    try:
                        cap=cv2.VideoCapture(i,BACKENDS[backend])
                        if cap.isOpened():ids.append(str(i))
                    except Exception:pass
                    finally:
                        if cap is not None:cap.release()
                result.append(backend+': '+(', '.join(ids) if ids else 'none'))
            self.scan_result=' | '.join(result)+' · Select an index and verify the preview. Indices may represent the same physical camera across backends.'
        threading.Thread(target=work,daemon=True).start()
    def start(self,i):
        if self.scanning:return
        s=self.slots[i]
        if s['cam'] is not None and s['cam'].worker.is_alive():return
        try:
            idx=int(s['index'].get());backend=s['backend'].get();w,h=map(int,s['res'].get().split('x'))
            if idx<0 or idx>15:raise ValueError('Index must be 0–15')
            if any(z['cam'] and z['cam'].worker.is_alive() and z['cam'].index==idx for z in self.slots):raise ValueError('Index already active; select a different camera.')
        except ValueError as e:messagebox.showerror('Camera',str(e));return
        self.arm.set(False);self.bridge.queue([])
        s['cam']=Camera(idx,backend,s['auto'].get(),round(s['focus'].get()),w,h);s['stamp']=None
    def stop(self,i):
        s=self.slots[i];c=s['cam']
        self.arm.set(False);self.bridge.queue([])
        if c:c.stop.set();c.alignment=None
        if self.cal and self.cal['i']==i:self.cal=None
    def stop_all(self):
        for i in range(3):self.stop(i)
    def apply_focus(self,i):
        s=self.slots[i]
        if s['cam']:s['cam'].focus_request=(s['auto'].get(),round(s['focus'].get()))
    def begin_align(self,i):
        c=self.slots[i]['cam'];j=live_pose(self.bridge)
        if not c or not c.worker.is_alive() or not j:
            messagebox.showinfo('Alignment','Start the camera, SteamVR and the KineForge plugin first.');return
        self.arm.set(False);self.bridge.queue([]);c.alignment=None
        self.cal=dict(i=i,start=time.monotonic()+3,src=[],dst=[],last=None)
        self.note.set('Get ready! Keep your whole body visible, then move both controllers slowly in different directions.')
    def on_arm(self):
        if self.arm.get() and not any(s['cam'] and s['cam'].alignment for s in self.slots):
            self.arm.set(False);messagebox.showinfo('Tracking','Align at least one camera first.')
        if not self.arm.get():self.bridge.queue([])
    def tick(self):
        now=time.monotonic();j=live_pose(self.bridge)
        if self.scan_result is not None:
            self.note.set(self.scan_result);self.scan_result=None;self.scanning=False
        for i,s in enumerate(self.slots):
            c=s['cam']
            if c:
                if c.frame is not None and c.worker.is_alive():
                    s['img']=ImageTk.PhotoImage(Image.fromarray(c.frame));s['preview'].configure(image=s['img'],text='')
                elif not c.worker.is_alive():s['preview'].configure(image='',text='Camera stopped')
                align=f'Aligned: {c.alignment[2]*100:.1f} cm error' if c.alignment else 'Not aligned'
                s['label'].configure(text=f'{c.status}\n{c.focus_status}\n{align}')
        if self.cal:
            a=self.cal;c=self.slots[a['i']]['cam'];elapsed=now-a['start']
            if elapsed<0:self.note.set(f'Alignment starts in {-elapsed:.0f} seconds.')
            elif elapsed<8:
                self.note.set(f'Aligning: move both controllers slowly. {8-elapsed:.1f}s remaining · {len(a["src"])} samples')
                item=c.landmarks if c else None
                if item and j and item[0]!=a['last'] and now-item[0]<.30:
                    a['last']=item[0];lm=item[1]
                    if confidence(lm,(2,5))>=.3 and confidence(lm,(15,16))>=.7 and all(j.get(n,{}).get('source')=='Controller' for n in ('LeftHand','RightHand')):
                        rel=relative(lm)
                        head=np.asarray(j['Head']['position'])
                        a['src'].extend([rel[15],rel[16]])
                        a['dst'].extend([np.asarray(j['LeftHand']['position'])-head,np.asarray(j['RightHand']['position'])-head])
            else:
                try:
                    c.alignment=fit_alignment(a['src'],a['dst'])
                    self.note.set(f'Camera {a["i"]+1} aligned. Start/align other cameras, then enable tracking.')
                except Exception as e:self.note.set('Alignment failed: '+str(e))
                self.cal=None
        sent=0
        if self.arm.get() and j and not self.cal:
            active=[];stamps=[]
            for s in self.slots:
                c=s['cam'];item=c.landmarks if c else None
                if c and c.alignment and item and now-item[0]<.35:
                    active.append(candidates(item[1],c.alignment,j['Head']['position']));stamps.append(item[0])
            stamp=tuple(stamps)
            if active and stamp!=self.last_frames:
                obs=fuse(active)
                if not self.knees.get():obs=[o for o in obs if o['joint'] not in ('Chest','LeftKnee','RightKnee')]
                self.bridge.queue(obs);sent=len(obs);self.last_frames=stamp
            elif not active:self.bridge.queue([])
        else:
            self.bridge.queue([]);self.last_frames=None
        self.status.set(f'{self.bridge.status} | {"LIVE headset" if j else "No live headset pose"} | {"Tracking enabled" if self.arm.get() else "Preview only"} | Last accepted: {self.bridge.sent} joints')
        self.root.after(100,self.tick)
    def close(self):
        self.stop_all();self.bridge.closed=True
        try:CONFIG.write_text(json.dumps({str(i):{k:s[k].get() for k in ('index','backend','res','auto','focus')} for i,s in enumerate(self.slots)},indent=2),encoding='utf-8')
        except Exception:pass
        self.root.destroy()

if __name__=='__main__':
    if not MODEL.exists():raise SystemExit('Missing pose model. Extract the entire package first.')
    if '--self-test' in sys.argv:
        opts=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL)), running_mode=mp.tasks.vision.RunningMode.IMAGE)
        with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as model:
            model.detect(mp.Image(image_format=mp.ImageFormat.SRGB,data=np.zeros((256,256,3),dtype=np.uint8)))
        print('Bundled MediaPipe model and inference OK')
        raise SystemExit(0)
    root=tk.Tk();App(root);root.mainloop()
