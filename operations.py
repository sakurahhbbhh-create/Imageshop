"""Offline operations. All coordinates refer to full-resolution pixels."""
from io import BytesIO
import re
from PIL import Image, ImageChops, ImageOps, ImageFilter, ImageDraw, ImageEnhance

PRESETS = {"小一寸": (260,378), "一寸": (295,413), "大一寸": (390,567),
           "小二寸": (413,531), "二寸": (413,579)}
TRANSFORMS = {"左转 90°": Image.Transpose.ROTATE_90, "右转 90°": Image.Transpose.ROTATE_270,
              "水平镜像": Image.Transpose.FLIP_LEFT_RIGHT, "垂直镜像": Image.Transpose.FLIP_TOP_BOTTOM}


def resize(image, size, fit=False):
    if min(size)<1 or max(size)>20000 or size[0]*size[1]>40000000:
        raise ValueError("单边范围为 1–20000 像素，最多 4000 万像素。")
    if fit:
        return ImageOps.fit(image, size, Image.Resampling.LANCZOS)
    return image.resize(size, Image.Resampling.LANCZOS, reducing_gap=2)


def flatten(image, color="white"):
    result = Image.new("RGB", image.size, color)
    result.paste(image, mask=image)
    return result


def jpeg(image, quality, limit=0):
    rgb = image.convert("RGB") if image.getchannel("A").getextrema()==(255,255) else flatten(image)
    lo, hi, best = 1, quality, None
    while lo <= hi:
        q = hi if hi==quality else (lo+hi)//2
        buf = BytesIO()
        rgb.save(buf, "JPEG", quality=q, dpi=(300,300))
        if not limit or buf.tell() <= limit:
            best = buf.getvalue()
            lo = q+1
        else:
            hi = q-1
    if best is None:
        raise ValueError("当前尺寸下无法压到该大小，请先缩小尺寸或提高 KB 上限。")
    return best


def connected(mask, seed=None, *, portrait=False):
    """Scanline flood fill from all edges or one sample, skipping protected islands."""
    w,h = mask.size
    raw = bytearray(mask.tobytes())
    out = bytearray(len(raw))
    runs = re.compile(b'\xff+')
    # The base of a portrait is often a white shirt or jacket touching the frame.
    if portrait:
        stack=[(x,y) for y in range(max(1,round(h*.64))) for x in (0,w-1)]
        stack.extend((m.start(),0) for m in runs.finditer(raw,0,w))
        if seed:
            stack.append(seed)
    else:
        stack=[seed] if seed else [(x,y) for y in range(h) for x in (0,w-1)]
    if not seed and not portrait:
        for row in (0,h-1):
            stack.extend((m.start()%w,row) for m in runs.finditer(raw,row*w,(row+1)*w))
    while stack:
        x,y = stack.pop()
        i = y*w+x
        if not raw[i]:
            continue
        left = max(y*w,raw.rfind(b'\x00', y*w,i)+1)
        right = raw.find(b'\x00',i,(y+1)*w)
        if right<0:
            right = (y+1)*w
        raw[left:right] = bytes(right-left)
        out[left:right] = b'\xff'*(right-left)
        for dy in (-1,1):
            if 0 <= y+dy < h:
                stack.extend((m.start()%w,y+dy) for m in runs.finditer(raw,left+dy*w,right+dy*w))
    return Image.frombytes("L", (w,h), bytes(out))


