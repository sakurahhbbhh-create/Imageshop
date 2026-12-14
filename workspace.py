"""Responsive Tk canvas UI. All UI positions except the preview use logical pixels."""
from functools import lru_cache
from tkinter import font
from PIL import Image, ImageTk, ImageDraw
import artwork as art
from artwork import TONES
from tools_ui import TOOLS, PALETTES, TAB_ICONS, TRANSFORM_ICONS
import operations as op

# Themes affect the shell only. All image operations remain in RGBA.
DAY = ("#ffffff","#f2f5fb","#f8f9fd","#182139","#516079","#6a7690","#e2e7f1",
       "#5155df","#ebeeff","#f2f4ff","#bec6f1","#cdd5e7","#9ba6bb")
NIGHT = ("#1d2332","#101521","#171d2b","#eef2ff","#c2cce1","#a2afc8","#303a50",
         "#a0adff","#323963","#2a344b","#475172","#414b62","#717e98")
NIGHT_TONES = {
    "amber":("#503a28","#efb66c"),
    "blue":("#323962","#aab2ff"),"sky":("#243c58","#87c3ff"),
    "teal":("#1c4145","#70d6c7"),"violet":("#3b3058","#cbacff"),
    "orange":("#493928","#ffc887"),"rose":("#492d40","#ffa2be")
}


def panel_art(w,h,dark):
    bg=Image.new("RGB",(w,h),NIGHT[1] if dark else DAY[1])
    pen=ImageDraw.Draw(bg)
    for y in range(10,h,20):
        for x in range(10,w,20):
            pen.rectangle((x,y,x+1,y+1),"#222c40" if dark else "#e0e5f1")
    return bg


