from pathlib import Path
import os
from io import BytesIO
import tempfile
from PIL import Image, ImageOps, UnidentifiedImageError

FORMATS = {".jpg":"JPEG", ".jpeg":"JPEG", ".png":"PNG", ".webp":"WEBP", ".bmp":"BMP"}


READ_FORMATS = tuple(dict.fromkeys(FORMATS.values()))


def needs_worker(path):
    """A highly compressed PNG can have a tiny file and millions of pixels."""
    if path.stat().st_size>512*1024:
        return True
    with Image.open(path,formats=READ_FORMATS) as src:
        return src.width*src.height>=1000000


def _read(stream):
    try:
        with Image.open(stream,formats=READ_FORMATS) as src:
            if getattr(src,"n_frames",1)>1:
                raise ValueError("目前只支持静态图片。")
            fmt=src.format
            if fmt not in READ_FORMATS:
                raise ValueError("请选择 JPG、PNG、WebP 或 BMP 图片。")
            ImageOps.exif_transpose(src,in_place=True)
            if fmt=="PNG" and (src.mode=="I" or src.mode.startswith("I;16")):
                # Direct conversion clips every 16-bit value above 255 to white.
                raw=src.convert("I")
                rgba=raw.point(lambda v:v/257+.5).convert("L").convert("RGBA")
                transparent=src.info.get("transparency")
                if isinstance(transparent,int) and 0<=transparent<65536:
                    lut=[255]*65536
                    lut[transparent]=0
                    rgba.putalpha(raw.point(lut,mode="L"))
            else:
                rgba=src.convert("RGBA")
            return rgba,fmt
    except UnidentifiedImageError as err:
        raise ValueError("文件损坏或格式不支持，请选择 JPG、PNG、WebP 或 BMP。") from err


def read_image(path):
    # Decode before copying the original bytes, so an unsupported file of
    # arbitrary size does not get loaded in full just because it was dropped.
    with path.open("rb") as stream:
        rgba,fmt=_read(stream)
        stream.seek(0)
        return stream.read(),rgba,fmt


def decode(data):
    rgba,fmt=_read(BytesIO(data))
    return data,rgba,fmt


def export_image(source, data, image, original_format, target, dpi=None):
    """Preserve source bytes only when supplied for this exact edit state."""
    fmt = FORMATS[target.suffix.lower()]
    if source is not None and (target == source or (target.exists() and source.exists() and target.samefile(source))):
        raise ValueError("请选择其他文件名，以免覆盖原图。")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        staging = Path(temp.name)
    try:
        if data is not None and fmt == original_format:
            staging.write_bytes(data)
        else:
            if fmt in ("JPEG", "BMP"):
                background = Image.new("RGB", image.size, "white")
                background.paste(image, mask=image.getchannel("A"))
                image = background
            image.save(staging, format=fmt, quality=95, **({"dpi":(dpi,dpi)} if dpi else {}))
        os.replace(staging, target)
    finally:
        staging.unlink(missing_ok=True)



