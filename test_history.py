"""Compare every undo/redo with the saved pixels from a repeatable editing session.

Run python test_history.py [seed] [rounds] for a longer or different sequence.
"""
import hashlib
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace

from PIL import Image, ImageDraw
from main import App


def digest(data):
    return hashlib.sha256(data).digest() if data is not None else None


def snapshot(state):
    """Capture by value, since brush history changes an image in place."""
    def pixels(image):
        if image is not None:
            return image.mode, image.size, digest(image.tobytes())

    base = state.base
    original = (pixels(base.image), pixels(base.layer), base.fmt, base.dpi, digest(base.data)) if base else None
    return (pixels(state.image), pixels(state.layer), original,
            state.fmt, state.dpi, state.family, state.choice, digest(state.data))


def exercise(seed, rounds):
    rng = random.Random(seed)
    folder = Path("build/histories")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/"gradient.png"
    photo = Image.new("RGBA", (131,109), "#8abdcc")
    draw = ImageDraw.Draw(photo)
    for i in range(56):
        draw.line((20+i,16,100-i,72), fill=(i*4,90,110+2*i,255), width=2)
    draw.ellipse((67,52,101,75), fill="#f58538")
    photo.save(path)

    app = App()
    errors = []
    app.report_callback_exception = lambda *args: errors.append(args)
    app.geometry("810x580")
    app.update()

    def point(u,v):
        x,y,w,h = app.rect
        return SimpleNamespace(x=x+w*u, y=y+h*v)

    def stroke():
        x,y = rng.uniform(.1,.9),rng.uniform(.1,.9)
        app.click(point(x,y))
        app.drag(point(x+.06,y-.06))
        app.release(point(x+.1,y))

    def idle():
        deadline = time.monotonic()+15
        app.update()
        while app.busy:
            time.sleep(.02)
            app.update()
            assert time.monotonic() < deadline, app.busy
        assert not errors, errors

    def action():
        app.cancel()
        tool = rng.choice(["滤镜","尺寸","抠图","调色","换底", *(["画"]*5),"撤画","裁切","裁切",
                           "撤裁","擦除","擦除","恢复画笔","压缩","旋转","柔化","框选","还原"])
        actions.append(tool)
        if tool=="滤镜":
            app.select("调色美化")
            app.tool(rng.choice(["黑白","暖调","冷调","怀旧","自动对比"]))
        elif tool=="调色":
            app.select("调色美化")
            app.tool("手动调色")
            app.variables[rng.choice(["亮度","对比度","锐度","饱和度"])].set(str(rng.randint(-65,70)))
            app.apply_tune()
        elif tool=="换底":
            app.select("证件照处理")
            app.tool("更换底色")
            app.choose_color(rng.choice(["#ffaa33","#ffffff","#0066ff"]))
        elif tool in ("抠图","擦除","恢复画笔","柔化","框选"):
            app.select("抠图")
            if tool=="抠图":
                app.tool("取色去底")
                app.segment((0,0))
            elif tool=="柔化":
                app.tool("边缘柔化")
            elif tool=="框选":
                app.tool("框选主体")
                app.click(point(.1,.1))
                app.release(point(.9,.9))
            else:
                app.tool(tool)
                app.radius = rng.randint(1,9)
                stroke()
        else:
            app.select("基础处理")
            if tool in ("画","撤画"):
                app.tool("马赛克")
                if tool=="撤画":
                    app.restore_tool()
                else:
                    app.set_paint(rng.choice(["mosaic","solid","solid","solid","erase"]))
                    if app.paint_kind=="solid":
                        app.set_tint("#%06x"%rng.randrange(16777216))
                        app.set_shape(rng.choice(["画笔","圆形","矩形","正方形","椭圆"]))
                    stroke()
            elif tool in ("裁切","撤裁"):
                app.tool("裁切")
                if tool=="撤裁":
                    app.restore_tool()
                else:
                    app.center_crop(*rng.choice([(1,1),(4,3),(3,4)]))
            elif tool=="还原":
                app.reset()
            elif tool=="尺寸":
                app.tool("调整尺寸")
                if app.locked:
                    app.toggle_lock()
                app.variables["宽度"].set(str(rng.randrange(60,145)))
                app.variables["高度"].set(str(rng.randrange(60,145)))
                app.apply_numbers()
            elif tool=="压缩":
                app.tool("图片压缩")
                app.variables["质量"].set(str(rng.randrange(40,97)))
                app.apply_numbers()
            else:
                app.tool(rng.choice(["水平镜像","左转 90°","垂直镜像"]))
        idle()
        app.cancel()
        idle()

    def verify(expected, operation):
        idle()
        actual = snapshot(app.state)
        assert actual==expected, (seed,case,operation,actions,expected,actual)

    count = undos = redos = 0
    try:
        for case in range(rounds):
            app.light = bool(case%2)
            app.load(path)
            idle()
            actions = []
            states = [snapshot(app.state)]
            for i in range(rng.randrange(12,30)):
                marker = app.back[-1] if app.back else None
                action()
                count += 1
                if app.back and app.back[-1] is not marker:
                    states.append(snapshot(app.state))
                else:
                    verify(states[-1],"unchanged")
                assert len(app.back)<=(6 if app.light else 16)
                if i%8==7 and len(app.back)>=3:
                    for step in (-2,-3):
                        app.undo()
                        verify(states[step],"partial undo")
                        undos += 1
                    for step in (-2,-1):
                        app.redo()
                        verify(states[step],"partial redo")
                        redos += 1
            index = len(states)-1
            while app.back:
                app.undo()
                index -= 1
                undos += 1
                verify(states[index],"undo")
            while app.forward:
                app.redo()
                index += 1
                redos += 1
                verify(states[index],"redo")
            verify(states[-1],"final")
    finally:
        app.tk.call(app.protocol("WM_DELETE_WINDOW"))
    print("History OK, seed",seed,"rounds",rounds,"actions",count,"undo",undos,"redo",redos)


if __name__=="__main__":
    exercise(int(sys.argv[1]) if len(sys.argv)>1 else 519,
             int(sys.argv[2]) if len(sys.argv)>2 else 6)