class Workspace:
    def palette(self):
        (self.surface,self.paper_bg,self.rail,self.ink,self.sub,self.hint,self.divider,
         self.accent,self.selected,self.hover_fill,self.dashed,self.track,
         self.muted)=NIGHT if self.dark else DAY

    def toggle_theme(self):
        self.dark=not self.dark
        self.palette()
        self.paper_size=self.zone_key=None
        self.render()

    def init_style(self):
        self.dark=False
        self.palette()
        families=set(font.families(self))
        def family(*variants):
            return next((v for v in variants if v in families),variants[-1])
        self.regular=family("Noto Sans SC","Microsoft YaHei UI","微软雅黑","Microsoft YaHei")
        self.medium=family("Noto Sans SC Medium",self.regular)
        self.latin=family("Segoe UI Variable Text","Segoe UI")
        self.latin_bold=family("Segoe UI Variable Display Semib","Segoe UI Semibold","Segoe UI")
        # Per-window caches avoid repeated GDI allocations and font measurements.
        self.asset=lru_cache(maxsize=120)(self.create_asset)
        self.face=lru_cache(maxsize=50)(self.create_face)
        self.hint_timer=None
        self.hot=None
        self.markers={}
        self.paper_size=None

    def create_face(self, family,px,bold):
        return font.Font(root=self,family=family,size=-px,weight="bold" if bold else "normal")

    def create_asset(self, renderer, *args):
        return ImageTk.PhotoImage(renderer(*args),master=self)

    def stamp(self,x,y,renderer,*args,**options):
        pic=self.asset(renderer,*args)
        self.on_screen.append(pic)
        return self.view.create_image(round(x*self.s),round(y*self.s),image=pic,**options)

    def glyph(self,x,y,name,size=20,color=None):
        return self.stamp(x,y,art.icon,name,round(size*self.s),color or self.accent)

    def plate(self,x,y,w,h,r,fill,edge=None,**options):
        return self.stamp(x,y,art.plate,round(w*self.s),round(h*self.s),
                          round(r*self.s),fill,edge,**options)

    def text(self,x,y,value,size=16,color=None,weight="regular",anchor="center",latin=False):
        if latin:
            family=self.latin if weight=="regular" else self.latin_bold
        else:
            family=self.regular if weight!="medium" else self.medium
        face=self.face(family,round(size*self.s),weight=="bold")
        return self.view.create_text(round(x*self.s),round(y*self.s),text=value,fill=color or self.ink,
                                     anchor=anchor,font=face)

    def line(self,x,y,a,b,color=None,thick=1):
        self.view.create_line(round(x*self.s),round(y*self.s),round(a*self.s),round(b*self.s),
                              fill=color or self.divider,width=max(1,round(thick*self.s)))

    def hit(self,x,y,w,h,fn,marker=None):
        if fn:
            self.hits.append(((x-w/2)*self.s,(y-h/2)*self.s,(x+w/2)*self.s,(y+h/2)*self.s,fn))
            if marker:
                self.markers[len(self.hits)-1]=marker

    def button(self,x,y,w,label,fn,glyph=None,style="plain",h=40,fs=15):
        if not fn:
            style="disabled" if style=="primary" else "muted"
        fill,fg,edge,hover={
            "plain":(None,self.sub,None,self.hover_fill),
            "border":(self.surface,self.ink,self.divider,self.hover_fill),
            "primary":("#565be8","white",None,"#454bd3"),
            "active":(self.selected,self.accent,None,self.hover_fill),
            "disabled":(self.rail,self.muted,None,None),
            "muted":(None,self.muted,None,None),
            "light":(("#193c38" if self.dark else "#e6f8f1"),
                     ("#90e5cc" if self.dark else "#087956"),None,self.hover_fill),
        }[style]
        if fill:
            self.plate(x,y,w,h,10,fill,edge)
        marker=self.plate(x,y,w,h,10,hover,state="hidden") if fn else None
        if glyph and label:
            self.glyph(x-(len(label)*fs+10)/2,y,glyph,19,fg)
            self.text(x+14,y,label,fs,fg,"medium")
        elif glyph:
            self.glyph(x,y,glyph,20,fg)
        else:
            self.text(x,y,label,fs,fg,"medium")
        self.hit(x,y,w,h,fn,marker)
        help_text={
            "moon":"切换日间和夜间模式", "warm":"切换日间和夜间模式",
            "leaf":"轻量模式已开启，点击关闭" if self.light else "降低预览与历史记录的内存占用",
            "undo":"撤销  Ctrl + Z", "redo":"重做  Ctrl + Y",
            "fit":"适应窗口  Ctrl + 0", "plus":"放大预览", "minus":"缩小预览",
            "export":"另存为  Ctrl + S", "open":"打开本地图片  Ctrl + O",
        }
        if fn and (glyph in help_text or label.endswith("%")):
            self.hints[len(self.hits)-1]=help_text.get(glyph,"按实际像素查看  Ctrl + 1")

    def header(self,w):
        self.view.create_rectangle(0,0,w*self.s,70*self.s,fill=self.surface,outline="")
        self.line(0,70,w,70)
        self.glyph(39,35,"logo",37)
        self.text(68,34,"ImageShop",23,self.ink,"bold","w",True)
        if not self.path:
            self.text(w-28,35,"v"+self.version,14,self.hint,"medium","e",True)
            return
        compact=w<1000
        self.line(209,22,209,48)
        self.button(260,35,83,"撤销",self.undo if self.back or self.tuning_changed() else None,"undo")
        self.button(344,35,83,"重做",self.redo if self.forward and not self.tuning_changed() else None,"redo")
        self.button(441,35,105,"恢复原图",self.reset if self.path else None,"reset")
        self.button(w-(326 if compact else 434),35,48 if compact else 115,
                    "" if compact else "轻量模式",self.toggle_light,"leaf","light" if self.light else "plain")
        self.button(w-(274 if compact else 316),35,48 if compact else 115,
                    "" if compact else ("日间模式" if self.dark else "夜间模式"),
                    self.toggle_theme,"warm" if self.dark else "moon")
        self.line(w-244,23,w-244,47)
        self.button(w-180,35,97,"更换" if self.path else "打开",self.choose,"open","border")
        self.button(w-69,35,101,"导出",self.save if self.path else None,"export","primary")

    def welcome(self,cx,cy,w,h):
        c=self.view
        s=self.s
        if not self.light:
            size=round(w*s),round(h*s)
            if self.paper_size!=size:
                self.paper_size=size
                self.paper=ImageTk.PhotoImage(panel_art(*size,self.dark),master=self)
            c.create_image(round(cx*s),round(cy*s),image=self.paper)
        a,b=min(760,w-72),min(450,h-72)
        x,y=cx-a/2,cy-b/2
        self.box=x*s,y*s,a*s,b*s
        # Rounded, dotted drop target. Only cache one large background per size.
        if getattr(self,"zone_key",None)!=(a,b,s):
            self.zone_key=(a,b,s)
            bg=Image.new("RGB",(round(a*s),round(b*s)),self.paper_bg)
            pen=ImageDraw.Draw(bg)
            r=round(22*s)
            pen.rounded_rectangle((0,0,bg.width-1,bg.height-1),r,self.surface)
            edge=self.dashed
            for pos in range(r,bg.width-r,round(14*s)):
                for z in (0,bg.height-2):
                    pen.rectangle((pos,z,min(pos+round(7*s),bg.width-r),z+1),edge)
            for pos in range(r,bg.height-r,round(14*s)):
                for z in (0,bg.width-2):
                    pen.rectangle((z,pos,z+1,min(pos+round(7*s),bg.height-r)),edge)
            for i,j,start in ((0,0,180),(bg.width-2*r-1,0,270),
                              (0,bg.height-2*r-1,90),(bg.width-2*r-1,bg.height-2*r-1,0)):
                for deg in (0,36,72):
                    pen.arc((i,j,i+2*r,j+2*r),start+deg,start+deg+18,edge,2)
            self.zone=ImageTk.PhotoImage(bg,master=self)
        c.create_image(round(cx*s),round(cy*s),image=self.zone)
        k=min(1,(b-22)/306)
        self.stamp(cx,cy-82*k,art.illustration,round(218*k*s))
        self.text(cx,cy+20*k,"开始你的工作吧！",28,self.ink,"bold")
        self.text(cx,cy+62*k,"支持 JPG、PNG、WebP 和 BMP 格式",15,self.hint)
        self.button(cx,cy+124*k,186,"导入图片",self.choose,"open","primary",49,17)
        self.hit(cx,cy,a,b,self.choose)


    def editor(self,w,h):
        left=self.sidebar
        center=(w+left)/2
        self.viewport=(round((left+23)*self.s),round(123*self.s),
                       round((w-23)*self.s),round((h-78)*self.s))
        self.draw_image()
        meta=f"{self.displayed_image.width} × {self.displayed_image.height} px   ·   {self.state.fmt}"
        if self.crop_armed:
            meta=f"框选中   ·   {self.displayed_image.width} × {self.displayed_image.height} px"
        elif self.state.data:
            meta+=f"   ·   {len(self.state.data)/1024:,.1f} KB"
        name=self.path.name
        face=self.face(self.medium,round(14*self.s),False)
        max_name=(w-left-70)*self.s-self.face(self.latin,round(14*self.s),False).measure(meta)
        if face.measure(name)>max_name:
            name=name[:14]+"…"+name[-6:]
            while len(name)>8 and face.measure(name)>max_name:
                name=name[:-8]+"…"+name[-6:]
        self.text(left+24,96,name,14,self.sub,"medium","w")
        self.text(w-24,96,meta,14,self.sub,"regular","e",not self.crop_armed)
        y=h-38
        self.plate(center,y,251,46,14,self.surface,self.divider)
        self.button(center-97,y,38,"",lambda:self.zoom_by(.8),"minus",h=32)
        self.button(center-38,y,71,f"{self.ratio*100:.0f}%",self.actual_size,h=32,fs=14)
        self.button(center+22,y,38,"",lambda:self.zoom_by(1.25),"plus",h=32)
        self.line(center+51,y-11,center+51,y+11)
        self.button(center+87,y,54,"",self.fit_image,"fit",h=32)

    def dock(self,h):
        c=self.view
        rail=94
        c.create_rectangle(0,71*self.s,self.sidebar*self.s,h*self.s,fill=self.surface,outline="")
        c.create_rectangle(0,71*self.s,rail*self.s,h*self.s,fill=self.rail,outline="")
        self.line(rail,70,rail,h)
        self.line(self.sidebar,70,self.sidebar,h)
        for i,category in enumerate(TOOLS):
            x,y=rail/2,128+92*i
            active=self.category==category
            if active:
                self.plate(x,y,78,78,14,self.selected)
                self.plate(2,y,4,35,2,self.accent)
            marker=None if active else self.plate(x,y,78,78,14,self.hover_fill,state="hidden")
            color=self.accent if active else self.sub
            self.glyph(x,y-12,TAB_ICONS.get(category,"tune"),24,color)
            self.text(x,y+16,category,14,color,"medium")
            self.hit(x,y,80,82,lambda k=category:self.select(k),marker)
        self.left,self.right=rail+18,self.sidebar-18
        self.middle=(self.left+self.right)/2
        self.inner=self.right-self.left
        if self.mode:
            self.controls(h)
            return
        self.text(self.left,109,self.category,21,self.ink,"bold","w")
        self.line(self.left,139,self.right,139)
        tools=TOOLS[self.category]
        colors=PALETTES.get(self.category,("blue",))
        width=(self.inner-10)/2
        step=min(111,(h-176)/max(4,(len(tools)+1)//2))
        for i,(label,action) in enumerate(tools.items()):
            x=self.left+width/2+(width+10)*(i%2)
            y=151+step*(i//2+.5)
            active=(self.path and self.state.family=="filter" and self.state.choice==action)
            self.plate(x,y,width,step-10,13,self.selected if active else self.surface,
                       self.accent if active else self.divider)
            mark=self.plate(x,y,width,step-10,13,self.hover_fill,self.dashed,state="hidden")
            pad,fg=(NIGHT_TONES if self.dark else TONES)[colors[i%len(colors)]]
            self.plate(x,y-13,39,39,12,pad)
            self.glyph(x,y-13,TRANSFORM_ICONS.get(label,action),23,fg)
            self.text(x,y+22,label,15,self.ink,"medium")
            self.hit(x,y,width,step-10,lambda key=label:self.tool(key),mark)

    def render(self):
        if self.job:
            self.after_cancel(self.job)
        self.job=None
        c=self.view
        w,h=c.winfo_width(),c.winfo_height()
        if w<100 or h<100:
            return
        c.delete("all")
        c.configure(bg=self.paper_bg)
        self.on_screen=[]
        self.hits=[]
        self.hints={}
        self.preset_hits={}
        self.background_hits={}
        self.sliders={}
        self.shown=set()
        if self.hint_timer:
            self.after_cancel(self.hint_timer)
            self.hint_timer=None
        self.markers={}
        self.rect=self.hot=None
        self.s=self.scale=min(w/890,h/640,max(.87,min(w/1050,h/704,4.5)))
        W,H=w/self.s,h/self.s
        self.sidebar=max(354,min(399,W*.334))
        self.dirty_header=self.tuning_changed()
        self.header(W)
        if self.path:
            self.editor(W,H)
            self.dock(H)
        else:
            self.sidebar=0
            self.welcome(W/2,(H+70)/2,W,H-71)
        for key,entry in self.entries.items():
            if key not in self.shown:
                entry.place_forget()
        c.configure(cursor="watch" if self.busy else "")
        if self.initial_notice:
            message,error=self.initial_notice
            self.initial_notice=None
            self.notice(message,error)

