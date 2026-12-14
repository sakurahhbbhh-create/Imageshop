"""Resolution-independent UI artwork. Glyph coordinates use a 24-unit grid."""
from PIL import Image, ImageColor, ImageDraw, ImageFilter
from math import sin, cos, pi

BLUE = "#5155e7"
INK = "#1a223b"
SUB = "#55607b"
HINT = "#69748c"
PAPER = "#f4f6fb"
WHITE = "#ffffff"
TONES = {
    "amber": ("#f7eddf","#955619"),
    "blue": ("#e9edff", "#5058df"), "sky": ("#e5f3ff", "#2474ce"),
    "teal": ("#dff7f2", "#078575"), "violet": ("#f1eaff", "#8852d4"),
    "orange": ("#fff0e0", "#ce6916"), "rose": ("#ffebf0", "#db4c78")
}


def icon(name, px, color=BLUE):
    k = 6
    im = Image.new("RGBA", (24*k, 24*k))
    d = ImageDraw.Draw(im)
    def pts(seq):
        return tuple(round(x*k) for x in seq)

    def path(*seq, width=1.85, paint=color):
        xy = pts(seq)
        w = round(width*k)
        d.line(xy, fill=paint, width=w, joint="curve")
        r = w//2
        for x,y in (xy[:2],xy[-2:]):
            d.ellipse((x-r,y-r,x+r,y+r),fill=paint)

    def ring(x,y,r,fill=None,paint=color,width=1.8):
        d.ellipse(pts((x-r,y-r,x+r,y+r)),fill=fill,outline=paint,width=round(width*k))

    def box(x,y,u,v,r=2,fill=None,paint=color,width=1.8):
        d.rounded_rectangle(pts((x,y,u,v)),round(r*k),fill,paint,round(width*k))

    def arc(bounds,a,b):
        d.arc(pts(bounds),a,b,fill=color,width=round(1.9*k))

    if name=="logo":
        box(0,0,24,24,6,"#4b50e4",None)
        d.polygon(pts((0,18,8,7,19,24,6,24)),fill="#868bff")
        d.polygon(pts((3,18,9,9,13,15,16,11,21,18)),fill=WHITE)
        ring(16.5,6.5,2,"#ffe170",None)
        im.putalpha(_corner(24*k,24*k,6*k))
    elif name in ("open","folder"):
        path(2,18,2,6,4,4,9,4,11.5,6.5,19,6.5,20.5,8)
        path(2,18,5,10,22,10,19.5,19,3,19,2,18)
    elif name=="export":
        path(12,15,12,3,7,8)
        path(12,3,17,8)
        path(3,14,3,19,4,20,20,20,21,19,21,14)
    elif name=="moon":
        path(11,2.8,7,4.2,4.2,7.2,3,11.5,4,15.5,6.5,19,10.8,21,15,20.5,
             18.7,18,21.3,14,18,15,14.5,14.4,11.6,12.5,9.8,9,9.8,6,11,2.8)
        path(17,3,17,9,width=1.6)
        path(14,6,20,6,width=1.6)
    elif name=="leaf":
        path(4,20,14,10)
        path(6,17,4,14,4,10,6,7,10,5,16,5,21,3,20,12,18,16,15,18,11,19,8,18)
    elif name in ("undo","redo"):
        path(8,4,3,9,8,14)
        path(4,9,15,9,18,10,20,13,20,16,18,19,15,20,11,20)
        if name=="redo":
            im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    elif name in ("reset","left","right"):
        arc((3,3,21,21),-144,161)
        path(3,3,3,8,8,8)
        if name=="reset":
            path(12,8,12,12,15,14)
        if name=="right":
            im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    elif name=="mirror":
        path(12,2,12,5)
        path(12,8,12,16)
        path(12,19,12,22)
        path(3,18,8.5,5,8.5,18,3,18)
        path(21,18,15.5,5,15.5,18,21,18)
    elif name=="flip":
        im=icon("mirror",24*k,color).transpose(Image.Transpose.ROTATE_90)
    elif name=="rectangle":
        box(3,5,21,19,1.5)
    elif name=="frame_crop":
        for x,y,dx,dy in [(3,3,1,1),(21,3,-1,1),(3,21,1,-1),(21,21,-1,-1)]:
            path(x,y+5*dy,x,y,x+5*dx,y)
        box(7,7,17,17,1,fill=color)
    elif name=="ellipse":
        d.ellipse(pts((2,4,22,20)),outline=color,width=2*k)
    elif name=="square":
        box(3,3,21,21,1.5)
    elif name=="circle":
        ring(12,12,9.5)
    elif name=="brush_tip":
        path(3,21,5,15,17,3,21,7,9,19,3,21,width=4,paint=WHITE)
        d.polygon(pts((2,22,4,15,17,2,22,7,9,20)),fill=color)
        path(6,15,9,18,width=1.5,paint=WHITE)
    elif name=="crop":
        path(6,2,6,18,22,18)
        path(2,6,18,6,18,22)
        path(10,14,21,3,width=1.45)
    elif name in ("resize","custom_id"):
        path(3,11,3,5,5,3,11,3)
        path(21,13,21,19,19,21,13,21)
        path(9,15,3,21,3,16)
        path(3,21,8,21)
        path(15,9,21,3,16,3)
        path(21,3,21,8)
    elif name=="compress":
        path(3,3,9,9,9,4)
        path(9,9,4,9)
        path(21,21,15,15,15,20)
        path(15,15,20,15)
        path(4,15,4,20,9,20)
        path(15,4,20,4,20,9)
    elif name=="mosaic":
        for i in range(3):
            for j in range(3):
                x,y=3+i*6.4,3+j*6.4
                box(x,y,x+4.8,y+4.8,.9,color if (i+j)%2==0 else None,width=1.35)
    elif name=="id":
        box(2,4.5,22,19.5,2.5)
        ring(8.5,10,2.4)
        arc((4.5,13,12.5,20),195,345)
        path(15,10,19,10)
        path(15,14,18,14)
    elif name=="background":
        ring(12,12,9.5)
        for x,y in ((8,9),(12,6.8),(16,9),(7,14)):
            ring(x,y,1.2,color)
        path(13,21,12,17,14,14,19,14,20,12)
    elif name=="presets":
        box(4,2,20,22)
        ring(12,9.5,3.3)
        arc((6,14,18,25),185,355)
    elif name=="sheet":
        for x in (3,13):
            for y in (2,13):
                box(x,y,x+8,y+9,1.4)
    elif name=="pick":
        path(13,7,16.5,3.5,19,3,21,5,20.5,7.5,17,11)
        path(11,6,18,13)
        path(12,8,4,16,3,21,8,20,16,12)
    elif name=="cut":
        ring(5.5,6,3)
        ring(5.5,18,3)
        path(8,8,20,20)
        path(8,16,20,4)
    elif name in ("frame","fit","trim"):
        path(3,8,3,3,8,3)
        path(16,3,21,3,21,8)
        path(21,16,21,21,16,21)
        path(8,21,3,21,3,16)
        if name=="frame":
            ring(12,10,2.9)
            arc((7,13,17,21),190,350)
        if name=="trim":
            box(8,8,16,16,1.5,color)
    elif name=="erase":
        path(8,20,3,15,3,13,13,3,15,3,21,9,21,11,12,20,8,20)
        path(8,9,16,17)
        path(10,20,21,20)
    elif name=="repair":
        path(8,14,15,4,18,2.5,21,5,20,8,11,17)
        path(11,17,9,20,3,21,4,16,6,14,8,14,11,17)
    elif name=="soften":
        path(12,2,5,11,5,16,8,20,12,21,16,20,19,16,19,11,12,2)
        path(9,14,10,16,12,17)
    elif name=="tune":
        for y,x in ((5,9),(12,16),(19,7)):
            path(3,y,x-3,y)
            ring(x,y,2.8)
            path(x+3,y,21,y)
    elif name in ("filter","mono","contrast"):
        ring(12,12,9.5)
        d.pieslice(pts((3,3,21,21)),90,270,fill=color)
    elif name=="warm":
        ring(12,12,5)
        for x,y in ((0,10),(7,7),(10,0),(7,-7),(0,-10),(-7,-7),(-10,0),(-7,7)):
            path(12+x,12+y,12+.8*x,12+.8*y)
    elif name=="cool":
        # Six symmetric arms with a V-shaped fork on each one.
        for i in range(6):
            theta=i*pi/3-pi/2
            dx,dy=cos(theta),sin(theta)
            path(12,12,12+10.5*dx,12+10.5*dy,width=1.65)
            for sign in (-1,1):
                path(12+5.5*dx,12+5.5*dy,12+8.2*dx-sign*2.65*dy,
                     12+8.2*dy+sign*2.65*dx,width=1.65)
        ring(12,12,1.9,color)
    elif name=="auto":
        path(3,19,15,7,18,10,6,22,3,19)
        path(12,10,15,13)
        for x,y in ((7,6),(18,16),(19,4)):
            path(x-2,y,x+2,y,width=1.6)
            path(x,y-2,x,y+2,width=1.6)
    elif name=="sepia":
        # A vintage film frame with a sunset over two ridgelines.
        box(2,3,22,21,2,width=1.6)
        for y in (6.8,17.2):
            path(3,y,21,y,width=1.35)
        for x in (6,10,14,18):
            path(x,4,x,6.5,width=1.35)
            path(x,17.5,x,20,width=1.35)
        d.polygon(pts((3,16,9,10,13,14,16,11.5,21,16.8,3,16.8)),fill=color)
        ring(14.5,10,1.6,color)
    elif name=="compare":
        path(9,4,3,4,3,20,9,20)
        path(15,4,21,4,21,20,15,20)
        path(12,2,12,22)
    elif name=="back":
        path(11,5,4,12,11,19)
        path(4,12,21,12)
    elif name in ("plus","minus"):
        path(5,12,19,12)
        if name=="plus":
            path(12,5,12,19)
    elif name=="check":
        path(4,12,10,18,20,6,width=2.4)
    elif name=="lock":
        box(5,10,19,21,2.5)
        arc((7,2,17,14),180,360)
        path(7,8,7,10)
        path(17,8,17,10)
        path(12,14,12,16)
    else:
        box(3,3,21,21,5)
        path(7,12,17,12)
        path(12,7,12,17)
    return im.resize((px,px),Image.Resampling.LANCZOS)


