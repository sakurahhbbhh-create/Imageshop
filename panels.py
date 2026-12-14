"""Inline editing controls. Widgets live next to, never over, the photo."""
from io import BytesIO
import tkinter as tk
from PIL import Image
import artwork as art
import operations as op

TONE=("亮度","对比度","饱和度","锐度")
RGB=("红","绿","蓝")
PARAMS={"调整尺寸":"resize","自定义尺寸":"custom_id","图片压缩":"compress"}
BACKGROUNDS=(("蓝底","#0099ff"),("白底","#ffffff"),("红底","#ff0000"))
HELP={
    "更换底色":"点底色自动换底，点照片可重新取样。",
    "取色去底":"点击背景去除相近颜色。\n容差越大，移除的颜色越多。",
    "框选主体":"拖动框住主体，四周留一圈背景。",
    "裁切":"先开启框选，或选择居中比例。",
    "证件照尺寸":"按比例居中裁切，输出 300 DPI。",
    "打印排版":"4 列 × 2 行，共 8 张。",
    "擦除":"按住鼠标涂抹要去掉的区域。",
    "恢复画笔":"涂抹恢复抠图前的像素。",
    "马赛克":"直接涂抹，画错可用橡皮擦。",
    "手动调色":"拖动滑条或输入 −100 至 100。",
    "调整尺寸":"输入宽度或高度，单位为像素。",
    "自定义尺寸":"按尺寸居中裁切，输出 300 DPI。",
    "图片压缩":"输出 JPEG，透明区域填白。",
}


