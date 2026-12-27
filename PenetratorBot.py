# -*- coding: utf-8 -*-
"""External Penetrator screen assistant. No process access or game hooks."""
import ctypes as C
from ctypes import wintypes as W
from collections import deque
import json
import sys
import time
import tkinter as tk
from tkinter import ttk
from pathlib import Path

import numpy as np
from screen_capture import MONITORS,grab,u
from vision import Vision,delta,lane
from planner import Planner

BASE=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent
CONFIG=BASE/"settings.json"
DEFAULT={"monitor":0,"rail":[638/1920,262/1080,1282/1920,906/1080],
         "lanes":5,"tap_ms":52,"move_gap_ms":68,"shot_gap_ms":235,
         "direction":0}
KEYS={"A":0x41,"D":0x44,"SPACE":0x20}

class KEYBDINPUT(C.Structure):
    _fields_=[("wVk",W.WORD),("wScan",W.WORD),("dwFlags",W.DWORD),
              ("time",W.DWORD),("dwExtraInfo",C.c_size_t)]
class MOUSEINPUT(C.Structure):
    _fields_=[("dx",W.LONG),("dy",W.LONG),("mouseData",W.DWORD),
              ("dwFlags",W.DWORD),("time",W.DWORD),("dwExtraInfo",C.c_size_t)]
class HARDWAREINPUT(C.Structure):
    _fields_=[("uMsg",W.DWORD),("wParamL",W.WORD),("wParamH",W.WORD)]
class INPUTUNION(C.Union):
    _fields_=[("ki",KEYBDINPUT),("mi",MOUSEINPUT),("hi",HARDWAREINPUT)]
class INPUT(C.Structure):
    _fields_=[("type",W.DWORD),("data",INPUTUNION)]

u.SendInput.argtypes=[W.UINT,C.POINTER(INPUT),C.c_int]
u.SendInput.restype=W.UINT
u.MapVirtualKeyW.argtypes=[W.UINT,W.UINT];u.MapVirtualKeyW.restype=W.UINT
u.GetForegroundWindow.restype=W.HWND
u.GetWindowTextW.argtypes=[W.HWND,W.LPWSTR,C.c_int]
u.GetWindowTextW.restype=C.c_int
u.GetAsyncKeyState.argtypes=[C.c_int];u.GetAsyncKeyState.restype=C.c_short

def foreground():
    hwnd=u.GetForegroundWindow()
    buf=C.create_unicode_buffer(512)
    if hwnd:u.GetWindowTextW(hwnd,buf,512)
    return hwnd,buf.value

def game_title(title):
    s=title.lower()
    return ("grand theft auto" in s or "gta v" in s or "gta5" in s or "gta online" in s)

def send_key(name,up=False):
    sc=u.MapVirtualKeyW(KEYS[name],0)
    item=INPUT()
    item.type=1
    item.data.ki=KEYBDINPUT(0,sc,0x0008|(0x0002 if up else 0),0,0)
    if u.SendInput(1,C.byref(item),C.sizeof(item))!=1:
        raise RuntimeError("Windows did not accept the key event")

def load_config():
    try:
        data=json.loads(CONFIG.read_text(encoding="utf-8"))
        d={**DEFAULT,**data}
        d["shot_gap_ms"]=max(235,int(d["shot_gap_ms"]))
        return d
    except Exception:
        return DEFAULT.copy()