def _corner(w,h,r):
    mask=Image.new("L",(w,h))
    ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1),r,255)
    return mask


def plate(w,h,r,fill,border=None):
    """Anti-aliased button background."""
    k=3
    image=Image.new("RGBA",(w*k,h*k))
    ImageDraw.Draw(image).rounded_rectangle((0,0,w*k-1,h*k-1),r*k,fill,border,k)
    return image.resize((w,h),Image.Resampling.LANCZOS)


def slider_thumb(px,surface,edge,accent,state):
    """Rasterize concentric discs at the requested display size with 8x coverage."""
    size=8*px
    img=Image.new("RGBA",(size,size))
    draw=ImageDraw.Draw(img)

    def disc(radius,fill,dy=0):
        inset=round((14-radius)*size/28)
        offset=round(dy*size/28)
        end=size-1-inset
        draw.ellipse((inset,inset+offset,end,end+offset),fill=fill)

    if state=="pressed":
        disc(14,(*ImageColor.getrgb(accent),44))
    else:
        disc(10.5,(16,25,62,30),1)
    disc(10,edge if state=="normal" else accent)
    disc(9,surface)
    disc({"normal":6,"hover":7,"pressed":5}[state],accent)
    # Average subpixel coverage only at the edges. Interior pixels stay solid.
    return img.resize((px,px),Image.Resampling.BOX)


