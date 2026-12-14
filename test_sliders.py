"""Exercise cached slider graphics and real Tk input at different display scales."""
from pathlib import Path
from PIL import Image
from main import App
from artwork import slider_thumb

app = App()
errors = []
app.report_callback_exception = lambda *args: errors.append(args)
app.update()
app.set_source(Path("slider.png"), (b"", Image.new("RGBA", (320, 240), "white"), "PNG"))


def pointer(event, x, y):
    app.view.event_generate(event, x=round(x), y=round(y))
    app.update()
    assert not errors, errors


def check_controls():
    assert app.sliders
    normal, hover, pressed = map(str, app.knobs)
    assert len({normal, hover, pressed}) == 3
    for key, (l, r, y, low, _, top) in app.sliders.items():
        item = "handle"+key
        assert app.view.type(item) == "image"
        assert app.view.itemcget(item, "image") == normal
        assert app.view.itemcget(item, "activeimage") == hover
        x, cy = app.view.coords(item)
        expected = round(l+(r-l)*min(1, (app.values[key]-low)/(top-low)))
        assert (x, cy) == (expected, y), key
        x0, _, x1, _ = app.view.bbox(item)
        assert 94*app.s <= x0 < x1 <= app.sidebar*app.s


try:
    sizes = []
    for geometry in ("780x560", "1160x740", "1730x1020"):
        app.geometry(geometry)
        app.update()
        app.select("调色美化")
        app.tool("手动调色")
        sizes.append(app.knobs[0].width())
        for dark in (False, True):
            if app.dark != dark:
                app.toggle_theme()
            check_controls()
            px = app.knobs[0].width()
            graphic = slider_thumb(px, app.surface, app.track, app.accent, "normal")
            alpha = graphic.getchannel("A")
            assert alpha.getpixel((0, 0)) == 0
            assert alpha.getpixel((px//2, px//2)) == 255
            assert len(alpha.getcolors()) > 10  # anti-aliased perimeter
            assert alpha.tobytes() == alpha.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()
            l, r, y, *_ = app.sliders["亮度"]
            app.variables["亮度"].set("-23")
            check_controls()
            x = app.view.coords("handle亮度")[0] + 5
            pointer("<ButtonPress-1>", x, y)
            assert app.values["亮度"] == -23
            assert app.view.itemcget("handle亮度", "image") == str(app.knobs[2])
            cached = tuple(app.knobs)
            for col, expected in ((l, -100), (x, -23), (r, 100)):
                pointer("<B1-Motion>", col, y)
                assert app.variables["亮度"].get() == str(expected)
                assert tuple(app.knobs) == cached
            pointer("<ButtonRelease-1>", r, y)
            assert app.active_slider is None
            check_controls()
            app.reset_tune()
        app.cancel()
    assert sizes[0] < sizes[1] < sizes[2], sizes

    for category, tool in (("基础处理", "马赛克"), ("基础处理", "调整尺寸"), ("基础处理", "图片压缩"),
                           ("证件照处理", "更换底色"), ("证件照处理", "自定义尺寸"),
                           ("抠图", "框选主体"), ("抠图", "取色去底"), ("抠图", "恢复画笔")):
        app.select(category)
        app.tool(tool)
        check_controls()
        if tool == "图片压缩":
            app.variables["上限"].set("4096")
            _, r, y, *_ = app.sliders["上限"]
            pointer("<ButtonPress-1>", r-3, y)
            pointer("<ButtonRelease-1>", r-3, y)
            assert app.values["上限"] == 4096
        if tool == "马赛克":
            for kind in ("solid", "erase", "mosaic"):
                app.set_paint(kind)
                check_controls()
    assert not errors, errors
    print("Slider scaling, antialiasing, light/dark, numeric and drag tests passed", sizes)
finally:
    app.tk.call(app.protocol("WM_DELETE_WINDOW"))
