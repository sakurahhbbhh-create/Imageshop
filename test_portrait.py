"""Known mattes, print geometry, and real one-click background buttons."""
from pathlib import Path
from types import SimpleNamespace
import time
from PIL import Image, ImageDraw, ImageChops, ImageStat
from main import App
from panels import BACKGROUNDS
import operations as op
import portrait

def check_print():
    for name, (w,h) in op.PRESETS.items():
        paper=op.sheet(Image.new("RGBA",(w,h),"black"),(w,h))
        assert paper.size==(1800,1200)
        # Count the actual strips of solid photo pixels, ignoring the thin trim lines.
        mask=paper.getchannel("R").point([255]+[0]*255)
        def runs(flags):
            result=[]
            length=0
            for flag in list(flags)+[0]:
                if flag:
                    length+=1
                elif length:
                    result.append(length)
                    length=0
            return result
        cols,rows=mask.getprojection()
        assert runs(cols)==[w]*4 and runs(rows)==[h]*2,name
        assert mask.histogram()[255]==w*h*8,name
        # All margins and gutters must fit, including the tallest 2-inch preset.
        gap_x=min(24,(1800-4*w)//5)
        gap_y=min(24,(1200-2*h)//3)
        x,y,u,v=mask.getbbox()
        assert u-x==4*w+3*gap_x and v-y==2*h+gap_y,name
        assert min(x,1800-u)>=gap_x and min(y,1200-v)>=gap_y,name

def fixture():
    # An uneven blue backdrop, a dark foreground, thin wisps, and a shirt
    # of the backdrop colour touching the bottom edge but isolated on both sides.
    size=(440,560)
    bg=Image.new("RGB",(2,2))
    bg.putdata([(70,164,239),(33,122,198),(31,129,202),(8,83,139)])
    bg=bg.resize(size,Image.Resampling.BILINEAR,box=(.5,.5,1.5,1.5))
    matte=Image.new("L",(size[0]*4,size[1]*4),0)
    d=ImageDraw.Draw(matte)
    d.ellipse((341,155,1413,1589),255)
    d.ellipse((15,1457,1745,2859),255)
    d.rectangle((716,1210,1044,1750),255)
    for i in range(10):
        d.line((551+i*20,398,342+i*35,284-i*14),255,width=5)
    matte=matte.resize(size,Image.Resampling.LANCZOS)
    fg=Image.new("RGB",size,(33,27,38))
    ImageDraw.Draw(fg).polygon([(150,420),(280,420),(305,559),(120,559)],fill=(44,128,203))
    source=Image.composite(fg,bg,matte).convert("RGBA")
    return source,fg,matte

def check_matte():
    source,fg,matte=fixture()
    target=Image.composite(fg,Image.new("RGB",source.size,"#ff0000"),matte)
    legacy=op.cutout(source,(0,0),40,1,local=True)
    result=portrait.extract(source)
    def error(im):
        diff=ImageChops.difference(op.flatten(im,"#ff0000"),target)
        return sum(ImageStat.Stat(diff).mean)/3
    old,new=error(legacy),error(result)
    print("Synthetic portrait mean RGB error (0..255):",round(old,3),"->",round(new,3))
    assert new<old and new<2
    assert result.getpixel((200,550))==source.getpixel((200,550))
    assert result.getpixel((415,285))[3]==0
    # A pixel mixed halfway between a key colour and a foreground colour
    # should retain its coverage but not carry half the blue into the new red.
    edge=Image.new("RGBA",(120,160),(0,150,240,255))
    pen=ImageDraw.Draw(edge)
    pen.rectangle((42,40,84,123),fill=(40,30,20,255))
    pen.line((41,40,41,123),fill=(20,90,130,255))
    extracted=portrait.extract(edge)
    got=op.flatten(extracted,"#ff0000").getpixel((41,65))
    assert max(abs(a-b) for a,b in zip(got,(148,15,10)))<=2,got
    assert portrait.extract(extracted).tobytes()==extracted.tobytes()
    white=Image.new("RGBA",(155,201),"white")
    ImageDraw.Draw(white).rectangle((33,0,132,200),fill="#ffd6ac")
    change=op.flatten(portrait.extract(white),"#0099ff")
    assert change.getpixel((25,100))==change.getpixel((140,100))==(0,153,255)
    assert change.getpixel((77,100))==(255,214,172)

def check_buttons():
    app=App()
    errors=[]
    app.report_callback_exception=lambda *args: errors.append(args)
    app.update()
    def click(col):
        index=next(i for i,v in app.background_hits.items() if v==col)
        x,y,a,b,_=app.hits[index]
        e=SimpleNamespace(x=(x+a)/2,y=(y+b)/2)
        app.click(e)
        app.release(e)
    def wait():
        deadline=time.monotonic()+12
        while app.busy:
            app.update()
            assert time.monotonic()<deadline
            time.sleep(.01)
        app.update()
        assert not errors,errors
    try:
        im,_,_=fixture()
        app.set_source(Path("photo.png"),(b"",im,"PNG"))
        app.select("证件照处理")
        app.tool("更换底色")
        for label,col in BACKGROUNDS:
            click(col)
            wait()
            assert app.state.family=="background" and app.state.base.image is im
            assert app.image.getpixel((2,2))==tuple(bytes.fromhex(col[1:]))+(255,)
            assert app.mode=="更换底色"
            if label=="蓝底":
                cached=app.bg_cache[2]
                first=app.image.tobytes()
            assert app.bg_cache[2] is cached
        click(BACKGROUNDS[0][1])
        wait()
        assert first==app.image.tobytes()
        app.undo()
        assert app.image.getpixel((20,20))==(255,0,0,255)
        large=im.resize((1000,1250))
        app.set_source(Path("big.png"),(b"",large,"PNG"))
        app.tool("更换底色")
        click(BACKGROUNDS[0][1])
        assert app.busy
        assert not any("处理中" in app.view.itemcget(i,"text") for i in app.view.find_all()
                       if app.view.type(i)=="text")
        click("#ffffff")
        click("#ff0000")
        wait()
        assert app.image.getpixel((0,0))==(255,0,0,255)
        assert app.state.base.image is large
    finally:
        app.tk.call(app.protocol("WM_DELETE_WINDOW"))

check_print()
check_matte()
check_buttons()
print("Automatic background changes, fine edges, caching and 4x2 sheets passed")