def brush_ring(diameter):
    """A high-contrast brush perimeter with a completely clear centre."""
    size=diameter+4
    k=4
    ring=Image.new("RGBA",(size*k,size*k))
    pen=ImageDraw.Draw(ring)
    edge=size*k-1
    pen.ellipse((k,k,edge-k,edge-k),outline=WHITE,width=2*k)
    pen.ellipse((2*k,2*k,edge-2*k,edge-2*k),outline="#3139aa",width=k)
    return ring.resize((size,size),Image.Resampling.BOX)


def illustration(px):
    """Two overlapping photos, drawn at 4x to keep the small details crisp."""
    k=4
    base=Image.new("RGBA",(208*k,126*k))
    def xy(*values):
        return tuple(int(x*k) for x in values)
    def place(layer,x,y,shadow=True):
        if shadow:
            shade=Image.new("RGBA",base.size)
            shade.paste((55,64,151,50),xy(x,y+4,x+layer.width/k,y+4+layer.height/k),layer)
            base.alpha_composite(shade.filter(ImageFilter.GaussianBlur(k*4)))
        base.alpha_composite(layer,xy(x,y))

    for angle,x,y,bg in ((-12,68,7,"#cfcbff"),(7,38,21,"#c6e1ff")):
        tile=Image.new("RGBA",xy(109,81),"white")
        ink=ImageDraw.Draw(tile)
        ink.rectangle(xy(5,5,104,76),bg)
        ink.ellipse(xy(71,14,86,29),"#ffbf50" if angle==7 else WHITE)
        ink.polygon(xy(5,64,32,38,52,56,78,36,104,61,104,76,5,76),"#898bfa" if angle==7 else "#aca2fa")
        ink.polygon(xy(5,59,24,49,57,66,82,52,104,67,104,76,5,76),"#5058d8")
        if angle==7:
            ink.polygon(xy(5,65,20,58,44,67,60,61,84,71,104,61,104,76,5,76),"#333d9b")
            ink.rounded_rectangle(xy(18,24,38,27),k*2,WHITE)
            ink.ellipse(xy(23,20,32,27),WHITE)
        hole=_corner(99*k,71*k,7*k)
        layer=Image.new("RGBA",tile.size,WHITE)
        layer.paste(tile.crop(xy(5,5,104,76)),xy(5,5),hole)
        layer.putalpha(_corner(109*k,81*k,11*k))
        tile=layer.rotate(angle,Image.Resampling.BICUBIC,expand=True)
        place(tile,x,y)
    pen=ImageDraw.Draw(base)
    pen.ellipse(xy(127,72,168,113),BLUE,WHITE,3*k)
    for x,y in ((147.5,85),(140,92.5)):
        pen.rounded_rectangle(xy(x-1.4,y-1.4,295-x+1.4,185-y+1.4),2*k,WHITE)
    for x,y,r,c in ((35,24,8,"#ffb938"),(19,75,4,"#9789fe"),(187,60,6,"#7882fa"),(176,97,3,"#ffb765")):
        pen.polygon(xy(x,y-r,x+.29*r,y-.29*r,x+r,y,x+.29*r,y+.29*r,
                       x,y+r,x-.29*r,y+.29*r,x-r,y,x-.29*r,y-.29*r),c)
    return base.resize((px,round(px*126/208)), Image.Resampling.LANCZOS)
