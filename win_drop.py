"""Receive Explorer file drops on a Tk toplevel on Windows."""
import ctypes as ct
from ctypes import wintypes as w


def attach(window, on_drop):
    user, shell = ct.WinDLL("user32", use_last_error=True), ct.WinDLL("shell32")
    ptr = ct.c_void_p
    proc = ct.WINFUNCTYPE(ct.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    user.GetAncestor.argtypes = [w.HWND, w.UINT]
    user.GetAncestor.restype = w.HWND
    hwnd = user.GetAncestor(window.winfo_id(), 2)
    set_proc = user.SetWindowLongPtrW
    set_proc.argtypes = [w.HWND, ct.c_int, ptr]
    set_proc.restype = ptr
    call = user.CallWindowProcW
    call.argtypes = [ptr, w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    call.restype = ct.c_ssize_t
    shell.DragAcceptFiles.argtypes = [w.HWND, w.BOOL]
    shell.DragFinish.argtypes = [ptr]
    query = shell.DragQueryFileW
    query.argtypes = [ptr, w.UINT, w.LPWSTR, w.UINT]
    query.restype = w.UINT

    @proc
    def handler(handle, msg, wp, lp):
        if msg == 0x233:  # WM_DROPFILES
            try:
                count = query(wp, 0xffffffff, None, 0)
                buf = ct.create_unicode_buffer(query(wp, 0, None, 0) + 1)
                query(wp, 0, buf, len(buf))
                window.after_idle(on_drop, buf.value if count == 1 else None)
            finally:
                shell.DragFinish(wp)
            return 0
        return call(previous, handle, msg, wp, lp)

    previous = set_proc(hwnd, -4, handler)
    if not previous:
        raise ct.WinError(ct.get_last_error())
    window.drop_handler = handler

    def detach():
        shell.DragAcceptFiles(hwnd, False)
        set_proc(hwnd, -4, previous)
        window.destroy()

    shell.DragAcceptFiles(hwnd, True)
    window.protocol("WM_DELETE_WINDOW", lambda:window.request_close(detach))
