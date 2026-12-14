"""Exercise Windows file drops and both file dialogs without a real photo."""
import ctypes as ct
import struct
from pathlib import Path
from tkinter import filedialog
from PIL import Image
from main import App

folder = Path("build/中文 测试").resolve()
folder.mkdir(parents=True,exist_ok=True)
source = folder/"测试照片.png"
Image.new("RGBA",(300,200),(233,31,44,90)).save(source)
app = App()
app.update()
app.render()
assert not app.path
captions = [app.view.itemcget(i,"text") for i in app.view.find_all() if app.view.type(i)=="text"]
assert "开始你的工作吧！" in captions and "导入图片" in captions
assert not any(s in captions for s in ["基础处理","证件照处理","抠图","调色美化","导出","打开"])
assert not app.bind("<Control-v>") and not hasattr(app,"paste_image")

def drop(*paths):
    u,k = ct.windll.user32, ct.windll.kernel32
    k.GlobalAlloc.restype = ct.c_void_p
    names = "\0".join(str(p) for p in paths)+"\0\0"
    raw = struct.pack("IiiII",20,0,0,0,1)+names.encode("utf-16le")
    buf = k.GlobalAlloc(0x40,len(raw))
    assert buf
    ct.memmove(buf,raw,len(raw))
    # The target window owns the buffer and releases it via DragFinish.
    u.SendMessageW(u.GetAncestor(app.winfo_id(),2),0x233,ct.c_void_p(buf),0)
    app.update()

drop(source)
assert app.path == source,app.path
app.render()
assert app.sidebar>0 and app.rect
status=[]
app.notice=lambda message,error=False:status.append((message,error))
open_dialog,save_dialog=filedialog.askopenfilename,filedialog.asksaveasfilename
try:
    before=app.state
    drop(source,source)
    assert app.state is before and status[-1][1]
    filedialog.asksaveasfilename=lambda **kw:""
    filedialog.askopenfilename=lambda **kw:""
    app.choose()
    app.save()
    assert app.state is before
    for suffix in ("png","jpg","jpeg","webp","bmp"):
        target = folder/("另存为."+suffix)
        filedialog.asksaveasfilename=lambda **kw:str(target)
        status.clear()
        app.save()
        assert status==[("图片已导出",False)],status
        with Image.open(target) as im:
            assert im.size==(300,200)
        if suffix=="png":
            assert target.read_bytes()==source.read_bytes()
    filedialog.askopenfilename=lambda **kw:str(target)
    app.choose()
    assert app.path==target
    app.save()
    assert status[-1][1]
    app.load(folder/"不存在.png")
    assert app.path==target
finally:
    filedialog.askopenfilename,filedialog.asksaveasfilename=open_dialog,save_dialog
    app.tk.call(app.protocol("WM_DELETE_WINDOW"))
print("Windows single/multiple drops, import, export and cancellation OK")
