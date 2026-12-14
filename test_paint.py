"""Pointer, zoom, local undo and non-destructive crop checks, also run in the portable build."""
import time
from pathlib import Path
from types import SimpleNamespace as Event
import tkinter as tk
from PIL import Image, ImageDraw
import operations as op
from image_io import export_image
from main import App

folder = Path("build/paint")
folder.mkdir(exist_ok=True, parents=True)
source = folder / "标注测试.png"
image = Image.new("RGBA", (480, 360), "white")
draw = ImageDraw.Draw(image)
for i in range(0, image.width, 2):
    draw.line((i, 0, i, 359), fill="#213564")
draw.rectangle((210, 230, 260, 260), fill=(31, 50, 200, 0))
image.save(source)
app = App()
errors = []
app.report_callback_exception = lambda *details: errors.append(details)
app.geometry("780x560+25+25")
app.update()


def wait():
    deadline = time.monotonic() + 15
    app.update()
    while app.busy:
        assert time.monotonic() < deadline, "timeout"
        time.sleep(.01)
        app.update()
    assert not errors, errors


def event(i, j):
    x, y, w, h = app.rect
    a, b, u, v = app.region
    assert a <= i < u and b <= j < v
    return Event(x=x+(i-a+.5)*w/(u-a), y=y+(j-b+.5)*h/(v-b))


def stroke(*pts, preview=False):
    app.click(event(*pts[0]))
    for pt in pts[1:]:
        app.drag(event(*pt))
    if preview:
        time.sleep(.065)
        wait()
        assert app.view.find_withtag("guide")
    app.release(event(*pts[-1]))
    wait()
    assert not app.view.find_withtag("guide")


def type_in(key, value):
    entry = app.entries[key]
    entry.delete(0, tk.END)
    entry.insert(0, str(value))


def matches(expected):
    wait()
    assert app.image.size == expected.size
    assert app.image.tobytes() == expected.tobytes()


def press(label):
    matches = [i for i in app.view.find_all() if app.view.type(i) == "text"
               and app.view.itemcget(i, "text") == label]
    for item in reversed(matches):
        x, y = app.view.coords(item)
        e = Event(x=round(x), y=round(y))
        if app.hit_index(e) is not None:
            app.click(e)
            app.release(e)
            wait()
            return
    raise AssertionError("missing button " + label)


app.load(source)
wait()
app.select("调色美化")
app.tool("冷调")
base = op.effect(image, "cool")
matches(base)
app.select("基础处理")
press("马赛克")
assert app.paint_kind == "mosaic" and app.paint_shape == "画笔"
app.hover(event(150, 120))
assert app.view.cget("cursor")=="none" and app.view.find_withtag("cursor")
for shape in ("矩形","椭圆","正方形","圆形"):
    press(shape)
    stroke((160, 100), (75, 50), preview=True)
    assert app.image.getpixel((120, 80)) != base.getpixel((120, 80))
    assert (app.image.getpixel((120, 28)) != base.getpixel((120, 28))) == (shape in ("正方形","圆形"))
    app.undo()
    matches(base)
press("画笔")
for key, end in (("笔径", 500), ("色块", 180)):
    l, r, cy, *_ = app.sliders[key]
    for action, x in (("<ButtonPress-1>", l), ("<B1-Motion>", r), ("<ButtonRelease-1>", r+1)):
        app.view.event_generate(action, x=round(x), y=round(cy))
        wait()
    assert app.values[key] == end
type_in("笔径", 13)
type_in("色块", 16)
assert app.block == 16 and app.diameters["mosaic"] == 13
# An L-shaped brush should leave the other corner completely alone.
path = ((60, 56), (178, 56), (178, 159))
stroke(*path, preview=True)
mosaic = app.image.copy()
expected = base.crop((96, 48, 112, 64)).reduce(16).getpixel((0, 0))
assert mosaic.getpixel((100, 56)) == expected != base.getpixel((100, 56))
assert mosaic.getpixel((60, 150)) == base.getpixel((60, 150))
count = len(app.back)
stroke(*path)
matches(mosaic)
assert len(app.back) == count
# A different grid is always generated from the same unpainted source pixels.
type_in("色块", 9)
stroke(*path)
assert app.image.getpixel((100, 56)) == base.crop((99, 54, 108, 63)).reduce(9).getpixel((0, 0))
app.undo()
matches(mosaic)
type_in("色块", 16)
press("橡皮擦")
type_in("笔径", 9)
stroke((100, 56), preview=True)
assert app.image.getpixel((100, 56)) == base.getpixel((100, 56))
assert app.image.getpixel((112, 56)) == mosaic.getpixel((112, 56))
part = app.image.copy()
app.undo()
matches(mosaic)
app.redo()
matches(part)
press("马赛克")
assert app.variables["笔径"].get() == "13"
press("纯色遮挡")
app.toggle_theme()
wait()
assert not app.grab_current() and app.paint_shape == "画笔"
for key in app.shown:
    entry = app.entries[key]
    assert entry.winfo_x()+entry.winfo_width() <= app.viewport[0]
    assert entry.winfo_y()+entry.winfo_height() <= app.view.winfo_height()
