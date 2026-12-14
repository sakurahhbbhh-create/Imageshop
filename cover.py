"""Painting primitives in image coordinates. Only the touched area is rasterized."""
import math
from PIL import Image, ImageDraw, ImageChops
from operations import checker, preview

SHAPES = (("画笔","repair"),("矩形","rectangle"),("圆形","circle"),
          ("椭圆","ellipse"),("正方形","square"))
SWATCHES = ("#181b28","#ffffff","#ee4152","#ff9235","#ffda46","#27b591","#4083ed","#8b57e9")


def mosaic_tile(base,bounds,block,dims=None,samples=None):
    """Anchor the pixel grid to the document, including at the right/bottom edge."""
    x,y,u,v=bounds
    a,b=x//block*block,y//block*block
    r=min(base.width,math.ceil(u/block)*block)
    s=min(base.height,math.ceil(v/block)*block)
    if samples is not None and samples<block:
        # Sample the same grid at lower resolution for a real-time preview.
        size=math.ceil((r-a)*samples/block),math.ceil((s-b)*samples/block)
        small=base.resize(size,Image.Resampling.NEAREST,box=(a,b,r,s)).reduce(samples)
    else:
        small=base.crop((a,b,r,s)).reduce(block)
    # Crop in the reduced image so we don't allocate the expanded tile twice.
    box=((x-a)/block,(y-b)/block,(u-a)/block,(v-b)/block)
    return small.resize(dims or (u-x,v-y),Image.Resampling.NEAREST,box=box)


def shape_points(size,points,shape,region=None):
    """Keep the anchored square or circle within the visible image."""
    if shape=="画笔":
        return points
    (x,y),(u,v)=points[0],points[-1]
    if shape in ("圆形","正方形"):
        left,top,right,bottom=region or (0,0,*size)
        dx=-1 if u<x or (u==x and x-left>right-1-x) else 1
        dy=-1 if v<y or (v==y and y-top>bottom-1-y) else 1
        side=min(max(abs(u-x),abs(v-y)),x-left if dx<0 else right-1-x,
                 y-top if dy<0 else bottom-1-y)
        u,v=x+dx*side,y+dy*side
    return [(x,y),(u,v)]


def stencil(size,points,shape,diameter):
    """Binary coverage for both temporary screen preview and exported pixels."""
    w,h=size
    points=shape_points(size,points,shape)
    xs,ys=zip(*points)
    pad=(diameter+1)//2+2 if shape=="画笔" else 0
    x0,y0=max(0,min(xs)-pad),max(0,min(ys)-pad)
    x1,y1=min(w,max(xs)+pad+1),min(h,max(ys)+pad+1)
    bounds=(x0,y0,x1,y1)
    mask=Image.new("L",(x1-x0,y1-y0))
    pen=ImageDraw.Draw(mask)
    local=[(x-x0,y-y0) for x,y in points]
    (a,b),(u,v)=local[0],local[-1]
    left,top,right,bottom=min(a,u),min(b,v),max(a,u),max(b,v)
    if shape in ("矩形","正方形"):
        pen.rectangle((left,top,right,bottom),fill=255)
    elif shape in ("椭圆","圆形"):
        pen.ellipse((left,top,right,bottom),fill=255)
    else:
        pen.line(local,fill=255,width=diameter,joint="curve")
        start=diameter//2
        end=diameter-start-1
        # Match round brush caps to the exact pixel diameter, including a single tap.
        for x,y in (local[0],local[-1]):
            if diameter==1:
                pen.point((x,y),fill=255)
            else:
                pen.ellipse((x-start,y-start,x+end,y+end),fill=255)
    return bounds,mask


def sections(mask):
    """Limit temporary buffers for long, diagonal strokes on large photos."""
    w,h=mask.size
    if w*h<=1024**2:
        yield (0,0,w,h),mask
        return
    for y in range(0,h,512):
        for x in range(0,w,512):
            box=x,y,min(w,x+512),min(h,y+512)
            part=mask.crop(box)
            if part.getbbox():
                yield box,part


def patch(image,base,points,kind,shape,diameter,block,color):
    bounds,mask=stencil(image.size,points,shape,diameter)
    left,top=bounds[:2]
    result=image.crop(bounds)
    changed=False
    for box,part in sections(mask):
        x,y,u,v=box
        src=left+x,top+y,left+u,top+v
        if kind=="erase":
            fill=base.crop(src)
        elif kind=="solid":
            fill=color
        else:
            fill=mosaic_tile(base,src,block)
        result.paste(fill,box,part)
        # Repeated strokes over the same area should not consume undo steps.
        if not changed:
            after=result if part is mask else result.crop(box)
            changed=ImageChops.difference(after,image.crop(src)).getbbox(alpha_only=False)
    return (bounds,result) if changed else None


def guide_source(base,region,dims,kind,block,ratio,light):
    """Use screen-resolution feedback on the same pixel grid as the final stroke."""
    if kind=="mosaic" and block*ratio>=1:
        samples=round((2 if light else 3)*block*ratio)
        view=mosaic_tile(base,region,block,dims,samples)
    else:
        view=preview(base,dims,light,region)
    return checker(view).convert("RGB")

