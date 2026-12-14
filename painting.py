"""Inline redaction controls and the pointer preview for the right-hand canvas."""
import colorsys
import tkinter as tk
from PIL import Image,ImageTk
import cover
import artwork as art
from panels import RGB


def spectrum(w,h):
    strip=Image.new("RGB",(180,36))
    pixels=[]
    for y in range(36):
        for x in range(180):
            rgb=colorsys.hsv_to_rgb(x/179,min(1,y/15),min(1,(35-y)/20))
            pixels.append(tuple(round(c*255) for c in rgb))
    strip.putdata(pixels)
    return strip.resize((w,h),Image.Resampling.BILINEAR)


class Painting:
    def init_paint(self):
        self.paint_kind="mosaic"
        self.paint_shape="画笔"
        self.shapes={"solid":"画笔","mosaic":"画笔"}
        self.diameters={"mosaic":60,"solid":32,"erase":42}
        self.tint=cover.SWATCHES[0]
        self.guide_job=self.guide_photo=self.guide_fill=None
        self.picking=False
        self.spectrum_rect=None
        self.crop_armed=False

    def cancel_guide(self):
        if self.guide_job:
            self.after_cancel(self.guide_job)
        self.guide_job=self.guide_photo=self.guide_fill=None
        self.picking=False
        if hasattr(self,"view"):
            self.view.delete("guide","cursor")

    def set_paint(self,kind):
        self.cancel_guide()
        self.paint_kind=kind
        self.paint_shape=self.shapes.get(kind,"画笔")
        self.set_number("笔径",self.diameters[kind])
        self.render()

    def set_shape(self,shape):
        self.shapes[self.paint_kind]=self.paint_shape=shape
        self.render()

    def set_tint(self,color,*,source=None):
        self.tint=color.lower()
        if source!="hex" and "色值" in self.variables:
            self.writing=True
            self.variables["色值"].set(self.tint.upper())
            self.writing=False
        if source!="rgb":
            for key,value in zip(RGB,bytes.fromhex(self.tint[1:])):
                self.set_number(key,value)
        self.view.itemconfigure("tint",fill=self.tint)

    def input_tint(self):
        if self.writing or "色值" not in self.variables:
            return
        raw=self.variables["色值"].get().strip().removeprefix("#")
        if len(raw)==6 and all(c in "abcdefABCDEF0123456789" for c in raw):
            self.set_tint("#"+raw,source="hex")

    def pick_tint(self,e):
        x,y,w,h=self.spectrum_rect
        xx=min(w-1,max(0,e.x-x))
        yy=min(h-1,max(0,e.y-y))
        color=self.spectrum_image.getpixel((xx,yy))
        self.set_tint("#%02x%02x%02x"%color)

    def palette_click(self,e):
        if self.mode!="马赛克" or not self.spectrum_rect:
            return False
        x,y,w,h=self.spectrum_rect
        if x<=e.x<x+w and y<=e.y<y+h:
            self.picking=True
            self.pick_tint(e)
            return True
        return False

    def palette_controls(self,y,bottom):
        s=self.s
        x=self.left
        self.text(x,y,"遮挡颜色",14,self.sub,"medium","w")
        self.view.create_rectangle((self.right-135)*s,(y-13)*s,(self.right-109)*s,(y+13)*s,
                                   fill=self.tint,outline=self.track,tags="tint")
        self.shown.add("色值")
        if "色值" not in self.entries:
            var=tk.StringVar(self,value=self.tint.upper())
            entry=tk.Entry(self.view,textvariable=var,justify="center",relief="flat",bd=0,
                           highlightthickness=1,selectbackground="#575ce8",selectforeground="white")
            self.entries["色值"]=entry
            self.variables["色值"]=var
            var.trace_add("write",lambda *_:self.input_tint())
            entry.bind("<FocusIn>",lambda e:entry.selection_range(0,"end"))
            entry.bind("<FocusOut>",lambda e:self.set_tint(self.tint) if not self.writing else None)
            entry.bind("<Return>",lambda e:self.view.focus_set())
            entry.bind("<Escape>",lambda e:self.view.focus_set())
        entry=self.entries["色值"]
        entry.configure(bg=self.rail,fg=self.ink,insertbackground=self.ink,
                        font=self.face(self.latin_bold,round(15*s),False),highlightbackground=self.divider,
                        highlightcolor=self.accent,state="disabled" if self.busy else "normal")
        entry.place(x=round((self.right-99)*s),y=round((y-15)*s),width=round(99*s),height=round(30*s))
        for i,color in enumerate(cover.SWATCHES):
            cx=x+12+i*(self.inner-24)/(len(cover.SWATCHES)-1)
            self.plate(cx,y+35,22,22,6,color,self.track if i<2 else None)
            self.hit(cx,y+35,26,26,lambda value=color:self.set_tint(value))
        w,h=round(self.inner*s),round((bottom-y-56)*s)
        left,top=round(x*s),round((y+56)*s)
        self.spectrum_rect=left,top,w,h
        if getattr(self,"spectrum_size",None)!=(w,h):
            self.spectrum_size=(w,h)
            self.spectrum_image=spectrum(w,h)
            self.spectrum_photo=ImageTk.PhotoImage(self.spectrum_image,master=self)
        self.view.create_image(left,top,anchor="nw",image=self.spectrum_photo)

    def paint_controls(self,h):
        self.spectrum_rect=None
        kind=self.paint_kind
        floor=min(699,h-29)
        self.text(self.right,102,"局部遮挡",18,self.ink,"bold","e")
        gap=(self.inner+4)/3
        for i,(key,label) in enumerate((("mosaic","马赛克"),("solid","纯色遮挡"),("erase","橡皮擦"))):
            self.button(self.left+gap*(i+.5)-2,152,gap-4,label,lambda v=key:self.set_paint(v),
                        style="active" if key==kind else "border",h=39,fs=14)
        if kind!="erase":
            gap=(self.inner+4)/len(cover.SHAPES)
            for i,(name,glyph) in enumerate(cover.SHAPES):
                cx=self.left+gap*(i+.5)-2
                selected=name==self.paint_shape
                self.plate(cx,210,gap-4,54,8,self.selected if selected else self.rail,
                           self.accent if selected else None)
                fg=self.accent if selected else self.sub
                self.glyph(cx,200,glyph,20,fg)
                self.text(cx,222,name,12,fg,"medium")
                self.hit(cx,210,gap-4,54,lambda value=name:self.set_shape(value))
        if kind=="solid":
            if self.paint_shape=="画笔":
                self.number("笔径",263,1,500,"笔径",compact=True)
            else:
                self.text(self.middle,263,"拖动绘制实心"+self.paint_shape,14,self.sub)
            self.line(self.left,290,self.right,290)
            self.palette_controls(316,floor-144)
            for i,key in enumerate(RGB):
                self.number(key,floor-117+i*37,0,255,"RGB"[i],compact=True)
        elif kind=="mosaic":
            if self.paint_shape=="画笔":
                self.number("笔径",282,1,500,"画笔直径  px")
            else:
                self.text(self.middle,297,"拖动绘制"+self.paint_shape+"马赛克",14,self.sub)
            self.number("色块",367,2,180,"像素块大小  px")
            self.text(self.left,460,"像素块越大，细节越少。",14,self.sub,"regular","w")
            self.text(self.left,487,"遮挡敏感信息建议使用纯色。",13,self.hint,"regular","w")
        else:
            self.number("笔径",235,1,500,"橡皮直径  px")
            if self.state.family=="cover":
                self.text(self.left,340,"只擦掉本次添加的遮挡，",14,self.sub,"regular","w")
                self.text(self.left,367,"保留遮挡前的编辑和透明度。",14,self.sub,"regular","w")
            else:
                self.text(self.left,340,"当前没有可擦除的遮挡。",14,self.sub,"regular","w")
                self.text(self.left,367,"先用马赛克或纯色遮挡涂抹。",14,self.hint,"regular","w")
        self.button(self.middle,floor,self.inner,"清除本次遮挡",
                    self.restore_tool if self.state.family=="cover" else None,"reset","border",36)

    def shape_cursor(self,x,y):
        self.view.delete("cursor")
        self.pen_pointer=self.asset(art.icon,"brush_tip",round(21*self.s),self.accent)
        self.view.create_image(x-2,y+2,anchor="sw",image=self.pen_pointer,tags="cursor")

    def request_guide(self):
        if not self.guide_job:
            self.guide_job=self.after(42 if self.light else 17,self.paint_guide)

    def brush_cursor(self,x,y,radius):
        self.view.delete("cursor")
        radius=max(1,radius*self.ratio)
        if self.mode=="马赛克" and radius<4:
            self.shape_cursor(x,y)
            return
        if radius<=200:
            diameter=round(2*radius)
            if diameter!=getattr(self,"ring_size",None):
                self.ring_image=ImageTk.PhotoImage(art.brush_ring(diameter),master=self)
                self.ring_size=diameter
            self.view.create_image(x,y,image=self.ring_image,tags="cursor")
            return
        # For extreme zoom levels, avoid allocating a cursor larger than the viewport.
        for pad,color in ((1,"white"),(0,"#3139aa")):
            r=radius+pad
            self.view.create_oval(x-r,y-r,x+r,y+r,outline=color,width=1,tags="cursor")

    def paint_guide(self):
        self.guide_job=None
        if self.mode!="马赛克" or not self.points or not self.rect:
            return
        x,y,w,h=self.rect
        a,b,u,v=self.region
        points=cover.shape_points(self.image.size,self.points,self.paint_shape,self.region)
        pts=[(min(w-1,int((i-a+.5)*w/(u-a))),min(h-1,int((j-b+.5)*h/(v-b))))
             for i,j in points]
        size=max(1,min(3*max(w,h),round(self.diameters[self.paint_kind]*self.ratio)))
        shape={"圆形":"椭圆","正方形":"矩形"}.get(self.paint_shape,self.paint_shape)
        bounds,mask=cover.stencil((w,h),pts,shape,size)
        if self.paint_kind=="solid":
            painted=Image.new("RGB",mask.size,self.tint)
        else:
            if self.guide_fill is None:
                self.guide_fill=cover.guide_source(self.source("cover").image,self.region,
                                                   (w,h),self.paint_kind,self.block,self.ratio,self.light)
            painted=self.guide_fill.crop(bounds)
        painted.putalpha(mask)
        self.guide_photo=ImageTk.PhotoImage(painted,master=self)
        self.view.delete("guide")
        self.view.create_image(x+bounds[0],y+bounds[1],image=self.guide_photo,anchor="nw",tags="guide")
        if self.paint_shape=="画笔":
            self.brush_cursor(x+pts[-1][0],y+pts[-1][1],self.diameters[self.paint_kind]/2)

    def finish_paint(self,pts):
        self.cancel_guide()
        kind,shape=self.paint_kind,self.paint_shape
        if kind=="erase" and self.state.family!="cover":
            return
        pts=cover.shape_points(self.image.size,pts,shape,self.region)
        if shape!="画笔" and pts[0]==pts[-1]:
            return
        base=self.source("cover")
        image=self.image
        size,block,color=self.diameters[kind],self.block,self.tint
        first=self.state.family!="cover"
        def compute():
            changes=cover.patch(image,base.image,pts,kind,shape,size,block,color)
            if first and changes:
                bounds,patch=changes
                if patch.size==image.size:
                    return patch
                result=image.copy()
                result.paste(patch,bounds)
                return result
            return changes
        def done(result):
            if result is None:
                return
            if first:
                self.commit(result,stay=True,family="cover")
            else:
                self.apply_stroke(result)
        xs,ys=zip(*pts)
        pixels=image.width*image.height if first else (max(xs)-min(xs)+size)*(max(ys)-min(ys)+size)
        self.run("局部遮挡",compute,done,large=pixels>(2000000 if self.light else 5000000))

