"""Format conversion, original-file safety, EXIF and malformed-input regression tests."""
from pathlib import Path
import struct
from PIL import Image, ImageDraw, ImageOps
from image_io import read_image, export_image, decode, FORMATS, needs_worker

folder=Path("build/io_checks/中文 路径")
folder.mkdir(exist_ok=True,parents=True)
raw=Image.new("RGB",(63,45),"#135ac7")
ImageDraw.Draw(raw).rectangle((4,2,21,17),fill="#fc493e")
for fmt in ("JPEG","PNG","WEBP","BMP"):
    for orientation in range(1,9):
        source=folder/("方向 "+fmt+str(orientation)+".dat")
        exif=Image.Exif()
        exif[274]=orientation
        raw.save(source,format=fmt,exif=exif)
        data,rgba,actual=read_image(source)
        assert fmt==actual and data==source.read_bytes()
        with Image.open(source) as opened:
            expected=ImageOps.exif_transpose(opened).convert("RGBA")
            assert expected.size==rgba.size and expected.tobytes()==rgba.tobytes()
        assert decode(data)[1].tobytes()==rgba.tobytes()
        for suffix,out_fmt in FORMATS.items():
            target=folder/("测试输出"+suffix.upper())
            export_image(source,None,rgba,actual,target)
            with Image.open(target) as out:
                out.load()
                assert out.format==out_fmt and out.size==rgba.size
                assert out.getexif().get(274,1)==1
                if out_fmt in ("PNG","BMP"):
                    assert out.convert("RGBA").tobytes()==rgba.tobytes()
            if fmt==out_fmt:
                export_image(source,data,rgba,fmt,target)
                assert target.read_bytes()==data
        for length in (0,1,5,12,32,len(data)//2):
            try:
                decode(data[:length])
            except (OSError,ValueError,SyntaxError):
                pass
            else:
                raise AssertionError(("Truncated image accepted",fmt,length))

source=folder/"透明.png"
alpha=Image.new("RGBA",(200,150),(255,0,0,0))
ImageDraw.Draw(alpha).rectangle((100,0,199,149),fill=(0,0,100,128))
alpha.save(source)
original=source.read_bytes()
for suffix in FORMATS:
    target=folder/("透明导出"+suffix)
    export_image(source,None,alpha,"PNG",target)
    with Image.open(target) as out:
        decoded=out.convert("RGBA")
        if suffix in (".png",".webp"):
            assert decoded.getchannel("A").tobytes()==alpha.getchannel("A").tobytes()
        else:
            assert min(decoded.getpixel((20,20)))>=250
            assert max(abs(i-j) for i,j in zip(decoded.getpixel((150,40)),(127,127,177,255)))<4

# A failed replacement must neither truncate an existing file nor leave staging files.
blocked=folder/"目标目录.png"
blocked.mkdir(exist_ok=True)
for destination in (source,blocked,folder/"missing"/"out.png"):
    before=set(folder.iterdir())
    try:
        export_image(source,None,alpha,"PNG",destination)
    except (OSError,ValueError):
        pass
    else:
        raise AssertionError("Unsafe export succeeded")
    assert before==set(folder.iterdir()) and source.read_bytes()==original

sixteen=Image.frombytes("I;16",(5,1),struct.pack("<5H",0,16384,32768,49152,65535))
sixteen.save(folder/"16bit.png",transparency=32768)
data,rgba,_=read_image(folder/"16bit.png")
assert list(rgba.getchannel("R").tobytes())==[0,64,128,191,255]
assert list(rgba.getchannel("A").tobytes())==[255,255,0,255,255]
assert decode(data)[1].tobytes()==rgba.tobytes()
raw.save(folder/"animated.png",save_all=True,append_images=[raw.transpose(Image.Transpose.FLIP_TOP_BOTTOM)])
try:
    read_image(folder/"animated.png")
except ValueError:
    pass
else:
    raise AssertionError("Animated PNG should not silently lose frames")
large=folder/"highly-compressed.png"
Image.new("RGB",(2100,1590),"white").save(large)
assert large.stat().st_size<512*1024 and needs_worker(large)
print("I/O: orientations, conversions, transparency, failed writes and malformed files OK")

