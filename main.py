"""ImageShop desktop application. All Tk calls run on the UI thread."""
from __future__ import annotations
import sys
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog
from dataclasses import dataclass, replace
from threading import Thread
from queue import SimpleQueue, Empty

from PIL import Image, ImageTk, ImageFilter
from image_io import read_image, decode, export_image, needs_worker, FORMATS
import operations as op
import portrait
from tools_ui import TOOLS
from workspace import Workspace
from artwork import PAPER, icon
from panels import Settings, BACKGROUNDS
from painting import Painting


def entry_level():
    if (os.cpu_count() or 1)<=4:
        return True
    if sys.platform=="win32":
        import ctypes as c
        # MEMORYSTATUSEX starts with two DWORDs followed by seven DWORDLONGs.
        info=(c.c_uint64*8)()
        info[0]=c.sizeof(info)
        if c.windll.kernel32.GlobalMemoryStatusEx(c.byref(info)):
            return info[1]<=4*1024**3 or info[2]<1024**3
    return False


@dataclass(frozen=True)
class Base:
    """Source pixels of a replaceable option, without links to older steps."""
    image: Image.Image
    fmt: str
    dpi: int | None
    layer: Image.Image | None
    data: bytes | None = None


@dataclass(eq=False)
class State:
    image: Image.Image
    fmt: str
    data: bytes | None = None
    dpi: int | None = None
    layer: Image.Image | None = None
    family: str = ""
    choice: object = None
    base: Base | None = None
    before: State | None = None

    def snapshot(self):
        # Crop and paint may each be restored. Bound references when alternating
        # between them so that they cannot pin every earlier full-size image.
        if self.before is None or self.before.before is None:
            return self
        return replace(self, before=replace(self.before, before=None))

    def buffers(self):
        yield self.image
        yield self.layer
        yield self.data
        if self.base:
            yield self.base.image
            yield self.base.layer
            yield self.base.data
        if self.before:
            yield from self.before.buffers()


@dataclass
class Stroke:
    bounds: tuple
    pixels: Image.Image


