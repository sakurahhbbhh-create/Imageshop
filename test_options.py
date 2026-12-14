"""Regression cases for repeated choices, the left panel and full-resolution export."""
from pathlib import Path
import sys
import time
import tkinter as tk
from types import SimpleNamespace
from PIL import Image, ImageDraw
from main import App
from image_io import export_image
import operations as op
import portrait


root=Path("build/options")
root.mkdir(parents=True,exist_ok=True)
path=root/"original.png"
image=Image.new("RGBA",(873,1087),"#2277dc")
d=ImageDraw.Draw(image)
for i in range(15,815,7):
    d.line((i,60,880-i,1020),fill=(249,i%150,180,255),width=3)
image.save(path)

app=App()
app.geometry("1060x700+30+30")
errors=[]
app.report_callback_exception=lambda *details:errors.append(details)
app.update()


def finish():
    deadline=time.monotonic()+12
    app.update()
    while app.busy:
        app.update()
        time.sleep(.01)
        assert time.monotonic()<deadline,"Worker timed out"
    app.update()
    assert not errors,errors
    assert app.grab_current() is None


def click_size(name):
    dims=op.PRESETS[name]
    i=next(i for i,v in app.preset_hits.items() if v==dims)
    x,y,a,b,_=app.hits[i]
    app.click(SimpleNamespace(x=(x+a)/2,y=(y+b)/2))


def check(expected):
    finish()
    assert app.image.size==expected.size,(app.mode,app.image.size,expected.size)
    assert app.image.tobytes()==expected.tobytes(),("accumulated edit",app.mode)


def type_value(key,n):
    entry=app.entries[key]
    entry.delete(0,tk.END)
    entry.insert(0,str(n))
    assert app.values[key]==n,(key,n,app.values)


app.load(path)
check(image)
app.select("证件照处理")
app.tool("证件照尺寸")
small=op.PRESETS["小一寸"]
big=op.PRESETS["大一寸"]
for mode in ("证件照尺寸","打印排版"):
    app.tool(mode)
    def output(size):
        return op.sheet(image,size) if mode=="打印排版" else op.resize(image,size,True)
    click_size("小一寸")
    check(output(small))
    assert app.mode==mode
    click_size("大一寸")
    check(output(big))
    assert app.mode==mode
    count=len(app.back)
    click_size("大一寸")
    assert len(app.back)==count
    app.undo()
    check(output(small))
    app.redo()
    check(output(big))
    assert app.mode==mode
    target=root/(mode+".png")
    export_image(path,app.state.data,app.image,app.state.fmt,target,app.state.dpi)
    with Image.open(target) as exported:
        assert round(exported.info["dpi"][0])==300
        assert exported.tobytes()==output(big).tobytes()
    app.cancel()
app.tool("自定义尺寸")
type_value("宽度",233)
type_value("高度",355)
app.apply_numbers()
check(op.resize(image,(233,355),True))
app.cancel()
app.tool("证件照尺寸")
click_size("大一寸")
check(op.resize(image,big,True))

# An earlier independent edit is retained in both sizes.
app.reset()
finish()
app.tool("更换底色")
app.choose_color("#0099ff")
finish()
assert app.image.getpixel((0,0)) == (0,153,255,255)
app.choose_color("#d82835")
base=op.flatten(portrait.extract(image),"#d82835").convert("RGBA")
check(base)
app.cancel()
app.tool("证件照尺寸")
click_size("小一寸")
finish()
click_size("大一寸")
check(op.resize(base,big,True))

app.reset()
finish()
app.select("基础处理")
app.tool("裁切")
app.center_crop(9,16)
app.center_crop(1,1)
check(image.crop((0,107,873,980)))
app.reset()
finish()
app.tool("调整尺寸")
app.toggle_lock()
for dims in [(200,170),(670,501)]:
    type_value("宽度",dims[0])
    type_value("高度",dims[1])
    app.apply_numbers()
    check(op.resize(image,dims))
app.reset()
finish()
app.tool("图片压缩")
for q in (25,92):
    type_value("质量",q)
    app.apply_numbers()
    finish()
    assert app.state.data==op.jpeg(image,q)
app.reset()
finish()
app.select("调色美化")
for label,kind in (("暖调","warm"),("冷调","cool"),("怀旧","sepia")):
    app.tool(label)
    check(op.effect(image,kind))

app.reset()
finish()
app.tool("手动调色")
finish()
for key,entry in app.entries.items():
    assert entry.winfo_x()+entry.winfo_width()<=app.viewport[0]
    assert entry.winfo_y()+entry.winfo_height()<=app.view.winfo_height()
assert not any(isinstance(o,tk.Toplevel) for o in app.winfo_children())
x1,x2,y,*_=app.sliders["亮度"]
for action,x in [("<ButtonPress-1>",x1),("<B1-Motion>",x2),("<ButtonRelease-1>",x2)]:
    app.view.event_generate(action,x=round(x),y=round(y))
    app.update()
assert app.variables["亮度"].get()=="100"
type_value("亮度",-23)
type_value("对比度",16)
app.toggle_theme()
finish()
assert app.dark and app.levels()==(-23,16,0,0)
assert app.image.tobytes()==image.tobytes()
app.apply_tune()
check(op.tune(image,(-23,16,0,0)))
type_value("亮度",13)
app.select("基础处理")
check(op.tune(image,(13,16,0,0)))
app.toggle_theme()
check(op.tune(image,(13,16,0,0)))
app.tool("右转 90°")
finish()
app.tool("左转 90°")
check(op.tune(image,(13,16,0,0)))

# Rapid preset clicks while the worker is still processing must honor the last click.
app.light=True
large=image.resize((1200,1610))
app.set_source(path,(b"",large,"PNG"))
app.select("证件照处理")
app.tool("打印排版")
click_size("小一寸")
assert app.busy
click_size("一寸")
click_size("大一寸")
check(op.sheet(large,big))
assert app.mode=="打印排版"
app.load(path)
check(image)
assert not app.back and not app.state.family
app.tk.call(app.protocol("WM_DELETE_WINDOW"))
print("Repeated choices, controls and export OK",sys.prefix)