class Settings:
    def init_controls(self):
        self.entries={}
        self.variables={}
        self.values={}
        self.pending=None
        self.active_slider=None
        self.locked=True
        self.writing=False
        self.sliders={}
        self.thumb=self.thumb_key=None

    def clear_controls(self):
        self.cancel_guide()
        self.points=[]
        self.pan=None
        self.crop_armed=False
        self.spectrum_rect=None
        if self.pending:
            self.after_cancel(self.pending)
            self.pending=None
        self.active_slider=None
        self.bg_cache=None
        self.thumb_key=self.thumb=None
        self.writing=True
        for entry in self.entries.values():
            entry.destroy()
        self.entries.clear()
        self.variables.clear()
        self.values.clear()
        self.sliders={}
        self.writing=False

    def settings(self,action):
        self.open_controls(next(k for k,v in PARAMS.items() if v==action))

    def open_controls(self,label):
        self.clear_controls()
        self.mode=label
        state=self.state
        if label=="马赛克":
            self.paint_kind="mosaic"
            self.paint_shape="画笔"
            self.shapes["mosaic"]="画笔"
            self.values.update(zip(RGB,bytes.fromhex(self.tint[1:])))
            self.values.update({"笔径":self.diameters["mosaic"],"色块":self.block})
        elif label=="手动调色":
            self.values.update(zip(TONE,self.applied_levels()))
        elif label in ("调整尺寸","自定义尺寸"):
            family="id" if label=="自定义尺寸" else "resize"
            dims=self.source(family).image.size
            if state.family==family and state.choice[0]==label:
                dims=state.choice[1]
            self.values.update(zip(("宽度","高度"),dims))
            self.locked=label=="调整尺寸" and (state.family!="resize" or state.choice[2])
            self.last_dim="宽度"
        elif label=="图片压缩":
            quality,kb=state.choice if state.family=="compress" else (85,0)
            self.values.update({"质量":quality,"上限":kb})
        elif label=="更换底色":
            if state.family=="background":
                _,_,self.color,self.tolerance,self.feather=state.choice
            self.values.update(zip(RGB,bytes.fromhex(self.color[1:])))
        elif (label,state.family) in (("取色去底","pick"),("框选主体","frame")):
            self.tolerance,self.feather=state.choice[-2:]
        self.values.update({"容差":self.tolerance,"羽化":self.feather,"半径":self.radius})
        self.render()

    def applied_levels(self):
        return self.state.choice if self.state and self.state.family=="tone" else (0,0,0,0)

    def levels(self):
        return tuple(self.values[k] for k in TONE)

    def tuning_changed(self):
        return self.mode=="手动调色" and self.levels()!=self.applied_levels()

    def apply_tune(self,after=None):
        if self.busy:
            return
        if self.pending:
            self.after_cancel(self.pending)
            self.pending=None
        if not self.tuning_changed():
            if after:
                after()
            return
        levels=self.levels()
        src=self.source("tone")
        def done(image):
            self.commit(image,stay=True,family="tone",choice=levels)
            if after:
                after()
        self.run("调色",lambda:op.tune(src.image,levels),done)

    def reset_tune(self):
        for key in TONE:
            self.set_number(key,0)
        self.render()

    def leave_panel(self):
        if self.tuning_changed():
            self.apply_tune(self.cancel)
        else:
            self.cancel()

    def preview_levels(self):
        self.pending=None
        if self.mode=="手动调色" and not self.busy:
            if self.dirty_header!=self.tuning_changed():
                self.render()
            else:
                self.draw_image()

    def apply_numbers(self):
        if self.busy:
            return
        label=self.mode
        if label=="手动调色":
            self.apply_tune()
        elif label=="图片压缩":
            q,kb=self.values["质量"],self.values["上限"]
            if self.state.family=="compress" and self.state.choice==(q,kb):
                return
            im=self.source("compress").image
            def compress():
                data=op.jpeg(im,q,kb*1024)
                with Image.open(BytesIO(data)) as src:
                    return src.convert("RGBA"),data
            self.run("压缩图片",compress,
                     lambda pair:self.commit(pair[0],fmt="JPEG",data=pair[1],dpi=300,
                                             stay=True,family="compress",choice=(q,kb)))
        elif label in ("调整尺寸","自定义尺寸"):
            dims=self.values["宽度"],self.values["高度"]
            if dims[0]*dims[1]>40000000 or max(dims)>20000:
                self.notice("单边最多 20000 像素，总计最多 4000 万像素")
                return
            if label=="自定义尺寸":
                self.preset(dims)
                return
            choice=(label,dims,self.locked)
            if self.state.family=="resize" and self.state.choice==choice:
                return
            im=self.source("resize").image
            self.run("调整尺寸",lambda:op.resize(im,dims),
                     lambda result:self.commit(result,stay=True,family="resize",choice=choice),
                     large=max(dims[0]*dims[1],im.width*im.height)>=1500000)
        else:
            self.finalize_field()

    def toggle_lock(self):
        self.locked=not self.locked
        if self.locked:
            self.link_dimensions(self.last_dim)
        self.render()

    def link_dimensions(self,name):
        self.last_dim=name
        if self.mode!="调整尺寸" or not self.locked:
            return
        w,h=self.source("resize").image.size
        other,ratio=("高度",h/w) if name=="宽度" else ("宽度",w/h)
        self.set_number(other,max(1,round(self.values[name]*ratio)))

    def set_number(self,key,n):
        self.values[key]=n
        if key in self.variables:
            self.writing=True
            self.variables[key].set(str(n))
            self.writing=False
            self.update_track(key)

    def change(self,key,n):
        self.values[key]=n
        if key in TONE:
            if self.pending:
                self.after_cancel(self.pending)
            self.pending=self.after(80 if self.light else 32,self.preview_levels)
        elif key in ("宽度","高度"):
            self.link_dimensions(key)
        elif key in RGB:
            color="#"+"".join(f"{self.values[k]:02x}" for k in RGB)
            if self.mode=="马赛克":
                self.set_tint(color,source="rgb")
            else:
                self.color=color
                self.view.itemconfigure("sample",fill=self.color)
        elif key=="笔径":
            self.diameters[self.paint_kind]=n
        elif key=="色块":
            self.block=n
        elif key=="半径":
            self.radius=n
        elif key=="容差":
            self.tolerance=n
        elif key=="羽化":
            self.feather=n
        self.update_track(key)

    def typed(self,key):
        if self.writing or key not in self.sliders or self.busy:
            return
        value=self.variables[key].get().strip()
        low,high=self.sliders[key][3:5]
        try:
            n=int(value)
        except ValueError:
            return
        if low<=n<=high:
            self.change(key,n)

    def finish_input(self,key):
        if self.writing or key not in self.sliders or key not in self.variables or self.busy:
            return
        low,high=self.sliders[key][3:5]
        try:
            n=int(self.variables[key].get().strip())
            n=min(high,max(low,n))
        except ValueError:
            n=self.values[key]
        if n!=self.values[key]:
            self.change(key,n)
        self.set_number(key,n)

    def input_return(self,key):
        self.finish_input(key)
        self.view.focus_set()
        self.apply_numbers()
        return "break"

    def finalize_field(self):
        if self.mode=="更换底色":
            self.segment(self.state.choice[0] if self.state.family=="background" else None)
        elif self.mode=="取色去底" and self.state.family=="pick":
            self.segment(self.state.choice[0])
        elif self.mode=="框选主体" and self.state.family=="frame":
            self.segment(None,self.state.choice[1])

    def slider_hit(self,e):
        pad=max(11,round(12*self.s))
        for key,(l,r,y,*_) in self.sliders.items():
            if l-pad<=e.x<=r+pad and abs(e.y-y)<=pad:
                return key

    def slider_down(self,e):
        key=self.slider_hit(e)
        if key is None:
            return False
        self.active_slider=key
        # Grabbing the edge of a thumb must not change the value on mouse-down.
        x,y=self.view.coords("handle"+key)
        radius=self.knobs[0].width()*10/28
        self.slider_grab=(e.x,self.values[key]) if (e.x-x)**2+(e.y-y)**2<=radius**2 else None
        self.style_thumb(key)
        self.slide(e.x)
        return True

    def style_thumb(self,key):
        normal,hover,pressed=self.knobs
        if self.active_slider==key:
            normal=hover=pressed
        self.view.itemconfigure("handle"+key,image=normal,activeimage=hover)

    def slider_up(self,x):
        key=self.active_slider
        self.slide(x)
        self.active_slider=None
        self.style_thumb(key)
        self.finalize_field()

    def slide(self,x):
        key=self.active_slider
        if key not in self.sliders:
            return
        l,r,y,low,high,scale_max=self.sliders[key]
        if self.slider_grab:
            start,value=self.slider_grab
            if x==start:
                n=value
            else:
                # Keep both ends reachable even when dragging from off-center.
                end,limit=(l,low) if x<start else (r,scale_max)
                weight=min(1,abs(x-start)/max(1,abs(end-start)))
                n=round(min(value,scale_max)*(1-weight)+limit*weight)
        else:
            n=round(low+(scale_max-low)*max(0,min(1,(x-l)/(r-l))))
        if n!=self.values[key]:
            # Share the entry's change handler so each movement updates once.
            self.variables[key].set(str(n))

    def update_track(self,key):
        if key not in self.sliders:
            return
        l,r,y,low,high,scale_max=self.sliders[key]
        pos=round(l+(r-l)*min(1,max(0,(self.values[key]-low)/(scale_max-low))))
        c=self.view
        start=round((l+r)/2) if low<0 else l
        half=max(2,round(2*self.s))
        c.coords("progress"+key,start,y-half,pos,y+half)
        c.coords("handle"+key,pos,y)

    def draw_slider(self,key):
        l,r,y,low,*_=self.sliders[key]
        half=max(2,round(2*self.s))
        # Reuse two rounded rail assets and the three thumb states across all rows.
        rail=self.asset(art.plate,r-l+2*half,2*half,half,self.track)
        color={"红":"#ec4e57","绿":"#1eac79","蓝":"#4386ee"}.get(key,self.accent)
        cap=self.asset(art.plate,2*half,2*half,half,color)
        self.on_screen.extend((rail,cap))
        c=self.view
        c.create_image(l-half,y,image=rail,anchor="w")
        c.create_image(round((l+r)/2) if low<0 else l,y,image=cap)
        c.create_rectangle(0,0,0,0,fill=color,outline="",tags="progress"+key)
        px=max(26,2*round(14*self.s))
        if len(self.sliders)==1:
            self.knobs=tuple(self.asset(art.slider_thumb,px,self.surface,self.track,self.accent,state)
                             for state in ("normal","hover","pressed"))
        c.create_image(0,0,tags="handle"+key)
        self.style_thumb(key)
        self.update_track(key)

    def number(self,key,y,lo,hi,title=None,scale_max=None,compact=False):
        s=self.s
        c=self.view
        l,r=round((self.left+9)*s),round((self.right-9)*s)
        width=54 if compact else 74
        if compact:
            l=round((self.left+(45 if key=="笔径" else 28))*s)
            r=round((self.right-width-20)*s)
        track=round((y if compact else y+29)*s)
        self.sliders[key]=(l,r,track,lo,hi,scale_max or hi)
        self.shown.add(key)
        self.text(self.left,y,title or key,15,self.sub,"medium","w")
        if key not in self.entries:
            var=tk.StringVar(master=self,value=str(self.values[key]))
            input_box=tk.Entry(c,textvariable=var,justify="center",relief="flat",bd=0,
                               highlightthickness=1,selectbackground="#575ce8",selectforeground="white")
            self.entries[key]=input_box
            self.variables[key]=var
            var.trace_add("write",lambda *_,k=key:self.typed(k))
            input_box.bind("<Return>",lambda e,k=key:self.input_return(k))
            input_box.bind("<FocusOut>",lambda e,k=key:self.finish_input(k))
            input_box.bind("<Escape>",lambda e:self.view.focus_set())
            input_box.bind("<FocusIn>",lambda e:e.widget.selection_range(0,"end"))
        entry=self.entries[key]
        entry.configure(bg=self.rail,fg=self.ink,insertbackground=self.ink,disabledbackground=self.rail,
                        disabledforeground=self.sub,font=self.face(self.latin_bold,round(15*s),False),
                        highlightbackground=self.divider,highlightcolor=self.accent,
                        state="disabled" if self.busy else "normal")
        entry.place(x=round((self.right-width)*s),y=round((y-15)*s),width=round(width*s),height=round(30*s))
        self.draw_slider(key)

    def choose_color(self,color):
        self.color=color
        for k,v in zip(RGB,bytes.fromhex(color[1:])):
            self.set_number(k,v)
        self.render()
        self.finalize_field()

    def option(self,y,label,fn,selected=False,description=None):
        h=52 if description else 43
        self.plate(self.middle,y,self.inner,h,10,self.selected if selected else self.surface,
                   self.accent if selected else self.divider)
        marker=None if selected else self.plate(self.middle,y,self.inner,h,10,
                                               self.hover_fill,self.dashed,state="hidden")
        self.text(self.left+13,y,label,15,self.accent if selected else self.ink,"medium","w")
        if description:
            self.text(self.right-35,y,description,14,self.sub,"regular","e",True)
        if selected:
            self.glyph(self.right-17,y,"check",17,self.accent)
        self.hit(self.middle,y,self.inner,h,fn,marker)

    def controls(self,h):
        name=self.mode
        x=self.middle
        self.button(self.left+42,101,98,"返回",self.leave_panel,"back",h=34)
        if name=="马赛克":
            self.paint_controls(h)
            return
        self.text(self.left,148,name,21,self.ink,"bold","w")
        help_text=HELP[name]
        if self.crop_armed:
            help_text="在右侧拖动框选，松开完成裁切。"
        self.text(self.left,177,help_text,13,self.hint,"regular","w")
        self.line(self.left,206,self.right,206)
        if name in ("证件照尺寸","打印排版"):
            for i,(label,size) in enumerate(op.PRESETS.items()):
                active=self.state.family=="id" and self.state.choice==(name,size)
                self.option(249+64*i,label,lambda v=size:self.preset(v),active,f"{size[0]} × {size[1]} px")
                self.preset_hits[len(self.hits)-1]=size
            if name=="打印排版":
                self.text(x,600,"6 × 4 英寸相纸   ·   300 DPI",14,self.sub)
            self.text(x,563,"切换规格时始终从同一张底图生成",13,self.hint)
        elif name=="裁切":
            self.button(x,244,self.inner,"取消框选" if self.crop_armed else "框选裁切",
                        self.arm_crop,"frame_crop","active" if self.crop_armed else "primary",43)
            for i,pair in enumerate([(1,1),(4,3),(3,4),(16,9),(9,16)]):
                self.option(303+52*i,f"居中裁切    {pair[0]} ∶ {pair[1]}",lambda v=pair:self.center_crop(*v),
                            not self.crop_armed and self.state.family=="crop" and self.state.choice==pair)
            self.button(x,575,self.inner,"恢复裁切前",self.restore_tool if self.state.family=="crop" else None,
                        "reset","border",43)
        elif name in ("擦除","恢复画笔"):
            self.number("半径",249,1,300,"画笔半径  px")
            self.button(x,346,self.inner,"切换画笔",self.swap,"repair","active",43)
        elif name in ("更换底色","取色去底","框选主体"):
            y=248
            if name=="更换底色":
                gap=self.inner/3
                for i,(label,col) in enumerate(BACKGROUNDS):
                    bx=self.left+(i+.5)*gap
                    self.plate(bx,245,gap-6,54,10,self.rail,self.accent if self.color==col else self.divider)
                    self.plate(bx,235,18,18,9,col,"#cfd5e5")
                    self.text(bx,257,label,13,self.sub)
                    self.hit(bx,245,gap-6,54,lambda v=col:self.choose_color(v))
                    self.background_hits[len(self.hits)-1]=col
                self.view.create_rectangle(self.left*self.s,284*self.s,self.right*self.s,296*self.s,
                                           fill=self.color,outline=self.divider,tags="sample")
                for i,key in enumerate(RGB):
                    self.number(key,323+42*i,0,255,"RGB"[i],compact=True)
                self.button(x,453,self.inner,"应用自选底色",self.finalize_field,style="border",h=36)
                y=498
            self.number("容差",y,0,255)
            self.number("羽化",y+62,0,8,"羽化  px")
        elif name=="手动调色":
            for i,key in enumerate(TONE):
                self.number(key,243+i*73,-100,100)
            self.button(self.left+43,548,86,"重置",self.reset_tune,style="border",h=43)
            self.button(self.right-(self.inner-96)/2,548,self.inner-96,"应用",self.apply_tune,
                        "check","primary",43)
            self.text(x,597,"切换工具或导出时自动应用",13,self.hint)
        elif name in PARAMS:
            if name=="图片压缩":
                self.number("质量",246,1,100,"JPEG 质量")
                self.number("上限",332,0,9999999,"大小上限  KB",2048)
                self.text(self.left,404,"上限为 0 时不限制文件大小。",13,self.hint,"regular","w")
                self.text(self.left,428,"导出时选择 JPG 保留压缩结果。",13,self.hint,"regular","w")
            else:
                src=self.source("resize" if name=="调整尺寸" else "id").image
                limit=min(20000,max(2048,2*max(src.size)))
                self.number("宽度",246,1,20000,"宽度  px",limit)
                self.number("高度",332,1,20000,"高度  px",limit)
                if name=="调整尺寸":
                    self.button(x,410,self.inner,"已锁定比例" if self.locked else "锁定宽高比",
                                self.toggle_lock,"lock","active" if self.locked else "border")
                self.text(x,460,f"底图尺寸   {src.width} × {src.height} px",14,self.sub)
            self.button(x,513,self.inner,"应用",self.apply_numbers,"check","primary",44)