class App(Workspace, Settings, Painting, tk.Tk):
    def __init__(self):
        super().__init__()
        self.version=Path(__file__).with_name("version.txt").read_text(encoding="utf-8-sig").strip()
        self.title("ImageShop  v"+self.version)
        sw,sh=self.winfo_screenwidth(),self.winfo_screenheight()
        w,h=int(sw*.92),int(sh*.86)
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{max(0,(sh-h-50)//2)}")
        self.minsize(min(sw,780),min(sh-60,560))
        self.icon=ImageTk.PhotoImage(icon("logo",64))
        self.iconphoto(True,self.icon)
        self.s=self.scale=1
        self.sidebar=0
        self.initial_notice=None
        self.init_style()
        self.init_controls()
        self.init_paint()
        self.path=self.state=self.job=self.rect=self.cache=None
        self.back,self.forward,self.hits=[],[],[]
        self.busy=self.mode=""
        self.closing=None
        self.in_dialog=False
        self.light=entry_level()
        self.category="基础处理"
        self.tolerance,self.radius,self.feather,self.block=40,18,1,24
        self.color=BACKGROUNDS[0][1]
        self.points=[]
        self.queued_background=None
        self.queued_preset=None
        self.zoom=1
        self.center=(.5,.5)
        self.pan=self.render_timer=None
        self.view=tk.Canvas(self,bg=PAPER,highlightthickness=0)
        self.view.pack(fill="both",expand=True)
        self.view.bind("<Leave>",self.clear_hint)
        for event,fn in {"<Configure>":self.schedule,"<Button-1>":self.click,
                         "<B1-Motion>":self.drag,"<ButtonRelease-1>":self.release,
                         "<Motion>":self.hover,"<MouseWheel>":self.wheel,
                         "<Button-2>":self.start_pan,"<B2-Motion>":self.move_pan,
                         "<ButtonRelease-2>":self.end_pan}.items():
            self.view.bind(event,fn)
        for key,fn in {"Control-o":self.choose,"Control-s":self.save,"Control-z":self.undo,
                       "Control-y":self.redo,"Escape":self.escape,
                       "Control-0":self.fit_image,"Control-1":self.actual_size}.items():
            self.bind("<"+key+">",lambda e,f=fn:f() if not self.busy and not isinstance(e.widget,tk.Entry) and
                      e.widget.winfo_toplevel()==self and self.grab_current() is None else None)
        # Windows can deliver mouse/drop events before the first layout.
        self.update_idletasks()
        if sys.platform=="win32":
            import win_drop
            win_drop.attach(self,self.load)
        else:
            self.protocol("WM_DELETE_WINDOW",lambda:self.request_close(self.destroy))

    def request_close(self,detach):
        if self.busy:
            # Keep the Tcl interpreter on its owning thread until the worker
            # finishes. An in-flight export must not be interrupted.
            self.closing=detach
            self.withdraw()
        else:
            detach()

    @property
    def image(self):
        return self.state.image if self.state else None

    def schedule(self,event=None):
        if self.job:
            self.after_cancel(self.job)
        if event:
            self.cancel_guide()
            self.points=[]
            self.pan=None
        if not self.hits:
            self.job=self.after_idle(self.render)
        else:
            self.job=self.after(105 if self.light else 45,self.render)

    def run(self,title,work,done,large=None):
        """Serialize heavy actions, including file I/O, without touching Tk in workers."""
        if self.busy:
            return
        if large is None:
            large=self.image.width*self.image.height >= (1000000 if self.light else 3000000)
        def finish(value,error):
            if error is not None:
                self.notice(title+"失败，"+(str(error) or "请尝试缩小图片。"),error=True)
            else:
                done(value)
        if not large:
            try:
                result=work()
            except Exception as err:
                finish(None,err)
                return
            finish(result,None)
            return
        replies=SimpleQueue()
        def task():
            try:
                replies.put((work(),None))
            except Exception as err:
                replies.put((None,err.with_traceback(None)))
        def poll():
            try:
                val,err=replies.get_nowait()
            except Empty:
                self.after(30,poll)
                return
            self.busy=""
            if self.closing:
                close,self.closing=self.closing,None
                if err is None or title!="导出图片":
                    close()
                    return
                self.deiconify()
            self.render()
            finish(val,err)
            if self.queued_preset:
                size,self.queued_preset=self.queued_preset,None
                self.preset(size)
            elif self.queued_background:
                color,self.queued_background=self.queued_background,None
                self.choose_color(color)
        self.busy=title
        self.render()
        try:
            Thread(target=task,name="ImageShop-worker",daemon=False).start()
        except RuntimeError as err:
            self.busy=""
            self.render()
            finish(None,err)
            return
        self.after(30,poll)

    def hit_index(self,e):
        return next((i for i,(x,y,a,b,fn) in enumerate(self.hits)
                     if x<=e.x<=a and y<=e.y<=b),None)

    def clear_hint(self,event=None):
        if self.hint_timer:
            self.after_cancel(self.hint_timer)
            self.hint_timer=None
        self.view.delete("hint")
        if event:
            self.view.delete("cursor")
            if self.hot in self.markers:
                self.view.itemconfigure(self.markers[self.hot],state="hidden")
            self.hot=None

    def show_hint(self,index):
        self.hint_timer=None
        if self.hot!=index or self.busy or self.points or self.pan:
            return
        x,y,a,b,_=self.hits[index]
        label=self.hints[index]
        face=self.face(self.regular,round(13*self.s),False)
        width=face.measure(label)+24*self.s
        center=max(width/2+8,min((x+a)/2,self.view.winfo_width()-width/2-8))
        cy=b+22*self.s if b<self.view.winfo_height()/2 else y-23*self.s
        self.view.create_rectangle(center-width/2,cy-15*self.s,center+width/2,cy+15*self.s,
                                   fill="#222942",outline="",tags="hint")
        self.view.create_text(center,cy,text=label,fill="white",font=face,tags="hint")

    def hover(self,e):
        if self.busy:
            return
        i=self.hit_index(e)
        if i!=self.hot:
            self.clear_hint()
            if i in self.hints:
                self.hint_timer=self.after(530,lambda:self.show_hint(i))
            for key,state in ((self.hot,"hidden"),(i,"normal")):
                if key in self.markers:
                    self.view.itemconfigure(self.markers[key],state=state)
            self.hot=i
        self.view.delete("cursor")
        over=self.pixel(e)
        cursor="hand2" if i is not None else ""
        if over:
            drawing=self.mode in ("擦除","恢复画笔","框选主体","取色去底","更换底色") or self.crop_armed
            cursor="crosshair" if drawing else ("fleur" if self.zoom>1 else "")
            if self.mode=="马赛克":
                cursor="none"
                if self.paint_shape!="画笔":
                    self.shape_cursor(e.x,e.y)
        if self.spectrum_rect and self.mode=="马赛克":
            x,y,w,h=self.spectrum_rect
            if x<=e.x<x+w and y<=e.y<y+h:
                cursor="crosshair"
        if self.slider_hit(e) is not None:
            cursor="hand2"
        if self.view.cget("cursor")!=cursor:
            self.view.configure(cursor=cursor)
        pen=self.mode=="马赛克" and self.paint_shape=="画笔"
        if over and (pen or self.mode in ("擦除","恢复画笔")):
            self.brush_cursor(e.x,e.y,self.diameters[self.paint_kind]/2 if pen else self.radius)

    def pixel(self,e,clamp=False):
        if not self.rect:
            return
        x,y,w,h=self.rect
        if clamp or (x<=e.x<x+w and y<=e.y<y+h):
            left,top,right,bottom=self.region
            return (max(left,min(right-1,int((e.x-x)*(right-left)/w)+left)),
                    max(top,min(bottom-1,int((e.y-y)*(bottom-top)/h)+top)))

    @property
    def displayed_image(self):
        if self.crop_armed:
            return self.source("crop").image
        return self.image

    def draw_image(self):
        # Draw just the visible portion even at high magnification.
        editing=self.mode=="手动调色" and self.tuning_changed()
        im=self.source("tone").image if editing else self.displayed_image
        x0,y0,x1,y1=self.viewport
        w,h=x1-x0,y1-y0
        self.fit=min(w/im.width,h/im.height)
        self.ratio=self.fit*self.zoom
        x,y=self.center
        rw=min(im.width,max(1,round(w/self.ratio)))
        rh=min(im.height,max(1,round(h/self.ratio)))
        left=min(im.width-rw,max(0,round(x*im.width-rw/2)))
        top=min(im.height-rh,max(0,round(y*im.height-rh/2)))
        self.region=(left,top,left+rw,top+rh)
        self.center=((left+rw/2)/im.width,(top+rh/2)/im.height)
        dims=(max(1,min(w,round(rw*self.ratio))),max(1,min(h,round(rh*self.ratio))))
        key=(id(im),self.region,dims,self.light)
        levels=self.levels() if editing else None
        if self.cache!=(key,levels):
            if self.mode=="手动调色":
                if self.thumb_key!=key:
                    self.thumb=op.preview(im,dims,self.light,self.region)
                    self.thumb_key=key
                view=op.tune(self.thumb,levels) if editing else self.thumb
            else:
                view=op.preview(im,dims,self.light,self.region)
            self.photo=ImageTk.PhotoImage(op.checker(view),master=self)
            self.cache=(key,levels)
        x=round((x0+x1-dims[0])/2)
        y=round((y0+y1-dims[1])/2)
        self.view.delete("pixels")
        self.view.create_image(x,y,image=self.photo,anchor="nw",tags="pixels")
        self.view.tag_lower("pixels")
        self.rect=(x,y,*dims)

    def fit_image(self):
        if self.path and not self.points:
            self.zoom=1
            self.center=(.5,.5)
            self.render()

    def actual_size(self):
        if self.path and not self.points:
            self.zoom=1/self.fit
            self.render()

    def wheel(self,e):
        if self.busy or self.points or not self.pixel(e):
            return
        self.zoom_by(1.2 if e.delta>0 else 1/1.2,e)

    def zoom_by(self,factor,e=None):
        if not self.path:
            return
        minimum=min(1,1/self.fit)
        new=max(minimum,min(max(12,4/self.fit),self.zoom*factor))
        if e:
            a,b=self.pixel(e)
            x,y=self.center
            self.center=(x+(a/self.displayed_image.width-x)*(1-self.zoom/new),
                         y+(b/self.displayed_image.height-y)*(1-self.zoom/new))
        self.zoom=new
        self.render()

    def start_pan(self,e):
        if not self.busy and not self.points and not self.picking and self.active_slider is None and self.pixel(e) and self.zoom>1:
            self.pan=(e.x,e.y,*self.center)
            self.view.configure(cursor="fleur")

    def click(self,e):
        if self.pan or self.in_dialog:
            return
        if self.busy:
            if self.mode in ("证件照尺寸","打印排版") and self.busy in ("打印排版","尺寸转换"):
                self.queued_preset=self.preset_hits.get(self.hit_index(e),self.queued_preset)
            elif self.mode=="更换底色" and self.busy=="背景处理":
                self.queued_background=self.background_hits.get(self.hit_index(e),self.queued_background)
            return
        current=self.focus_get()
        if isinstance(current,tk.Entry):
            for key,entry in self.entries.items():
                if entry==current:
                    self.finish_input(key)
                    break
        self.view.focus_set()
        if self.palette_click(e) or self.slider_down(e):
            return
        i=self.hit_index(e)
        if i is not None:
            self.hits[i][-1]()
            return
        p=self.pixel(e)
        if not p:
            return
        if self.mode in ("更换底色","取色去底"):
            self.segment(p)
        elif self.crop_armed or self.mode in ("框选主体","擦除","恢复画笔","马赛克"):
            if self.mode=="马赛克" and self.paint_kind=="erase" and self.state.family!="cover":
                return
            self.points=[p]
            self.origin=self.last=(e.x,e.y)
            self.view.delete("cursor")
            if self.mode=="马赛克":
                self.view.configure(cursor="none")
            if self.mode=="马赛克" and self.paint_shape=="画笔":
                self.request_guide()
        else:
            self.start_pan(e)

    def drag(self,e):
        if self.busy:
            return
        if self.picking:
            self.pick_tint(e)
            return
        if self.active_slider is not None:
            self.slide(e.x)
            return
        if self.pan:
            self.move_pan(e)
            return
        if not self.points:
            return
        point=self.pixel(e,True)
        if self.mode=="马赛克":
            if self.points[-1]==point:
                return
            if self.paint_shape!="画笔":
                self.points[1:]=[point]
            else:
                self.points.append(point)
            self.request_guide()
            return
        self.points.append(point)
        c=self.view
        x,y,w,h=self.rect
        end=min(max(e.x,x),x+w),min(max(e.y,y),y+h)
        if self.mode in ("裁切","框选主体"):
            c.delete("guide")
            c.create_rectangle(*self.origin,*end,outline="white",width=3,tags="guide")
            c.create_rectangle(*self.origin,*end,outline="#5054d9",width=2,dash=(6,4),tags="guide")
        else:
            c.create_line(*self.last,*end,fill="#6478ef",stipple="gray50",capstyle="round",
                          width=max(1,2*self.radius*self.ratio),tags="guide")
            self.last=end

    def move_pan(self,e):
        if self.pan and not self.busy:
            a,b,x,y=self.pan
            self.center=(x+(a-e.x)/self.ratio/self.displayed_image.width,
                         y+(b-e.y)/self.ratio/self.displayed_image.height)
            if not self.render_timer:
                self.render_timer=self.after(45 if self.light else 22,self.pan_render)

    def end_pan(self,e):
        if self.pan:
            self.pan=None
            if self.render_timer:
                self.after_cancel(self.render_timer)
                self.pan_render()
            self.hover(e)

    def pan_render(self):
        self.render_timer=None
        self.render()

    def release(self,e):
        if self.busy:
            return
        if self.picking:
            self.pick_tint(e)
            self.picking=False
            return
        if self.active_slider is not None:
            self.slider_up(e.x)
            return
        if self.pan:
            self.end_pan(e)
            return
        if not self.points:
            return
        self.view.delete("guide")
        pts,self.points=self.points,[]
        pts.append(self.pixel(e,True))
        if self.mode=="马赛克":
            self.finish_paint(pts)
            self.hover(e)
            return
        im=self.image
        if self.mode in ("擦除","恢复画笔"):
            layer=self.state.layer or im
            restore=self.mode=="恢复画笔"
            if restore and layer is im:
                return
            radius=self.radius
            if self.state.layer is not None and not self.state.family and self.state.layer is not im and self.state.fmt=="PNG":
                # A detached cutout already has a separate original layer. Consecutive
                # strokes can share its pixel buffer and undo just the dirty rectangle.
                self.run("画笔处理",lambda:op.brush_patch(im,layer,pts,radius,restore),
                         self.apply_stroke,large=False)
            else:
                self.run("画笔处理",lambda:op.brush(im,layer,pts,radius,restore),
                         lambda result:self.commit(result,layer=layer,fmt="PNG",stay=True) if result is not im else None)
            return
        (x,y),(a,b)=pts[0],pts[-1]
        if abs(a-x)<2 or abs(b-y)<2:
            return
        box=(min(x,a),min(y,b),max(x,a)+1,max(y,b)+1)
        if self.mode=="裁切":
            if self.crop_armed:
                self.crop_armed=False
                base=self.source("crop").image
                if self.state.family=="crop" and self.state.choice==("box",box):
                    self.fit_image()
                elif box==(0,0,*base.size):
                    if self.state.family=="crop":
                        self.restore_tool()
                    else:
                        self.fit_image()
                else:
                    self.commit(base.crop(box),stay=True,family="crop",choice=("box",box))
        else:
            self.segment(None,box)

    def source(self,family):
        state=self.state
        if family and family==state.family and state.base is not None:
            return state.base
        return Base(state.image,state.fmt,state.dpi,state.layer,state.data if family in ("cover","crop") else None)

    def segment(self,sample,box=None):
        replace=self.mode=="更换底色"
        # Picking multiple disjoint areas for transparency is intentionally cumulative.
        family="background" if replace else ("frame" if box else "pick")
        different=family=="pick" and self.state.family=="pick" and sample!=self.state.choice[0]
        if family=="pick" and self.image.getpixel(sample)[3]==0 and (different or self.state.family!="pick"):
            # Clicking a previous hole must not undo the most recent selection.
            return
        src=self.source("" if different else family)
        base=src.image
        color,tolerance,feather=self.color,self.tolerance,self.feather
        choice=(sample,box,color,tolerance,feather)
        if family and self.state.family==family and self.state.choice==choice:
            return
        cache=self.bg_cache if replace else None
        params=sample,tolerance,feather
        def execute():
            if not replace:
                return op.cutout(base,sample,tolerance,feather,box,local=sample is not None),None
            if cache and cache[0] is base and cache[1]==params:
                subject=cache[2]
            else:
                subject=portrait.extract(base,*params)
            return op.flatten(subject,color).convert("RGBA"),subject
        def done(pair):
            result,subject=pair
            if replace and base.width*base.height<=(3000000 if self.light else 8000000):
                self.bg_cache=(base,params,subject)
            self.commit(result,fmt=src.fmt if replace else "PNG",stay=True,
                        layer=None if replace else src.layer or base,family=family,choice=choice,origin=src)
        self.run("背景处理",execute,done,large=base.width*base.height>=
                 (450000 if replace else (1000000 if self.light else 3000000)))

    def trim_history(self):
        # Retain a single undo even for photos larger than the history budget.
        budget=(64 if self.light else 160)*1024**2
        seen={id(self.original),id(self.image)}
        keep=0
        for step in reversed(self.back):
            buffers=(step.pixels,) if isinstance(step,Stroke) else step.buffers()
            for obj in buffers:
                if obj is not None and id(obj) not in seen:
                    seen.add(id(obj))
                    budget-=len(obj) if isinstance(obj,bytes) else obj.width*obj.height*4
            if keep and (budget<0 or keep>=(6 if self.light else 16)):
                break
            keep+=1
        if keep:
            self.back=self.back[-keep:]

    def toggle_light(self):
        self.light=not self.light
        if self.light:
            self.paper_size=self.paper=None
            if self.path:
                self.trim_history()
                self.forward=self.forward[-6:]
        self.render()
        self.notice("已开启轻量模式，导出分辨率不变" if self.light else "已切换为标准模式")

    def notice(self,message,error=False):
        c=self.view
        if not self.hits:
            self.initial_notice=(message,error)
            return
        x=(self.sidebar*self.s+c.winfo_width())/2
        y=c.winfo_height()-38*self.s
        w=min(510,c.winfo_width()/self.s-self.sidebar-20)*self.s
        c.delete("toast")
        face=self.face(self.medium,round(14*self.s),False)
        message=message.replace("\n"," ")
        if face.measure(message)>w-28:
            limit=int((w-40)/max(1,face.measure(message))*len(message))
            message=message[:limit]+"…"
        c.create_rectangle(x-w/2,y-25*self.s,x+w/2,y+25*self.s,
                           fill="#993c49" if error else "#303854",outline="",tags="toast")
        c.create_text(x,y,text=message,fill="white",font=face,tags="toast")
        if getattr(self,"notice_job",None):
            self.after_cancel(self.notice_job)
        self.notice_job=self.after(4300 if error else 2100,lambda:c.delete("toast"))

    def commit(self,image,fmt=None,layer=None,data=None,dpi=None,stay=False,
               family="",choice=None,origin=None):
        base=origin or (self.source(family) if family else None)
        if image.size!=self.image.size or family=="crop":
            self.zoom=1
            self.center=(.5,.5)
        self.back.append(self.state)
        self.forward.clear()
        src=base or self.state
        before=None
        if family in ("cover","crop"):
            before=self.state.before if self.state.family==family else self.state.snapshot()
        self.state=State(image,fmt or src.fmt,data,dpi or src.dpi,layer,family,choice,base,before)
        self.cache=self.thumb_key=self.thumb=None
        self.trim_history()
        if not stay:
            self.clear_controls()
            self.mode=""
        self.render()

    def restore_tool(self):
        family={"裁切":"crop","马赛克":"cover"}.get(self.mode)
        if family is None or self.state.family!=family:
            return
        previous=self.state.before
        if previous is None:
            base=self.state.base
            # Reuse an older tool state while it remains in the bounded history.
            previous=next((s for s in reversed(self.back)
                           if isinstance(s,State) and s.image is base.image),None)
            if previous is None:
                previous=State(base.image,base.fmt,data=base.data,dpi=base.dpi,layer=base.layer)
        if previous.family=="cover" or previous.layer is not None:
            # A later brush edit must not modify a buffer still used by undo.
            previous=replace(previous,image=previous.image.copy())
        self.back.append(self.state)
        self.forward.clear()
        self.state=previous
        self.cache=None
        self.crop_armed=False
        self.trim_history()
        self.fit_image()

    def apply_stroke(self,update):
        if update is None:
            return
        bounds,patch=update
        self.forward.clear()
        self.back.append(Stroke(bounds,self.image.crop(bounds)))
        self.image.paste(patch,bounds)
        self.cache=None
        self.trim_history()
        self.render()

    def history(self,source,target):
        if source:
            step=source.pop()
            if isinstance(step,Stroke):
                target.append(Stroke(step.bounds,self.image.crop(step.bounds)))
                self.image.paste(step.pixels,step.bounds)
                self.cache=None
            else:
                target.append(self.state)
                self.state=step
                if target[-1].image.size!=self.image.size:
                    self.zoom=1
                    self.center=(.5,.5)
            self.cache=None
            if self.mode=="马赛克":
                self.points=[]
                self.cancel_guide()
                self.render()
            elif self.mode in ("证件照尺寸","打印排版","裁切","更换底色","手动调色",
                             "调整尺寸","图片压缩","自定义尺寸","取色去底","框选主体","擦除","恢复画笔"):
                self.open_controls(self.mode)
            else:
                self.cancel()

    def undo(self):
        if self.points:
            self.escape()
            return
        if self.mode=="手动调色" and self.tuning_changed():
            self.open_controls(self.mode)
            return
        self.history(self.back,self.forward)

    def redo(self):
        if self.points or self.tuning_changed():
            return
        self.history(self.forward,self.back)

    def reset(self):
        def restore(original):
            self.commit(original[1],fmt=original[2],data=self.original)
            self.state.dpi=None
        data=self.original
        self.run("恢复原图",lambda:decode(data),restore,
                 large=len(data)>512*1024 or self.original_pixels>=1000000)

    def escape(self):
        if self.crop_armed:
            self.arm_crop()
            return
        if self.points or self.picking:
            self.cancel_guide()
            self.points=[]
            return
        self.cancel()

    def arm_crop(self):
        self.crop_armed=not self.crop_armed
        self.points=[]
        self.cancel_guide()
        if self.state.family=="crop":
            self.fit_image()
        else:
            self.render()

    def cancel(self):
        self.clear_controls()
        self.mode=""
        self.points=[]
        self.pan=None
        self.render()

    def select(self,category):
        if self.mode=="手动调色" and self.tuning_changed():
            self.apply_tune(lambda:self.select(category))
            return
        self.category=category
        self.cancel()

    def tool(self,label):
        if not self.path:
            self.choose(after=lambda:self.tool(label))
            return
        name=TOOLS[self.category][label]
        im=self.image
        handler=getattr(self,"tool_"+name,None)
        if callable(handler):
            handler()
        elif name=="transform":
            self.run("图像变换",lambda:im.transpose(op.TRANSFORMS[label]),self.commit)
        elif name in ("warm","cool","mono","sepia","auto"):
            src=self.source("filter")
            if self.state.family=="filter" and self.state.choice==name:
                return
            self.run("调色",lambda:op.effect(src.image,name),
                     lambda out:self.commit(out,family="filter",choice=name))
        elif name=="soften":
            if self.state.family=="soften":
                return
            def soften():
                result=im.copy()
                result.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(1.5)))
                return result
            self.run("边缘柔化",soften,lambda result:self.commit(result,fmt="PNG",
                     family="soften",layer=self.state.layer or im))
        elif name=="trim":
            bounds=im.getbbox()
            if bounds and bounds!=(0,0,*im.size):
                self.commit(im.crop(bounds),fmt="PNG")
            else:
                self.notice("没有可裁去的透明边缘")
        else:
            self.open_controls(label)

    def center_crop(self,x,y):
        if self.crop_armed:
            self.arm_crop()
        if self.state.family=="crop" and self.state.choice==(x,y):
            return
        im=self.source("crop").image
        w,h=im.size
        k=min(w/x,h/y)
        a,b=max(1,round(k*x)),max(1,round(k*y))
        left,top=(w-a)//2,(h-b)//2
        self.commit(im.crop((left,top,left+a,top+b)),stay=True,family="crop",choice=(x,y))

    def preset(self,size):
        if self.busy:
            if self.mode in ("证件照尺寸","打印排版"):
                self.queued_preset=size
            return
        im=self.source("id").image
        sheet=self.mode=="打印排版"
        choice=(self.mode,tuple(size))
        if self.state.family=="id" and self.state.choice==choice:
            return
        self.run("打印排版" if sheet else "尺寸转换",
                 lambda:op.sheet(im,size) if sheet else op.resize(im,size,True),
                 lambda result:self.commit(result,dpi=300,fmt="PNG" if sheet else None,
                                           stay=True,family="id",choice=choice),
                 large=max(im.width*im.height,size[0]*size[1])>=(1000000 if self.light else 3000000))

    def swap(self):
        self.open_controls("擦除" if self.mode=="恢复画笔" else "恢复画笔")

    def file_dialog(self,dialog,**kwargs):
        if self.in_dialog or self.busy:
            return None
        self.in_dialog=True
        try:
            return dialog(parent=self,**kwargs)
        except (tk.TclError,OSError) as err:
            self.notice("文件窗口打开失败，"+str(err),error=True)
        finally:
            self.in_dialog=False

    def choose(self,event=None,after=None):
        path=self.file_dialog(filedialog.askopenfilename,title="导入图片",
            filetypes=[("图片文件","*.jpg *.jpeg *.png *.webp *.bmp"),("所有文件","*.*")])
        if path:
            self.load(path,after)

    def load(self,path,after=None):
        if self.busy or self.in_dialog or self.grab_current():
            return
        if not path:
            self.notice("请一次拖入一张图片。",error=True)
            return
        source=Path(path)
        try:
            large=needs_worker(source)
        except Exception:
            # The probe is only a scheduling hint. Let the normal decoder
            # provide its error message without disturbing the current image.
            large=False
        if self.points or self.picking or self.pan or self.active_slider:
            self.points=[]
            self.pan=self.active_slider=None
            self.cancel_guide()
        def done(result):
            self.set_source(source,result)
            if after:
                after()
        self.run("导入图片",lambda:read_image(source),done,large=large)

    def set_source(self,path,result):
        data,image,fmt=result
        self.initial_notice=None
        self.path,self.original,self.state=path,data,State(image,fmt,data)
        self.original_pixels=image.width*image.height
        self.back.clear()
        self.forward.clear()
        self.clear_controls()
        self.mode=""
        self.points=[]
        self.cache=self.rect=self.paper=self.zone=self.paper_size=self.zone_key=None
        self.fit_image()

    def save(self,event=None):
        if self.crop_armed or self.points:
            self.notice("请先完成操作，或按 Esc 取消")
            return
        if not self.path:
            return
        if self.mode=="手动调色" and self.tuning_changed():
            self.apply_tune(self.save)
            return
        ext=next(k for k,v in FORMATS.items() if v==self.state.fmt)
        types=[(v,"*"+k) for k,v in FORMATS.items() if k!=".jpeg"]
        types.sort(key=lambda pair:pair[0]!=self.state.fmt)
        name=self.file_dialog(filedialog.asksaveasfilename,title="导出图片",
            initialdir=str(self.path.parent),
            initialfile=self.path.stem+"_导出",defaultextension=ext,filetypes=types)
        if not name:
            return
        target=Path(name)
        if target.suffix.lower() not in FORMATS:
            self.notice("请使用 JPG、PNG、WebP 或 BMP 扩展名。",error=True)
            return
        src=self.path
        state=self.state
        self.run("导出图片",lambda:export_image(src,state.data,state.image,state.fmt,target,state.dpi),
                 lambda _:self.notice("图片已导出"))


if __name__=="__main__":
    if sys.platform=="win32":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    App().mainloop()
