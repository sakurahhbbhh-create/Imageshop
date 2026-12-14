"""Exercise the actual editor, including full-resolution export and history."""
from pathlib import Path
from types import SimpleNamespace
from PIL import Image, ImageDraw
from main import App
from image_io import export_image
import operations as op
import time

root = Path("build/editor")
root.mkdir(parents=True,exist_ok=True)
source = root/"input.png"
im = Image.new("RGB",(600,400),"blue")
ImageDraw.Draw(im).rectangle((150,80,350,350),fill="yellow")
im.save(source)
app=App()
app.update()
app.load(source)
for size in ("780x560","1280x740","1740x1000"):
    app.geometry(size)
    app.update()
    app.render()
    for category in app.__dict__.get("categories",["抠图","基础处理","证件照处理"]):
        app.select(category)
        assert all(x>=0 and x2<=app.view.winfo_width()+1 for x,y,x2,y2,fn in app.hits)
    print(size,app.scale,app.rect)
app.select("基础处理")
app.tool("水平镜像")
assert app.image.getpixel((440,100))[:3]==(255,255,0)
app.tool("垂直镜像")
app.tool("左转 90°")
assert app.image.size==(400,600)
app.undo()
app.redo()
target=root/"result.png"
def save():
    export_image(source,app.state.data,app.image,app.state.fmt,target,app.state.dpi)
save()
assert Image.open(target).size==(400,600)
app.tool("右转 90°")
app.reset()
assert app.image.size==(600,400)
app.tool("裁切")
x,y,w,h=app.rect
app.click(SimpleNamespace(x=x+5,y=y+5))
app.release(SimpleNamespace(x=x+w/2,y=y+h/2))
assert app.image.size==(600,400) and not app.crop_armed
app.arm_crop()
app.click(SimpleNamespace(x=x+5,y=y+5))
app.release(SimpleNamespace(x=x+w/2,y=y+h/2))
assert app.image.width<310 and not app.crop_armed
app.restore_tool()
assert app.image.size==(600,400)
app.reset()
app.select("证件照处理")
app.tool("更换底色")
app.choose_color("#0099ff")
assert app.image.getpixel((0,0))[:3]==(0,153,255)
app.reset()
app.tool("证件照尺寸")
app.preset(op.PRESETS["一寸"])
save()
with Image.open(target) as saved:
    assert saved.size==(295,413)
    assert round(saved.info["dpi"][0])==300
app.reset()
app.select("抠图")
app.tool("取色去底")
app.segment((0,0))
save()
assert Image.open(target).getpixel((0,0))[3]==0
app.tool("恢复画笔")
x,y,w,h=app.rect
e=SimpleNamespace(x=x+w/10,y=y+h/10)
app.click(e)
app.release(e)
assert app.image.getpixel((60,40))[3]==255
app.reset()
app.select("抠图")
app.tool("框选主体")
app.segment(None,(110,60,380,380))
assert app.image.getpixel((230,100))[3]==255
assert app.image.getpixel((115,70))[3]==0
app.tool("边缘柔化")
assert len(op.jpeg(app.image,90,10240))<=10240
assert op.resize(app.image,(150,100)).size==(150,100)
import tkinter as tk
for operation,values in [("resize",(300,200)),("custom_id",(295,413)),("compress",(80,40))]:
    app.settings(operation)
    assert app.grab_current() is None
    keys=("质量","上限") if operation=="compress" else ("宽度","高度")
    for key,value in zip(keys,values):
        app.variables[key].set(str(value))
    app.apply_numbers()
    if operation=="compress":
        assert app.state.fmt=="JPEG" and len(app.state.data)<=40960
    else:
        assert app.image.size==values
app.tk.call(app.protocol("WM_DELETE_WINDOW"))
print("PASS")
