"""Offline matting for portraits against a mostly uniform studio background."""
import re
from statistics import median_low
from PIL import Image, ImageChops, ImageFilter, ImageOps
from operations import connected


def median_color(colors):
    return tuple(median_low(channel) for channel in zip(*colors))


def background_field(image, sample, tolerance):
    """Estimate illumination on both sides without sampling the bottom (clothes)."""
    w,h=min(80,image.width),min(64,image.height)
    thumb=image.resize((w,h),Image.Resampling.BOX)
    pixels=thumb.load()
    edge=min(3,max(1,w//24))
    pairs=[]
    for y in range(h):
        pairs.append([median_color([pixels[x,y][:3] for x in band])
                      for band in (range(edge),range(w-edge,w))])
    if sample is not None:
        center=image.getpixel(sample)[:3]
    else:
        # Select the densest colour group, discarding isolated hair and frame pixels.
        # Give the corners more weight than the middle, where hair may touch the top.
        colors=[pixels[x,0][:3] for x in range(w) if x<w*.3 or x>=w*.7]
        colors.extend(p for pair in pairs[:max(1,round(h*.62))] for p in pair)
        def neighbors(p):
            a,b,c=p
            return [q for q in colors if abs(q[0]-a)<=30 and abs(q[1]-b)<=30 and abs(q[2]-c)<=30]
        center=median_color(max((neighbors(p) for p in colors[::4]),key=len))

    def compatible(color):
        delta=[v-c for v,c in zip(color,center)]
        return (max(map(abs,delta))<=min(85,tolerance*1.8)
                and max(delta)-min(delta)<=min(38,tolerance*.9))

    # Track smooth shadows but stop updating when the shoulders enter the frame.
    rows=[]
    last=[center,center]
    for y,pair in enumerate(pairs):
        for side,c in enumerate(pair):
            if y<h*.75 and compatible(c):
                last[side]=c
            rows.append(last[side])
    field=Image.new("RGB",(2,h))
    field.putdata(rows)
    return field.resize(image.size,Image.Resampling.BILINEAR,box=(.5,0,1.5,h))


def candidate_mask(image,field,tolerance):
    """Treat a chroma shift more conservatively than a neutral shadow."""
    if image.width*image.height>1500000 and image.height>1:
        # Keep temporary colour and distance channels bounded for full camera images.
        mask=Image.new("L",image.size)
        rows=max(1,1000000//image.width)
        for y in range(0,image.height,rows):
            box=0,y,image.width,min(image.height,y+rows)
            mask.paste(candidate_mask(image.crop(box),field.crop(box),tolerance),box)
        return mask
    lo=hi=distance=None
    for i in range(3):
        src,ref=image.getchannel(i),field.getchannel(i)
        diff=ImageChops.difference(src,ref)
        distance=diff if distance is None else ImageChops.lighter(distance,diff)
        signed=ImageChops.subtract(src,ref,scale=2,offset=128)
        lo=signed if lo is None else ImageChops.darker(lo,signed)
        hi=signed if hi is None else ImageChops.lighter(hi,signed)
    chroma=ImageChops.subtract(hi,lo)
    threshold=distance.point([255 if v<=tolerance else 0 for v in range(256)])
    hue=chroma.point([255 if v*3<=tolerance else 0 for v in range(256)])
    return ImageChops.darker(threshold,hue)


def refine(image,field,mask):
    """Recover coverage from the local foreground/background colour line.

    Only examine a thin contour. For a mixed pixel P = aF + (1-a)B, estimate
    F from nearby solid pixels, then subtract B to avoid blue/red edge halos.
    """
    w,h=image.size
    contour=mask.filter(ImageFilter.BoxBlur(1))
    band=contour.point([0]+[255]*254+[0])
    result=image.copy()
    # Pathological noisy photos must not trigger a Python loop over every pixel.
    if band.histogram()[255]>60000:
        result.putalpha(ImageChops.multiply(image.getchannel("A"),contour))
        return result
    src,model,inside=image.load(),field.load(),contour.load()
    result.putalpha(ImageChops.multiply(mask,image.getchannel("A")))
    out=result.load()
    offsets=((0,-2),(0,2),(-2,0),(2,0),(-2,-2),(2,2),(-2,2),(2,-2))
    for run in re.finditer(b'\xff+',band.tobytes()):
        for index in range(*run.span()):
            y,x=divmod(index,w)
            r,g,b,a=src[x,y]
            br,bg,bb=model[x,y]
            dr,dg,db=r-br,g-bg,b-bb
            norm=dr*dr+dg*dg+db*db
            if norm<100 or a==0:
                continue
            best=64+norm*.022
            alpha=None
            for dx,dy in offsets:
                i,j=x+dx,y+dy
                if 0<=i<w and 0<=j<h and inside[i,j]==255:
                    cr,cg,cb,_=src[i,j]
                    fr,fg,fb=cr-br,cg-bg,cb-bb
                    length=fr*fr+fg*fg+fb*fb
                    dot=fr*dr+fg*dg+fb*db
                    if length<1600 or dot<=0 or dot>length*1.03:
                        continue
                    error=norm-dot*dot/length
                    if error<best:
                        best=error
                        alpha=min(1,dot/length)
            if alpha is None or alpha<.06 or alpha>.975:
                continue
            out[x,y]=(round(br+dr/alpha),round(bg+dg/alpha),round(bb+db/alpha),round(alpha*a))
    return result


def extract(image,sample=None,tolerance=40,feather=1):
    """Return an RGBA foreground suitable for reuse across colour changes."""
    if sample is not None and image.getpixel(sample)[3]==0:
        return image
    if sample is None:
        # A real cutout already has a transparent border. A stray transparent
        # pixel in an otherwise opaque photo should not disable auto detection.
        w,h=image.size
        edge=[image.getpixel((x,y))[3] for i in range(32)
              for x,y in ((i*(w-1)//31,0),(0,i*(h-1)//31),(w-1,i*(h-1)//31))]
        if sum(a<32 for a in edge)>=12:
            return image
    field=background_field(image,sample,tolerance)
    candidates=candidate_mask(image,field,tolerance)
    background=connected(candidates,sample,portrait=True)
    del candidates
    foreground=ImageOps.invert(background)
    del background
    if not feather:
        subject=image.copy()
        subject.putalpha(ImageChops.multiply(foreground,image.getchannel("A")))
        return subject
    subject=refine(image,field,foreground)
    if feather>1:
        # Premultiplied filtering prevents the discarded background bleeding back in.
        subject=subject.convert("RGBa").filter(ImageFilter.GaussianBlur((feather-1)*.55)).convert("RGBA")
    return subject

