"""Regression cases for real user actions across editor panels, including startup and shutdown."""
from pathlib import Path
from types import SimpleNamespace as Event
import time
import tkinter as tk
from PIL import Image, ImageDraw, ImageChops
from main import App

folder=Path("build/regressions")
folder.mkdir(parents=True,exist_ok=True)
path=folder/"test.png"
im=Image.new("RGBA",(600,400),"blue")
ImageDraw.Draw(im).rectangle((200,50,400,300),fill="yellow")
im.save(path)
app=App()
errors=[]
app.report_callback_exception=lambda *parts:errors.append(parts)


def wait():
    end=time.monotonic()+15
    app.update()
    while app.busy:
        time.sleep(.01)
        app.update()
        assert time.monotonic()<end
    app.update()
    assert not errors,errors


def event(x,y):
    a,b,w,h=app.rect
    return Event(x=a+x*w,y=b+y*h)


def drag(start,end):
    app.click(event(*start))
    app.drag(event(*end))
    app.release(event(*end))
    wait()


def start(category):
    app.load(path)
    wait()
    app.select(category)
    assert not app.back and not app.forward and app.image.tobytes()==im.tobytes()


# A very early failed drop can precede the first window Configure event.
app.load(folder/"missing.png")
wait()
assert app.path is None and app.hits
for light in (True,False):
    app.light=light
    start("抠图")
    app.tool("恢复画笔")
    drag((.25,.3),(.25,.3))
    assert not app.back and app.state.data
    app.tool("擦除")
    for _ in range(20):
        drag((.25,.3),(.25,.3))
    assert len(app.back)==1 and app.image.getpixel((150,120))[3]==0
    app.undo()
    assert app.image.tobytes()==im.tobytes() and app.mode=="擦除"
    app.redo()
    app.tool("恢复画笔")
    drag((.25,.3),(.25,.3))
    assert app.image.tobytes()==im.tobytes()

    start("抠图")
    app.tool("取色去底")
    app.variables["羽化"].set("0")
    app.segment((0,0))
    app.segment((300,130))
    assert not app.image.getchannel("A").getbbox()
    count=len(app.back)
    app.segment((0,0))
    assert len(app.back)==count and not app.image.getchannel("A").getbbox()
    app.undo()
    assert app.image.getpixel((300,130))[3]==255 and app.mode=="取色去底"
    app.redo()
    assert not app.image.getchannel("A").getbbox()

    start("基础处理")
    app.tool("裁切")
    app.center_crop(1,1)
    for _ in range(3):
        app.arm_crop()
        app.zoom_by(2)
        drag((.1,.1),(.9,.9))
        assert app.zoom==1 and app.region==(0,0,*app.image.size)
    assert len(app.back)==2
    app.restore_tool()
    assert app.image.tobytes()==im.tobytes()

    for shape in ("正方形","圆形"):
        for a,b in [((.72,.99),(.80,.12)),((.19,.1),(.12,.96))]:
            start("基础处理")
            app.tool("马赛克")
            app.set_paint("solid")
            app.set_shape(shape)
            app.zoom_by(3)
            left,top,right,bottom=app.region
            drag(a,b)
            diff=ImageChops.difference(im,app.image).getbbox(alpha_only=False)
            x,y,u,v=diff
            assert left<=x<u<=right and top<=y<v<=bottom and u-x==v-y,(diff,app.region)
            app.undo()
            assert im.tobytes()==app.image.tobytes()
            app.redo()
            assert ImageChops.difference(im,app.image).getbbox(alpha_only=False)==diff

    start("基础处理")
    app.tool("图片压缩")
    app.apply_numbers()
    saved=app.state.data
    for size in [(3,4),(1,1)]:
        app.tool("马赛克")
        app.set_paint("solid")
        app.set_shape("画笔")
        app.set_tint("#40cc84" if size[0]==3 else "#fd3593")
        drag((.4,.4),(.55,.6))
        app.tool("裁切")
        app.center_crop(*size)
    for _ in range(2):
        app.tool("裁切")
        app.restore_tool()
        assert app.state.family=="cover"
        app.tool("马赛克")
        app.restore_tool()
    assert app.state.family=="compress" and app.state.data==saved

    # A middle-button release cannot complete a stroke or a crop.
    start("基础处理")
    app.tool("马赛克")
    app.set_paint("solid")
    app.set_shape("画笔")
    app.zoom_by(2)
    pt=event(.45,.45)
    app.click(pt)
    app.view.event_generate("<ButtonRelease-2>",x=round(pt.x),y=round(pt.y))
    wait()
    assert app.points and not app.back
    app.escape()
    app.start_pan(pt)
    app.move_pan(event(.25,.3))
    app.end_pan(event(.25,.3))
    assert app.pan is None and not app.render_timer and not app.back
    stable=app.state
    app.load(folder/"missing.png")
    assert app.state is stable
    assert app.file_dialog(lambda **kw:None) is None
    def bad_dialog(**kw):
        app.load(path)
        raise tk.TclError("simulated dialog failure")
    assert app.file_dialog(bad_dialog) is None
    assert not app.in_dialog and app.state is stable

# A pending save failure must make the app usable again even if Close was clicked.
def failure():
    time.sleep(.03)
    raise OSError("simulated disk failure")

app.run("导出图片",failure,lambda _:None,large=True)
app.tk.call(app.protocol("WM_DELETE_WINDOW"))
wait()
assert app.winfo_exists() and not app.closing
assert app.state is stable
result=folder/"close-during-save.png"
def write():
    time.sleep(.04)
    im.save(result)
app.run("导出图片",write,lambda _:None,large=True)
app.tk.call(app.protocol("WM_DELETE_WINDOW"))
app.mainloop()
with Image.open(result) as check:
    assert check.tobytes()==im.tobytes()
assert not errors,errors
print("Startup, history, clipping, panning, failed dialogs and worker shutdown OK")