class App:
    def __init__(self,root):
        self.root=root
        self.c=load_config()
        self.active=False;self.hwnd=None;self.pressed=None;self.key_up_at=0.
        self.motion=None;self.next_move=0.;self.next_shot=0.
        self.dir=int(self.c.get("direction",0));self.no_player=0
        self.shots=0;self.moves=0;self.bad_lane=0;self.missed_moves=0;self.last_target=None
        self.last_frame=None;self.last_player=None;self.last_enemies=[]
        self.last_update=0.;self.last_capture=0.;self.keys={}
        self.planner=Planner(int(self.c["lanes"]))
        self.trace=deque(maxlen=1600)
        self.trace_start=0.
        self.status=tk.StringVar(value="Пауза. Открой Penetrator и нажми F8.")
        self.monitor=tk.StringVar(value=str(self.c["monitor"]))
        self.lanes=tk.StringVar(value=str(self.c["lanes"]))
        self.tap=tk.StringVar(value=str(self.c["tap_ms"]))
        self.gap=tk.StringVar(value=str(self.c["move_gap_ms"]))
        self.fire=tk.StringVar(value=str(self.c["shot_gap_ms"]))
        self.info=tk.StringVar(value="")
        self.root.title("Penetrator Bot — экранный режим")
        self.root.geometry("620x410")
        panel=ttk.Frame(root,padding=16);panel.pack(fill="both",expand=True)
        ttk.Label(panel,text="PENETRATOR  /  SCREEN BOT",font=("Segoe UI",15,"bold")).pack(anchor="w")
        ttk.Label(panel,text="F8 — старт/пауза   •   F9 — аварийная остановка   •   F7 — калибровка").pack(anchor="w",pady=(7,12))
        ttk.Label(panel,textvariable=self.status,wraplength=570,font=("Segoe UI",11,"bold")).pack(anchor="w",pady=6)
        form=ttk.Frame(panel);form.pack(fill="x",pady=6)
        for i,(label,var) in enumerate([("Монитор",self.monitor),("Позиций на стороне",self.lanes),
                                         ("Нажатие, мс",self.tap),("Пауза движения, мс",self.gap),
                                         ("Пауза выстрела, мс",self.fire)]):
            ttk.Label(form,text=label).grid(row=i,column=0,sticky="w",pady=3)
            ttk.Entry(form,textvariable=var,width=12).grid(row=i,column=1,sticky="w",padx=8)
        buttons=ttk.Frame(panel);buttons.pack(fill="x",pady=8)
        ttk.Button(buttons,text="Сохранить настройки",command=self.save_from_ui).pack(side="left")
        ttk.Button(buttons,text="Калибровка через 3 с",command=self.schedule_cal).pack(side="left",padx=6)
        ttk.Button(buttons,text="Сброс направления",command=self.reset_dir).pack(side="left")
        ttk.Label(panel,textvariable=self.info,wraplength=570).pack(anchor="w",pady=8)
        ttk.Label(panel,text="Используется видимый экран. Запуск только при активном окне GTA; потеря фокуса останавливает бота.",wraplength=575).pack(anchor="w")
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.make_vision()
        self.root.after(25,self.tick)

    def make_vision(self):
        idx=max(0,min(len(MONITORS)-1,int(self.c["monitor"])))
        mx,my,mw,mh,_=MONITORS[idx]
        a,b,d,e=self.c["rail"]
        x0,y0,x1,y1=round(a*mw),round(b*mh),round(d*mw),round(e*mh)
        if x1-x0<100 or y1-y0<100:
            raise ValueError("Неверные границы поля")
        pad=round((x1-x0)*.14)
        l=max(0,x0-pad);t=max(0,y0-pad);r=min(mw,x1+pad);bt=min(mh,y1+pad)
        self.region=(mx+l,my+t,r-l,bt-t)
        self.vision=Vision(r-l,bt-t,(x0-l,y0-t,x1-l,y1-t))

    def save_from_ui(self):
        try:
            d=dict(self.c)
            d.update(monitor=int(self.monitor.get()),lanes=int(self.lanes.get()),
                     tap_ms=int(self.tap.get()),move_gap_ms=int(self.gap.get()),
                     shot_gap_ms=int(self.fire.get()),direction=self.dir)
            if not (0<=d["monitor"]<len(MONITORS) and 3<=d["lanes"]<=16 and
                    20<=d["tap_ms"]<=150 and 25<=d["move_gap_ms"]<=500 and 235<=d["shot_gap_ms"]<=800):
                raise ValueError("Настройки вне допустимых границ")
            self.stop("Настройки сохранены. F8 — старт.")
            self.c=d;self.make_vision()
            CONFIG.write_text(json.dumps(self.c,indent=2),encoding="utf-8")
        except Exception as e:self.status.set(str(e))

    def reset_dir(self):
        self.stop("Направление сброшено. Будет определено при следующем запуске.")
        self.dir=0;self.c["direction"]=0
        CONFIG.write_text(json.dumps(self.c,indent=2),encoding="utf-8")

    def release(self):
        if self.pressed:
            name=self.pressed;self.pressed=None
            try:send_key(name,True)
            except Exception:pass

    def press(self,name,now,ms):
        if not self.active or foreground()[0]!=self.hwnd or self.pressed:
            return False
        # Ensure a successful key-down is always followed by key-up.
        self.pressed=name
        try:send_key(name)
        except Exception:
            self.release();raise
        # A capture/detection pass can consume much of a frame. Time the
        # physical key press from SendInput, not from the pre-capture clock.
        self.key_up_at=time.monotonic()+ms/1000
        return True

    def stop(self,reason):
        was_active=self.active
        self.release();self.active=False;self.hwnd=None
        self.motion=None;self.no_player=0
        self.status.set(reason)
        if was_active:
            try:
                # Numeric diagnostics only, no screenshots/process memory.
                data={"reason":reason,"moves":self.moves,"shots":self.shots,
                      "settings":self.c,"events":list(self.trace)}
                (BASE/"diagnostics_last.json").write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
            except OSError:
                pass

    def toggle(self):
        if self.active:
            self.stop("Пауза (F8).")
            return
        hwnd,title=foreground()
        if not hwnd or not game_title(title):
            self.status.set("Старт отклонён: сначала переключись на окно GTA.")
            return
        self.hwnd=hwnd;self.active=True;self.motion=None
        self.next_move=self.next_shot=0.;self.no_player=0;self.bad_lane=0;self.missed_moves=0
        self.planner=Planner(int(self.c["lanes"]))
        self.trace.clear();self.trace_start=time.monotonic()
        self.moves=0;self.shots=0
        self.status.set("Работаю. F8 — пауза, F9 — остановка.")

    def schedule_cal(self):
        self.stop("Переключись в игру. Снимок через 3 секунды.")
        self.root.after(3000,self.calibrate)

    def calibrate(self):
        self.stop("Калибровка.")
        try:
            idx=int(self.monitor.get())
            mx,my,mw,mh,_=MONITORS[idx]
            raw=np.frombuffer(grab(mx,my,mw,mh),dtype=np.uint8).reshape(mh,mw,4)
            step=max(1,int(np.ceil(mw/1100)))
            rgb=np.ascontiguousarray(raw[::step,::step,2::-1])
            h,w=rgb.shape[:2]
            img=tk.PhotoImage(data=f"P6\n{w} {h}\n255\n".encode()+rgb.tobytes(),format="PPM")
            dialog=tk.Toplevel(self.root)
            dialog.title("Щёлкни по верхнему левому и нижнему правому углам красной рамки")
            ttk.Label(dialog,text="Выбери центры линий ВНЕШНЕЙ красной квадратной рамки, не края монитора.").pack()
            canvas=tk.Canvas(dialog,width=w,height=h,highlightthickness=0)
            canvas.pack();canvas.create_image(0,0,image=img,anchor="nw")
            canvas.image=img
            points=[]
            def click(ev):
                points.append((ev.x,ev.y))
                canvas.create_oval(ev.x-5,ev.y-5,ev.x+5,ev.y+5,outline="cyan",width=2)
                if len(points)==2:
                    (a,b),(d,e)=points
                    a,d=sorted((a,d));b,e=sorted((b,e))
                    if d-a<100/step or e-b<100/step:
                        points.clear();return
                    self.c["monitor"]=idx
                    self.c["rail"]=[a*step/mw,b*step/mh,d*step/mw,e*step/mh]
                    self.make_vision()
                    CONFIG.write_text(json.dumps(self.c,indent=2),encoding="utf-8")
                    dialog.destroy()
                    self.status.set("Калибровка готова. Вернись в игру, нажми F8.")
            canvas.bind("<Button-1>",click)
            dialog.lift();dialog.focus_force()
        except Exception as e:self.status.set(f"Ошибка калибровки: {e}")

    def hotkeys(self):
        for vk,handler in [(0x76,self.calibrate),(0x77,self.toggle),(0x78,lambda:self.stop("Аварийная остановка (F9)."))]:
            down=bool(u.GetAsyncKeyState(vk)&0x8000)
            if down and not self.keys.get(vk):handler()
            self.keys[vk]=down

    def process(self,now):
        if foreground()[0]!=self.hwnd:
            self.stop("Пауза: окно GTA потеряло фокус.")
            return
        if self.pressed and now>=self.key_up_at:
            self.release()
        if now-self.last_capture<.035:return
        self.last_capture=now
        x,y,w,h=self.region
        frame=np.frombuffer(grab(x,y,w,h),dtype=np.uint8).reshape(h,w,4)
        player,enemies=self.vision.detect(frame,int(self.c["lanes"]))
        self.last_frame=frame;self.last_player=player;self.last_enemies=enemies
        lanes=int(self.c["lanes"])
        now=time.monotonic()
        tracks=self.planner.update(enemies,now)
        event={"t":round(now-self.trace_start,3),
               "player":round(player.phase,3) if player else None,
               "raw":[[round(e.phase,3),round(e.rho,3)] for e in enemies],
               "targets":[[t.id,round(t.phase,3),round(t.rho,3),t.stage,t.shots,
                           t.attempts,round(now-t.fired_at,3) if t.attempts else None] for t in tracks],
               "rescues":self.planner.rescues,
               "lock":self.planner.locked_lane,"held":self.pressed}
        self.trace.append(event)
        if player is None:
            self.no_player+=1
            if self.no_player>=10:
                self.stop("Красный игрок не найден. Проверь калибровку или состояние игры.")
            return
        self.no_player=0
        p=lane(player.phase,lanes)
        if abs(delta(p,player.phase)) > .075:
            self.bad_lane+=1
            if self.bad_lane>=12:
                self.stop("Не сходится сетка позиций. Проверь число позиций или границы поля.")
            return
        self.bad_lane=0
        if self.motion:
            old,key,deadline=self.motion
            drift=delta(old,p)
            if abs(drift)>.5/lanes:
                # Infer actual clockwise direction from visible movement.
                newdir=(1 if drift>0 else -1)*(1 if key=="D" else -1)
                self.dir=newdir
                self.c["direction"]=newdir
                self.motion=None
                self.missed_moves=0
            elif now>=deadline:
                self.motion=None
                self.missed_moves+=1
                if self.missed_moves>=5:
                    self.stop("Пять нажатий без видимого движения. Проверь управление, длительность или режим окна.")
                    return
            else:
                return
        target=self.planner.choose(player.phase,now,(self.c["tap_ms"]+self.c["move_gap_ms"])/1000)
        event["selected"]=target.id if target else None
        event["lock"]=self.planner.locked_lane
        event["slots_free"]=self.planner.can_shoot(now)
        if now-self.last_update>.25:
            pending=sum(t.shots>0 for t in tracks)
            self.info.set(f"Игрок: {p:.2f}   |   Целей: {len(enemies)}   |   Атаковано: {pending}   |   "
                          f"Шагов: {self.moves}   |   Выстрелов: {self.shots}   |   "
                          f"D: {'по часовой' if self.dir==1 else 'против часовой' if self.dir==-1 else '?'}")
            self.last_update=now
        if target is None or self.pressed:
            return
        goal=lane(target.phase,lanes)
        if abs(delta(goal,target.phase))>.095:
            return
        distance=delta(p,goal)
        if abs(distance)<.5/lanes:
            if now>=self.next_shot and self.planner.can_shoot(now):
                if self.press("SPACE",now,45):
                    now=time.monotonic()
                    self.shots+=1
                    self.planner.record_shot(target,now)
                    event["action"]=["shot",target.id]
                    self.next_shot=now+max(235,self.c["shot_gap_ms"])/1000
            return
        if now<self.next_move:return
        key="D" if not self.dir or (distance>0)==(self.dir>0) else "A"
        if self.press(key,now,self.c["tap_ms"]):
            now=time.monotonic()
            self.moves+=1
            self.motion=(p,key,now+max(.23,(self.c["tap_ms"]+self.c["move_gap_ms"])/1000))
            self.next_move=now+(self.c["tap_ms"]+self.c["move_gap_ms"])/1000
            event["action"]=["move",key,target.id]

    def tick(self):
        try:
            self.hotkeys()
            if self.active:self.process(time.monotonic())
        except Exception as e:self.stop(f"Остановлено: {type(e).__name__}: {e}")
        self.root.after(15,self.tick)

    def close(self):
        self.stop("Выход.")
        self.root.destroy()


if __name__=="__main__":
    if "--self-test" in sys.argv:
        assert int(np.array([1, 2, 3]).sum()) == 6
        tk.Tcl().eval("info patchlevel")
        sys.exit(0)
    root=tk.Tk()
    app=App(root)
    root.mainloop()