def cutout(image, sample, tolerance=40, feather=1, box=None, local=False):
    region = image.crop(box) if box else image

    if box:
        w,h = region.size
        # Estimate dominant border colour from quantized edge samples.
        edge = [region.getpixel((i,j))[:3] for i in range(0,w,max(1,w//64)) for j in (0,h-1)]
        edge += [region.getpixel((i,j))[:3] for i in (0,w-1) for j in range(0,h,max(1,h//64))]
        from collections import Counter
        key = lambda p: tuple(c//24 for c in p)
        mode = Counter(map(key,edge)).most_common(1)[0][0]
        color = next(p for p in edge if key(p)==mode)
    else:
        color = region.getpixel(sample)[:3]
    # Intersect three 8-bit threshold masks. Do not allocate full RGB copies.
    mask = None
    for channel,target in enumerate(color):
        lut = [255 if abs(i-target)<=tolerance else 0 for i in range(256)]
        band = region.getchannel(channel).point(lut)
        mask = band if mask is None else ImageChops.darker(mask,band)
    del band
    bg = connected(mask, sample if local else None)
    del mask
    if feather:
        bg = bg.filter(ImageFilter.GaussianBlur(feather))
    alpha = ImageChops.subtract(region.getchannel("A"),bg)
    del bg
    if box:
        full = Image.new("L",image.size)
        full.paste(alpha,box[:2])
        alpha = full
    del region
    result = image.copy()
    result.putalpha(alpha)
    return result


def brush_patch(image, original, points, radius, restore):
    """Return only the affected rectangle and replacement pixels."""
    xs, ys = zip(*points)
    pad = radius+2
    x0, y0 = max(0,min(xs)-pad), max(0,min(ys)-pad)
    bounds = x0,y0,min(image.width,max(xs)+pad+1),min(image.height,max(ys)+pad+1)
    before = image.crop(bounds)
    mask = Image.new("L",before.size)
    draw = ImageDraw.Draw(mask)
    local = [(x-x0,y-y0) for x,y in points]
    draw.line(local,fill=255,width=radius*2,joint="curve")
    for x,y in (local[0],local[-1]):
        draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=255)
    result = before.copy()
    if restore:
        result.paste(original.crop(bounds),mask=mask)
    else:
        result.putalpha(ImageChops.subtract(before.getchannel("A"),mask))
    if not ImageChops.difference(result,before).getbbox(alpha_only=False):
        return None
    return bounds,result


def brush(image, original, points, radius, restore):
    update = brush_patch(image,original,points,radius,restore)
    if update is None:
        return image
    bounds,patch = update
    if patch.size == image.size:
        return patch
    result = image.copy()
    result.paste(patch,bounds)
    return result


def preview(image, size, light=False, region=None):
    """Bound the working set before alpha-aware resampling. Never affects exports."""
    w,h = size
    if region is None:
        region=(0,0,*image.size)
    x,y,u,v=region
    if size==image.size and region==(0,0,*image.size):
        return image
    factor = 2 if light else 3
    if u-x > factor*w and v-y > factor*h:
        image = image.resize((w*factor,h*factor),Image.Resampling.NEAREST,box=region)
    elif region!=(0,0,*image.size):
        image=image.crop(region)
    return image.resize(size,Image.Resampling.BILINEAR)


def checker(image):
    if image.getchannel("A").getextrema()[0]==255:
        return image
    w,h = image.size
    side = 12
    cols,rows = w//side+1, h//side+1
    line = bytes([218,246])*(cols//2+1)
    pairs = line[:cols]+line[1:1+cols]
    board = Image.frombytes("L",(cols,rows),(pairs*((rows+1)//2))[:rows*cols])
    bg = board.resize((cols*side,rows*side),Image.Resampling.NEAREST).crop((0,0,w,h)).convert("RGB")
    bg.paste(image,mask=image)
    return bg


def sheet(image, size):
    """Four columns and two rows at native 300 dpi, with adaptive gutters."""
    w,h=1800,1200
    cols,rows=4,2
    across,down=w-cols*size[0],h-rows*size[1]
    if min(across//(cols+1),down//(rows+1))<2:
        raise ValueError("该规格无法在 6 × 4 英寸相纸上排满八张。")
    gx,gy=min(24,across//(cols+1)),min(24,down//(rows+1))
    left,top=(across-3*gx)//2,(down-gy)//2
    photo=flatten(resize(image,size,True))
    paper=Image.new("RGBA",(w,h),"white")
    pen=ImageDraw.Draw(paper)
    for row in range(rows):
        for col in range(cols):
            x,y=left+col*(size[0]+gx),top+row*(size[1]+gy)
            paper.paste(photo,(x,y))
            pen.rectangle((x-1,y-1,x+size[0],y+size[1]),outline="#c8cbd3")
    return paper


def tune(image, values):
    """Brightness, contrast, saturation and sharpness in percentage points."""
    result=image
    for level,enhancer in zip(values,(ImageEnhance.Brightness,ImageEnhance.Contrast,
                                      ImageEnhance.Color,ImageEnhance.Sharpness)):
        if level:
            result=enhancer(result).enhance(1+level/100)
    return result


def effect(image, name):
    if name in ("warm","cool"):
        shift=13 if name=="warm" else -13
        ramp=list(range(256))
        lut=[i+shift for i in ramp]+ramp+[i-shift for i in ramp]+ramp
        return image.point(lut)
    if name=="auto":
        # Ignore fully transparent pixels while measuring the histogram.
        result=ImageOps.autocontrast(image.convert("RGB"),cutoff=1,mask=image.getchannel("A"))
    elif name in ("mono","sepia"):
        result=image.convert("L")
        if name=="sepia":
            result=ImageOps.colorize(result,"#281e24","#fff2d2")
    else:
        raise ValueError("未知滤镜")
    result=result.convert("RGBA")
    result.putalpha(image.getchannel("A"))
    return result