x, y, w, h = app.spectrum_rect
assert w / h < 2.5
app.click(Event(x=x+2, y=y+2))
app.drag(Event(x=x+w//2, y=y+h//2))
app.release(Event(x=x+w//2, y=y+h//2))
rgb = app.spectrum_image.getpixel((w//2, h//2))
assert app.tint == "#%02x%02x%02x" % rgb
assert tuple(app.values[k] for k in ("红","绿","蓝")) == rgb
for key, channel in zip(("红","绿","蓝"),(7,200,154)):
    type_in(key,channel)
assert app.variables["色值"].get() == "#07C89A"
left,right,cy,*_=app.sliders["绿"]
app.click(Event(x=left,y=cy))
app.drag(Event(x=right,y=cy))
app.release(Event(x=right,y=cy))
assert app.variables["色值"].get()=="#07FF9A"
type_in("色值", "#A409E3")
assert tuple(app.values[k] for k in ("红","绿","蓝")) == (164,9,227)
type_in("笔径", 11)
assert app.tint == "#a409e3"
color = (164, 9, 227, 255)
app.zoom_by(2)
stroke((174, 168), (231, 160), (253, 195), preview=True)
assert app.image.getpixel((231, 160)) == color
for shape in ("矩形", "椭圆", "正方形", "圆形"):
    press(shape)
    count = len(app.back)
    stroke((245, 166))
    assert count == len(app.back)
    stroke((290, 215), (190, 145), preview=True)
    assert app.image.getpixel((240, 180)) == color, shape
    assert (app.image.getpixel((192, 212)) == color) == (shape in ("矩形", "正方形")), shape
    app.undo()
press("矩形")
stroke((198, 220), (277, 265))
assert app.image.getpixel((240, 242)) == color
press("橡皮擦")
stroke((240, 242))
assert app.image.getpixel((240, 242)) == base.getpixel((240, 242))
assert app.image.getpixel((240, 242))[3] == 0 and app.image.getpixel((255, 242)) == color
press("纯色遮挡")
assert app.paint_shape == "矩形" and app.tint == "#a409e3"
press("橡皮擦")
painted = app.image.copy()
target = folder / "局部擦除.png"
export_image(source, app.state.data, app.image, app.state.fmt, target, app.state.dpi)
with Image.open(target) as exported:
    matches(exported)
app.fit_image()
# Keyboard cancellation must not commit a delayed guide or an incomplete stroke.
app.click(event(174, 168))
app.drag(event(200, 167))
app.escape()
app.release(event(200, 167))
matches(painted)
press("返回")
press("裁切")
stroke((33, 32), (300, 230))
matches(painted)
press("框选裁切")
stroke((33, 32), (300, 230), preview=True)
matches(painted.crop((33, 32, 301, 231)))
assert not app.crop_armed and app.mode == "裁切"
press("框选裁切")
assert app.displayed_image.size == painted.size
app.escape()
assert not app.crop_armed
matches(painted.crop((33, 32, 301, 231)))
app.center_crop(1, 1)
matches(painted.crop((60, 0, 420, 360)))
press("框选裁切")
stroke((430, 315), (11, 45))
cropped = painted.crop((11, 45, 431, 316))
matches(cropped)
press("恢复裁切前")
matches(painted)
app.undo()
matches(cropped)
app.redo()
matches(painted)
press("返回")
press("马赛克")
press("橡皮擦")
stroke((255, 242))
assert app.image.getpixel((255, 242))[3] == 0
press("清除本次遮挡")
matches(base)
assert app.state.family == "filter"
app.undo()
assert app.image.getpixel((255, 242))[3] == 0
app.redo()
matches(base)
app.select("调色美化")
app.tool("怀旧")
matches(op.effect(image, "sepia"))

# Restoring after crop must retain a compressed JPEG byte-for-byte.
app.select("基础处理")
app.tool("图片压缩")
app.apply_numbers()
wait()
compressed = app.state.data
assert compressed
app.tool("裁切")
app.center_crop(1, 1)
app.restore_tool()
assert app.state.data == compressed and app.state.fmt == "JPEG"
assert app.state.dpi == 300
app.load(source)
matches(image)
assert not app.back and not app.crop_armed

# A large first stroke runs in a worker. Subsequent small edits store local undo patches.
app.light = True
big = image.resize((2100, 1500), Image.Resampling.NEAREST)
app.set_source(source, (b"", big, "PNG"))
press("马赛克")
type_in("笔径", 72)
stroke((123, 110), (409, 146), preview=True)
assert app.image.getpixel((220, 122)) != big.getpixel((220, 122))
press("橡皮擦")
stroke((220, 122))
assert app.image.getpixel((220, 122)) == big.getpixel((220, 122))
assert app.back[-1].pixels.width < 100
press("清除本次遮挡")
matches(big)
press("马赛克")
type_in("色块", 29)
stroke((0, 0), (2099, 1499), preview=True)
cells = big.reduce(29)
for x in (0, 511, 512, 1024, 1536, 2047, 2099):
    y = round(x*1499/2099)
    assert app.image.getpixel((x, y)) == cells.getpixel((x//29, y//29))
assert app.image.getpixel((100, 1400)) == big.getpixel((100, 1400))
press("橡皮擦")
type_in("笔径", 86)
stroke((2099, 1499), (0, 0))
matches(big)
app.tk.call(app.protocol("WM_DELETE_WINDOW"))
print("Paint, eraser, shapes, crop, history and export OK")
