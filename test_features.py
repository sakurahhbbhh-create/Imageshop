"""Run in CPython or directly in the assembled portable runtime, no external fixtures."""
import sys
import time
import tkinter as tk
from types import SimpleNamespace
from pathlib import Path
from PIL import Image, ImageDraw
import operations as op
from image_io import export_image
from main import App

work=Path("build/features")
work.mkdir(parents=True,exist_ok=True)
fixture=work/"示例.png"
im=Image.new("RGBA",(450,300),"#d1e1fc")
ImageDraw.Draw(im).rectangle((100,50,250,220),fill="#e83864")
im.save(fixture)
app=App()
errors=[]
app.report_callback_exception=lambda *args:errors.append(args)
app.update()

def finish():
    timeout=time.monotonic()+15
    while app.busy:
        app.update()
        assert time.monotonic()<timeout,"worker did not finish"
        time.sleep(.01)
    assert not errors,errors

app.load(fixture)
finish()
for mode in ("auto","mono","warm","cool","sepia"):
    example=im.copy()
    example.putpixel((0,0),(41,21,99,0))
    out=op.effect(example,mode)
    assert out.getchannel("A").tobytes()==example.getchannel("A").tobytes()
    assert out.size==im.size
app.select("调色美化")
app.tool("手动调色")
app.update()
assert app.grab_current() is None
assert len(app.sliders)==4
app.variables["亮度"].set("-20")
app.update()
app.apply_tune()
finish()
assert app.image.getpixel((20,20))[0]<im.getpixel((20,20))[0]
app.undo()
app.select("证件照处理")
app.tool("打印排版")
app.preset(op.PRESETS["二寸"])
finish()
assert sorted(app.image.size)==[1200,1800]
target=work/"sheet.png"
export_image(fixture,None,app.image,app.state.fmt,target,app.state.dpi)
with Image.open(target) as sheet:
    assert round(sheet.info["dpi"][0])==300
app.undo()
app.select("基础处理")
app.tool("马赛克")
app.set_paint("solid")
app.set_shape("矩形")
app.zoom_by(2)
x,y,w,h=app.rect
app.click(SimpleNamespace(x=x+w*.41,y=y+h*.4))
app.release(SimpleNamespace(x=x+w*.55,y=y+h*.6))
assert app.image.getpixel((225,150))==(24,27,40,255)
assert app.image.getpixel((0,0))==im.getpixel((0,0))
app.undo()
app.fit_image()
app.select("抠图")
app.tool("取色去底")
app.feather=0
app.segment((0,0))
app.tool("擦除")
x,y,w,h=app.rect
pt=SimpleNamespace(x=x+w/3,y=y+h/3)
app.click(pt)
app.release(pt)
assert app.image.getpixel((150,100))[3]==0
app.undo()
assert app.image.getpixel((150,100))[3]==255
app.redo()
assert app.image.getpixel((150,100))[3]==0
app.tool("恢复画笔")
app.click(pt)
app.release(pt)
assert app.image.getpixel((150,100))[3]==255
app.cancel()
app.tool("裁去透明边")
assert app.image.size==(151,171)
app.reset()
app.select("基础处理")
# Undo memory caps, mode switching, worker serialization and UI event loop.
if not app.light:
    app.toggle_light()
for i in range(9):
    app.tool("水平镜像")
assert len(app.back)<=6
large=im.resize((2304,1536))
large.save(work/"large.png",format="PNG")
app.load(work/"large.png")
finish()
app.tool("左转 90°")
assert app.busy
finish()
assert app.image.size==(1536,2304)
app.select("抠图")
app.tool("取色去底")
app.segment((0,0))
finish()
assert app.image.getpixel((0,0))[3]==0
app.undo()
app.select("调色美化")
app.tool("怀旧")
finish()
assert app.image.size==(1536,2304)
app.tk.call(app.protocol("WM_DELETE_WINDOW"))
print("Features OK",sys.prefix)

