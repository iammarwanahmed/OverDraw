"""
OverDraw for Windows - draw over anything on your screen.
No extra installs needed (pure Python + tkinter).

Run:  python annotate.py      (or rename to annotate.pyw to run without a console)

Hotkeys (work from anywhere):
  Ctrl+Alt+D  toggle DRAW mode / PASS-THROUGH mode (click the apps underneath)
  Ctrl+Alt+Z  undo
  Ctrl+Alt+C  clear everything
  Ctrl+Alt+Q  quit

Text tool: click where you want text, type, press Enter to place it.
  Shift+Enter = new line, Esc = cancel. Text size follows the stroke-size slider.
"""
import ctypes
from datetime import datetime
import os
from pathlib import Path
import struct
import sys
import time
import traceback
import tkinter as tk
from tkinter import colorchooser
import zlib

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()

# Own taskbar identity (so it shows the OverDraw icon, not python's)
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OverDraw.App")
except Exception:
    pass

# Explicit 64-bit-safe GDI/User32 signatures
user32.GetDC.argtypes = [ctypes.c_void_p]
user32.GetDC.restype = ctypes.c_void_p
user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.ReleaseDC.restype = ctypes.c_int

gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteObject.restype = ctypes.c_int
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.restype = ctypes.c_int
gdi32.BitBlt.argtypes = [
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint32
]
gdi32.BitBlt.restype = ctypes.c_int
gdi32.GetDIBits.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint
]
gdi32.GetDIBits.restype = ctypes.c_int

W = user32.GetSystemMetrics(0)
H = user32.GetSystemMetrics(1)
TRANS = "#010203"  # this colour becomes see-through


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", ctypes.c_uint32 * 3),
    ]


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _write_rgb_png(path: Path, width: int, height: int, rgb_bytes: bytes) -> None:
    stride = width * 3
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0 (None)
        start = y * stride
        raw_rows.extend(rgb_bytes[start:start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8-bit RGB
    idat = zlib.compress(bytes(raw_rows), level=3)
    png_data = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(png_data)


def get_pictures_folder() -> Path:
    """Resolve the current Windows user's Pictures folder on any PC."""
    try:
        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_uint32),
                ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_uint8 * 8),
            ]

        # KNOWNFOLDERID for Pictures: {33E28130-4E1E-4676-835A-98395C3BC3BB}
        folder_id = GUID(
            0x33E28130, 0x4E1E, 0x4676,
            (0x83, 0x5A, 0x98, 0x39, 0x5C, 0x3B, 0xC3, 0xBB)
        )
        out_path = ctypes.c_wchar_p()
        hr = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0, None, ctypes.byref(out_path)
        )
        if hr == 0 and out_path.value:
            p = Path(out_path.value)
            ctypes.windll.ole32.CoTaskMemFree(out_path)
            if p.name:
                return p
    except Exception:
        pass

    userprofile = os.environ.get("USERPROFILE")
    if userprofile:
        return Path(userprofile) / "Pictures"
    return Path.home() / "Pictures"


def get_app_dir() -> Path:
    """Return directory containing the running script or packaged .exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


# Modern Dark Theme Palette
THEME = {
    "bg": "#18181b",         # Deep zinc dark
    "surface": "#27272a",    # Elevated button/panel bg
    "hover": "#3f3f46",      # Hover state
    "active": "#3b82f6",     # Modern blue accent
    "fg": "#f4f4f5",         # Crisp off-white text
    "muted": "#a1a1aa",      # Subtle secondary text
    "border": "#3f3f46",     # Subtle 1px border
    "divider": "#2e2e32",    # Subtle vertical separator
    "draw_on": "#10b981",    # Emerald green
    "draw_off": "#f59e0b",   # Amber warning
    "danger": "#ef4444",     # Red quit hover
}

# ---------- ink window: shows the drawings, clicks pass through it ----------
root = tk.Tk()
root.title("OverDraw ink")
root.overrideredirect(True)
root.geometry(f"{W}x{H}+0+0")
root.attributes("-topmost", True)
root.attributes("-transparentcolor", TRANS)

icon_path = get_app_dir() / "Icon.ico"
if icon_path.exists():
    try:
        root.iconbitmap(str(icon_path))
    except Exception:
        pass

canvas = tk.Canvas(root, bg=TRANS, highlightthickness=0)
canvas.pack(fill="both", expand=True)
root.update_idletasks()

hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
GWL_EXSTYLE = -20
style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
# LAYERED | TRANSPARENT (click-through) | TOOLWINDOW (no taskbar button)
user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | 0x80000 | 0x20 | 0x80)

# ---------- catcher window: nearly invisible, grabs the mouse in draw mode ----------
catcher = tk.Toplevel(root)
catcher.overrideredirect(True)
catcher.geometry(f"{W}x{H}+0+0")
catcher.configure(bg="white", cursor="crosshair")
catcher.attributes("-alpha", 0.01)
catcher.attributes("-topmost", True)

state = {"tool": "pen", "color": "#ff2d2d", "width": 4, "draw_mode": True}
history = []   # list of canvas item ids, in draw order
current = {"id": None, "x0": 0, "y0": 0, "pts": []}

# ---------- text tool ----------
editor = {"win": None, "txt": None, "x": 0, "y": 0, "color": "#ffffff", "size": 16}


def text_font_size():
    return max(12, state["width"] * 5)


def commit_text(cancel=False):
    """Place the text being typed on the canvas (or discard it)."""
    win = editor["win"]
    if win is None:
        return
    txt = editor["txt"]
    content = "" if cancel else txt.get("1.0", "end-1c").rstrip()
    editor["win"] = None
    editor["txt"] = None
    try:
        win.destroy()
    except Exception:
        pass
    if content:
        item = canvas.create_text(
            editor["x"], editor["y"], text=content, fill=editor["color"],
            font=("Segoe UI", editor["size"], "bold"), anchor="nw"
        )
        history.append(item)


def open_text_editor(x, y):
    commit_text()
    editor["x"], editor["y"] = x, y
    editor["color"] = state["color"]
    editor["size"] = text_font_size()

    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg=THEME["active"], padx=1, pady=1)
    win.geometry(f"+{x - 1}+{y - 1}")

    txt = tk.Text(
        win, width=10, height=1, wrap="none",
        font=("Segoe UI", editor["size"], "bold"),
        bg=THEME["bg"], fg=editor["color"], insertbackground=editor["color"],
        relief="flat", bd=0, highlightthickness=0, padx=0, pady=0,
        undo=True
    )
    txt.pack()

    def resize(e=None):
        lines = txt.get("1.0", "end-1c").split("\n")
        txt.config(height=len(lines), width=max(10, max(len(l) for l in lines) + 1))

    def on_return(e):
        commit_text()
        return "break"

    def on_shift_return(e):
        txt.insert("insert", "\n")
        resize()
        return "break"

    def on_escape(e):
        commit_text(cancel=True)
        return "break"

    txt.bind("<Return>", on_return)
    txt.bind("<Shift-Return>", on_shift_return)
    txt.bind("<Escape>", on_escape)
    txt.bind("<KeyRelease>", resize)

    editor["win"] = win
    editor["txt"] = txt
    win.update_idletasks()
    win.lift()
    win.focus_force()
    txt.focus_force()


def new_item(x, y):
    t, c, w = state["tool"], state["color"], state["width"]
    if t == "pen":
        return canvas.create_line(x, y, x, y, fill=c, width=w, capstyle="round",
                                  joinstyle="round", smooth=True)
    if t == "line":
        return canvas.create_line(x, y, x, y, fill=c, width=w, capstyle="round")
    if t == "arrow":
        return canvas.create_line(x, y, x, y, fill=c, width=w, arrow=tk.LAST,
                                  arrowshape=(16, 20, 7))
    if t == "rect":
        return canvas.create_rectangle(x, y, x, y, outline=c, width=w)
    if t == "oval":
        return canvas.create_oval(x, y, x, y, outline=c, width=w)


def erase_at(x, y):
    r = max(12, state["width"] * 2)
    for item in canvas.find_overlapping(x - r, y - r, x + r, y + r):
        canvas.delete(item)
        if item in history:
            history.remove(item)


def on_press(e):
    # Clicking anywhere finishes any text being typed
    commit_text()
    if state["tool"] == "text":
        open_text_editor(e.x, e.y)
        return
    if state["tool"] == "eraser":
        erase_at(e.x, e.y)
        return
    current["x0"], current["y0"] = e.x, e.y
    current["pts"] = [e.x, e.y]
    current["id"] = new_item(e.x, e.y)


def on_drag(e):
    if state["tool"] == "eraser":
        erase_at(e.x, e.y)
        return
    i = current["id"]
    if i is None:
        return
    if state["tool"] == "pen":
        current["pts"] += [e.x, e.y]
        canvas.coords(i, *current["pts"])
    else:
        canvas.coords(i, current["x0"], current["y0"], e.x, e.y)


def on_release(e):
    if current["id"] is not None:
        history.append(current["id"])
        current["id"] = None


catcher.bind("<ButtonPress-1>", on_press)
catcher.bind("<B1-Motion>", on_drag)
catcher.bind("<ButtonRelease-1>", on_release)


def undo():
    commit_text(cancel=True)
    while history:
        i = history.pop()
        if canvas.find_withtag(i):
            canvas.delete(i)
            break


def clear():
    commit_text(cancel=True)
    canvas.delete("all")
    history.clear()


def log_error(text):
    """Write errors next to the script or .exe so failures are never silent."""
    try:
        log = get_app_dir() / "overdraw_error.log"
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now()}]\n{text}\n\n")
    except Exception:
        pass


def save_screenshot():
    """Capture the whole screen (apps + annotations) to <Pictures>/Annotations."""
    hdc_screen = hdc_mem = hbmp = None
    try:
        commit_text()
        hide_tooltip()
        save_dir = get_pictures_folder() / "Annotations"
        save_dir.mkdir(parents=True, exist_ok=True)

        # Temporarily hide the floating toolbar so it isn't in the screenshot
        bar.withdraw()
        root.update_idletasks()
        root.update()
        time.sleep(0.15)  # give Windows a moment to actually remove the toolbar

        hdc_screen = user32.GetDC(None)
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
        hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, W, H)
        old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

        SRCCOPY = 0x00CC0020
        CAPTUREBLT = 0x40000000
        if not gdi32.BitBlt(hdc_mem, 0, 0, W, H, hdc_screen, 0, 0, SRCCOPY | CAPTUREBLT):
            if not gdi32.BitBlt(hdc_mem, 0, 0, W, H, hdc_screen, 0, 0, SRCCOPY):
                raise RuntimeError("BitBlt failed")

        # GetDIBits requires the bitmap to NOT be selected into a DC
        gdi32.SelectObject(hdc_mem, old_bmp)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = W
        bmi.bmiHeader.biHeight = -H  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB

        buf_size = W * H * 4
        buf = (ctypes.c_uint8 * buf_size)()
        lines = gdi32.GetDIBits(hdc_screen, hbmp, 0, H, buf, ctypes.byref(bmi), 0)

        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(None, hdc_screen)
        hbmp = hdc_mem = hdc_screen = None

        # Restore toolbar immediately
        bar.deiconify()
        bar.attributes("-topmost", True)
        bar.lift()

        if lines <= 0:
            raise RuntimeError("GetDIBits returned 0 scanlines")

        # BGRA -> RGB using fast slicing (no per-pixel Python loop)
        raw = bytes(buf)
        rgb = bytearray(W * H * 3)
        rgb[0::3] = raw[2::4]  # R
        rgb[1::3] = raw[1::4]  # G
        rgb[2::3] = raw[0::4]  # B

        filename = datetime.now().strftime("screen_%Y%m%d_%H%M%S.png")
        out_file = save_dir / filename
        _write_rgb_png(out_file, W, H, bytes(rgb))
        print(f"Saved: {out_file}")

        save_btn.config(text="✓", bg=THEME["draw_on"], fg="#052e16")
        root.after(900, lambda: save_btn.config(
            text="💾", bg=THEME["surface"], fg=THEME["fg"]
        ))
    except Exception:
        err = traceback.format_exc()
        print(err)
        log_error(err)
        try:
            if hbmp:
                gdi32.DeleteObject(hbmp)
            if hdc_mem:
                gdi32.DeleteDC(hdc_mem)
            if hdc_screen:
                user32.ReleaseDC(None, hdc_screen)
        except Exception:
            pass
        bar.deiconify()
        bar.attributes("-topmost", True)
        bar.lift()
        save_btn.config(text="!", bg=THEME["danger"], fg="white")
        root.after(1200, lambda: save_btn.config(
            text="💾", bg=THEME["surface"], fg=THEME["fg"]
        ))


# ---------- slim floating horizontal toolbar ----------
bar = tk.Toplevel(root)
bar.overrideredirect(True)  # Removes clunky Windows titlebar
bar.attributes("-topmost", True)
bar.attributes("-alpha", 0.96)
bar.configure(bg=THEME["border"], padx=1, pady=1)  # 1px crisp outer border
bar.geometry("+30+24")

# Windows 11 native rounded corners (gracefully ignored on Windows 10)
bar.update_idletasks()
try:
    bar_hwnd = user32.GetParent(bar.winfo_id()) or bar.winfo_id()
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        bar_hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4
    )
except Exception:
    pass

# ---------- taskbar button (the toolbar represents the app in the taskbar) ----------
bar.title("OverDraw")
if icon_path.exists():
    try:
        bar.iconbitmap(str(icon_path))
    except Exception:
        pass
try:
    bar_hwnd = user32.GetParent(bar.winfo_id()) or bar.winfo_id()
    ex = user32.GetWindowLongW(bar_hwnd, GWL_EXSTYLE)
    # APPWINDOW on, TOOLWINDOW off -> shows in the taskbar
    user32.SetWindowLongW(bar_hwnd, GWL_EXSTYLE, (ex | 0x40000) & ~0x80)
    bar.withdraw()
    bar.deiconify()  # re-map so Windows registers the taskbar button
except Exception:
    pass

# ---------- hover tooltip popup ----------
tip_win = tk.Toplevel(root)
tip_win.withdraw()
tip_win.overrideredirect(True)
tip_win.attributes("-topmost", True)
tip_win.configure(bg=THEME["border"], padx=1, pady=1)

tip_lbl = tk.Label(
    tip_win, text="", font=("Segoe UI", 8),
    bg=THEME["surface"], fg=THEME["fg"], padx=7, pady=3
)
tip_lbl.pack()

tip_timer = {"after_id": None}


def hide_tooltip(e=None):
    if tip_timer["after_id"] is not None:
        root.after_cancel(tip_timer["after_id"])
        tip_timer["after_id"] = None
    tip_win.withdraw()


def attach_tooltip(widget, text_or_fn, delay_ms=300):
    def show_now():
        tip_timer["after_id"] = None
        if not widget.winfo_exists() or not bar.winfo_viewable():
            return
        msg = text_or_fn() if callable(text_or_fn) else text_or_fn
        if not msg:
            return
        tip_lbl.config(text=msg)
        tip_win.update_idletasks()
        px = root.winfo_pointerx() + 10
        py = root.winfo_pointery() + 20
        tw = tip_win.winfo_reqwidth()
        th = tip_win.winfo_reqheight()
        if px + tw > W - 8:
            px = max(8, W - tw - 8)
        if py + th > H - 8:
            py = max(8, root.winfo_pointery() - th - 10)
        tip_win.geometry(f"+{px}+{py}")
        tip_win.deiconify()
        tip_win.lift()

    def on_enter(e):
        hide_tooltip()
        tip_timer["after_id"] = root.after(delay_ms, show_now)

    widget.bind("<Enter>", on_enter, add="+")
    widget.bind("<Leave>", hide_tooltip, add="+")
    widget.bind("<ButtonPress>", hide_tooltip, add="+")


main_frame = tk.Frame(bar, bg=THEME["bg"], padx=8, pady=5)
main_frame.pack(fill="both", expand=True)

# Draggable grip handle on left
drag_data = {"x": 0, "y": 0}


def start_drag(e):
    hide_tooltip()
    drag_data["x"] = e.x
    drag_data["y"] = e.y


def do_drag(e):
    x = bar.winfo_x() + e.x - drag_data["x"]
    y = bar.winfo_y() + e.y - drag_data["y"]
    bar.geometry(f"+{x}+{y}")


def add_divider():
    tk.Frame(main_frame, bg=THEME["divider"], width=1, height=22).pack(side="left", padx=6)


# ---------- round logo button: click = smoothly hide / show the toolbar ----------
LOGO_PNGS = {28: "iVBORw0KGgoAAAANSUhEUgAAABwAAAAcCAYAAAByDd+UAAAFYklEQVR42sWWX2xUxxXGf2fu3X/eXSeuSlrbJFWRbMSC1IrFEVFqxGNR6lAe1n5ojZIgUqmt2ko8IJ4QQghUqWqLlJbXFtGqbBUi8RIVXsofNQ4IYlnrIlYhUEMBuXFtLXvZ3XtnTh+4a9Zg07RqlZGO7tw7851vZr4z5x5YvpmOvgcMA+8AHwILgMa2EH97J57jreDjma0NSgBvAFcA10Gykrl47hsxlicW8EyyQeDiEw4jwC5DZOOxzm8XYx/PJG0PDAGfxsBwBZKVzMYYjX0MrURqOsjmOsj0vzERCY0xaoyZ831/6ElN2501wJyIqDEmigFLTEQ+C1mnBArMpVKpNZ1cBkgCE8YYXUaPz2ye56mIaE9Pj54+fVpPnDgRpVIpBSYKhUISMH4cXWMi8rJzLspms35fX99TAgtw+84dgiBY/h4Zg7UW3/e5cOEChUIBwMvn89HY2NjL1Wp1TESOAySNMVOA3bFjh52dndWV2sGDBxVQ3/ef2hmgg4ODum3bNt2/f7+qqkZRpKpq+/v7LTBVKpWSkk6nX200GudWrVolN2/elEqlwuHDh4nCEI1Xr6qICJOTk8zMzCAiqD4a9TwPay29vb2cPXuWdevWsXXrVoaGhjh06BA7d+7k5MmTaoxR59wWEonEMUCLxWKkqvqt1177jzQDtK+vT6emplRVtdVqqbVWx8fHdf369e1AasfFMeOc29SWSVVJJJN4nkcyfnaaiDzWVARrLatXr+bMmTNs2LCBZrOJMWZxvFKpkMvlUNU2cBOe5y0AunHjRmet1e3bty9Z/UqhL2L0Ky99VSuViqqqNhoNtdZqGIZaKpUU0F27dun169e1u7vbxbgFA3THWogxhmQisUyEGgw+Bh/B4Hkeqo7dPxinUChQq9VIJpM45xgdHaVcLmOMob+/n4GBAfL5vMS77jZt8e/fv8/kRx9x89atOFLAxBlJcTgiHBGKw1pL2jzH+d/c4+r0B+TzecIwZHR0lFOnTpFOp3HO0Wq1cM7hnFuygYWObP/oyDBLjrAv8TUdzv1Qv9l9QF9KDqlgdDj3Y/3Fc6rfWfczffe9sr4+sn3xyrSvzb59+1RVtbe31wFqjFnwRaSqqsVcLqdvvfmmlMt/5O69u2TM87ySfZtXsm+T875EYOcZTK+mPJ/jb61LFFIjfOy9z/lr73Li2xcXL38URfi+/6QqGueOqu/7/uUwDItr167VXx49yie3q/z11Nf5/otlGmHEX+rHuBL8gdefP8x8cIM/137Oi8lNzIQf4EVdbO75Ls36P5gNq6jTpdo/jmqN3y/7qVTqeBiGuwEThiFh1CKb+DLng6P8af6n1N08P3rhAsWuV7kW3OAnL0zQZb7Agr1Dzc0S6F0QhzEGMQbFLe7QWttOEAZwiUTiuL9nz55LBw4cmFbnColEQrvTXzTvh79jcvbxSu/cu83fOcmD1Cfckyvcan3Igp3BYZfNq1EUAdDV1YWIuJh0emRk5JKICCIyns/nf1utViPnnP/rXx3DRhaHw7mQUJuICOX3fs+ta/dBQARwhuFvDLNl6xaiKCT2haqSzWbZu3cv09PTUbFY9J1zO51zxwFMqVRKAhObN2/Wq1evRkG9rvUHDzQIAn0YBFqv1bXZaOruXd9Tg6cJP6G+9ygSjxw5oq1WS2u1mgZBoEEQaL1e13q9rufOnYsGBgYUmIg5jLTPN5VKrWk2m5eBnkwmY1XV6xRfVWk0GsseYSaTWUzmHRj78OFDD/gnsAm48dRfP5PJ/E9KjDZWROZin8uWjYtFlIh8+ihfSigiNu7/m9wqGs8N4/4zi6jPpUz8XArh/3up/y+XsEZ303csLgAAAABJRU5ErkJggg==", 42: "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", 56: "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"}
ERASER_PNGS = {18: "iVBORw0KGgoAAAANSUhEUgAAABIAAAASCAYAAABWzo5XAAABP0lEQVR42q2TPS8FURCGn9ndqyFoRaVRibgahZ+g0Oj8BZVINBJ+hJ6oKUXrF6BQKUSlkUjQIPfeR+FsnNzgro9JNjM758zXO++Bf5L4yWW1AAqgGxH+qqJa9v3Hb5JUSc+pW+pk1mGjBFF3oq6oT77LpTrWqLO8mrrphzwnfaJWavFlsqyLYXU/BXbVXrJfkt6oR68+wyMiOuoEcAy0gQ5Qpi2bbIDHb8dRZ9TbbJy6k07mW/8U8CzJUrp4pE6r133jPKjLg5LMp+rb2dmUepOSXKlzOSVq6edBjcNZ5hsBRoFTYDEiLmocB22qXvVsNuZBRsqyCfmGkr2XgbpTj6K21DL7ogmrV9WFxq9fLSKip7aBXeA14XQPtIBxoNtfBxgC1iLiXC2q5AS4Aw4T+SIBL9DLgslIWaWY/Ozv8gYxPnJFYktzbwAAAABJRU5ErkJggg==", 27: "iVBORw0KGgoAAAANSUhEUgAAABsAAAAbCAYAAACN1PRVAAAB2UlEQVR42u2WsUscURDGZy6nRhQJIZ0QkkJimcJG0MJGQpr8Bem0SxcCaW2O2ImdnSR219iki5VYGEsLEa6VJATBRnJ3udufzfdkstyZvXPtHDh23zz2+2a+mTf3zO6tBPMyQIAHZobwMnen9EgBByp3LglQAVzvK8A34JP813tlyZYy2+Rf29JetQyiqp6PgK8i+At0gJbW72NQtyV6ARwHomRZWL8ZilByJeleAb97ECXrivQCeDpQE6WC6/1jAO3Q39p6vi6cXYwI2AqRdwsQnQKPlZkX7bhJoF4woyTrATCdSlCU6DlwKIB94Esfwiz4doCHeWVulA5YBH4IYBeYlH8vRxglXetVghunAvAS+COAjdz+E+BE2aT6NIG3SZVC0yOcow8C2U5+BTGq9Xw4wGfAwsBTI0g4p6jPgSX5xvScBb6L6Ah4NvR4Cs2xKsCfwIx8y8Av+evARJljaT208jvVCaBWuBGK/EcBI1rv5kbRaqhjaqiev2HIR4Aa8BmYL+VaALi7owM5ZmaZ9rvufhkkmzKz7n9wK2bWcvdmws1L58A40AhTYRhL3zWEdy1p1cxMGbmZtc1s28ymzayjCAe1TLhnwrM7uQANfJUr5e6QwN07cX0FV4CTxjAFbDYAAAAASUVORK5CYII=", 36: "iVBORw0KGgoAAAANSUhEUgAAACQAAAAkCAYAAADhAJiYAAACYklEQVR42u2XP2hUQRDGv8lpPMEgUQJGO4sgCoL4p7UQ7BQCFoKCjUUKIY2ttYUWgo2xtFUMGFAQRAvRLiAIQkALQZRE8E9AjXn3fjazMKxPc7m7l1yRgWXfvV1uvv3mm9l50oZtWJ8bYID1C5CB8LuxnmAikN3AUP5+LcFs8nkEmAYWgQ/ARFxfazAHgTn+tjNrAsr1ksCcAr46gGWgBAofP4DDtWoKGEjaACYDG0XGTsvn98BoLZpKp3SGbgbHLaotgXwJbPXDWK/1Mgw8zEL0P/vt8+2ehS6A2Qe8DmDasdIZ/A4MJ4Z7Id6TwOdVgkkhLYEFYFvHgGLlBSYCiGKVYJK+JjsOWVZ5r9OZFWG+2HGWhUwa8sqb7JPXlbINISc254ET3TCTwOwFZoODWWAPcL4NDaW1V8BYx5U66OU48DE4uJ8uS1+/+g9QZXg3A2zvBkzDRXwMWApOrmV7Usbdy3QSxXuj6xYkOLrjf7oIXAhXhcUyADSBJ1nhK4FL+fWykq1E37LPJumtPw+YWRGfHeC8pELSZklfJJ0zs0d+uJaZ0e2FacAh4GdgaX9FuEaB5yGsb4ADPW8zQoadDc7mgB0hZEeAd2H9MbCztp4nsHAlOH3q7I37fZTsVsjM+vrnCoEDvAjZVwKXqxr7OrvBBjCYaQXgGzCegNf2uRPSOY1Bn3cBd103z4Cjvr+Z7W9nrP+3WjtmOTNmBjAi6bSkpWyP+SgkNfy5XG0AJG2R9MDMFpLPlQQ8Rf02VVUe8lqRTjstaUzSL0m9zppSUtN9qAOG11FDVR1irc7Nyr7Psj/Vz41V7L9GuwAAAABJRU5ErkJggg=="}


def pick_by_scale(table, base):
    """Choose the embedded PNG that best matches the screen's DPI scaling."""
    scale = root.winfo_fpixels("1i") / 96.0
    want = base * scale
    key = min(table, key=lambda k: abs(k - want))
    return key, tk.PhotoImage(data=table[key])


_logo_px, logo_img = pick_by_scale(LOGO_PNGS, 28)
LOGO_SIZE = _logo_px + 4
logo = tk.Canvas(
    main_frame, width=LOGO_SIZE, height=LOGO_SIZE, bg=THEME["bg"],
    highlightthickness=0, bd=0, cursor="hand2"
)
logo.pack(side="left", padx=(0, 4))
logo_ring = logo.create_oval(0, 0, LOGO_SIZE - 1, LOGO_SIZE - 1, outline=THEME["border"], width=1)
logo.create_image(LOGO_SIZE // 2, LOGO_SIZE // 2, image=logo_img)

toolbar = {"collapsed": False, "animating": False, "moved": False}


def logo_press(e):
    hide_tooltip()
    toolbar["moved"] = False
    start_drag(e)


def logo_motion(e):
    if abs(e.x - drag_data["x"]) + abs(e.y - drag_data["y"]) > 4:
        toolbar["moved"] = True
    if toolbar["moved"]:
        do_drag(e)


def logo_release(e):
    if not toolbar["moved"]:
        toggle_toolbar()


def logo_hover(on):
    logo.itemconfig(logo_ring, outline=THEME["active"] if on else THEME["border"], width=2 if on else 1)


logo.bind("<ButtonPress-1>", logo_press)
logo.bind("<B1-Motion>", logo_motion)
logo.bind("<ButtonRelease-1>", logo_release)
logo.bind("<Enter>", lambda e: logo_hover(True), add="+")
logo.bind("<Leave>", lambda e: logo_hover(False), add="+")
attach_tooltip(logo, lambda: "Show toolbar" if toolbar["collapsed"] else "Hide toolbar (click) · drag to move")

grip = tk.Label(
    main_frame, text="⠿", font=("Segoe UI", 10),
    bg=THEME["bg"], fg=THEME["muted"], cursor="fleur", padx=2
)
grip.pack(side="left")
grip.bind("<ButtonPress-1>", start_drag)
grip.bind("<B1-Motion>", do_drag)
attach_tooltip(grip, "Drag toolbar")


def apply_mode(draw_enabled):
    state["draw_mode"] = draw_enabled
    if state["draw_mode"]:
        catcher.deiconify()
        catcher.attributes("-topmost", True)
        mode_btn.config(text="● DRAW", bg=THEME["draw_on"], fg="#052e16")
    else:
        commit_text()
        catcher.withdraw()
        mode_btn.config(text="○ PASS", bg=THEME["draw_off"], fg="#451a03")
    bar.attributes("-topmost", True)
    bar.lift()


# Mode toggle pill
def toggle_mode():
    apply_mode(not state["draw_mode"])


mode_btn = tk.Button(
    main_frame, text="● DRAW", font=("Segoe UI", 8, "bold"),
    bg=THEME["draw_on"], fg="#052e16", activebackground=THEME["draw_on"],
    relief="flat", bd=0, padx=8, pady=4, cursor="hand2", command=toggle_mode
)
mode_btn.pack(side="left")
attach_tooltip(
    mode_btn,
    lambda: "Draw mode (click for Pass-through) · Ctrl+Alt+D"
    if state["draw_mode"]
    else "Pass-through mode (click for Draw) · Ctrl+Alt+D"
)

add_divider()

# Tools strip
tool_buttons = {}
tools_list = [
    ("pen", "✎"), ("line", "╱"), ("arrow", "↗"),
    ("rect", "□"), ("oval", "○"), ("text", "T"), ("eraser", "⌫")
]
tool_names = {
    "pen": "Pen",
    "line": "Line",
    "arrow": "Arrow",
    "rect": "Rectangle",
    "oval": "Oval",
    "text": "Text · click, type, Enter to place · Shift+Enter new line · Esc cancel · size = slider",
    "eraser": "Eraser",
}


def set_tool(t):
    commit_text()
    state["tool"] = t
    catcher.config(cursor="xterm" if t == "text" else "crosshair")
    for name, b in tool_buttons.items():
        if name == t:
            b.config(bg=THEME["active"], fg="white")
        else:
            b.config(bg=THEME["surface"], fg=THEME["fg"])
    if not state["draw_mode"]:
        toggle_mode()


for name, icon in tools_list:
    if name == "eraser":
        # drawn eraser icon, sized to match the other tool buttons
        _, eraser_img = pick_by_scale(ERASER_PNGS, 18)
        ref = tool_buttons["pen"]
        ref.update_idletasks()
        b = tk.Button(
            main_frame, image=eraser_img, compound="center",
            bg=THEME["surface"], activebackground=THEME["active"],
            relief="flat", bd=0, highlightthickness=0, padx=0, pady=0,
            width=ref.winfo_reqwidth(), height=ref.winfo_reqheight(),
            cursor="hand2", command=lambda n=name: set_tool(n)
        )
        b.image = eraser_img
    else:
        b = tk.Button(
            main_frame, text=icon, font=("Segoe UI", 9, "bold" if name == "text" else "normal"),
            bg=THEME["surface"], fg=THEME["fg"],
            activebackground=THEME["active"], activeforeground="white",
            relief="flat", bd=0, width=3, pady=3, cursor="hand2",
            command=lambda n=name: set_tool(n)
        )
    b.pack(side="left", padx=1)
    b.bind("<Enter>", lambda e, btn=b, n=name: btn.config(bg=THEME["hover"]) if state["tool"] != n else None)
    b.bind("<Leave>", lambda e, btn=b, n=name: btn.config(bg=THEME["surface"]) if state["tool"] != n else None)
    attach_tooltip(b, tool_names[name])
    tool_buttons[name] = b

add_divider()

# Color swatches row
swatch_buttons = {}
colors = [
    ("#ff2d2d", "Red"),
    ("#ffd400", "Yellow"),
    ("#10b981", "Green"),
    ("#3b82f6", "Blue"),
    ("#a855f7", "Purple"),
    ("#ffffff", "White"),
]


def pick_color(c=None):
    hide_tooltip()
    prev_mode = state["draw_mode"]
    if c is None:
        # Temporarily switch to pass-through mode so you can click inside the picker freely
        apply_mode(False)
        try:
            c = colorchooser.askcolor(color=state["color"], parent=bar)[1]
        finally:
            apply_mode(prev_mode)
    if c:
        state["color"] = c
        custom_btn.config(bg=c)
        for hex_col, sw in swatch_buttons.items():
            sw.config(highlightthickness=2 if hex_col == c else 0)
        if state["tool"] == "eraser":
            set_tool("pen")


for c, cname in colors:
    sw = tk.Frame(
        main_frame, bg=c, width=16, height=16, cursor="hand2",
        highlightbackground="white", highlightthickness=2 if c == state["color"] else 0
    )
    sw.pack_propagate(False)
    sw.pack(side="left", padx=1.5)
    sw.bind("<Button-1>", lambda e, col=c: pick_color(col))
    attach_tooltip(sw, f"Color: {cname} ({c})")
    swatch_buttons[c] = sw

custom_btn = tk.Button(
    main_frame, text="+", font=("Segoe UI", 8, "bold"),
    bg=state["color"], fg="black", relief="flat", bd=0,
    width=2, pady=2, cursor="hand2", command=pick_color
)
custom_btn.pack(side="left", padx=(3, 0))
attach_tooltip(custom_btn, "Custom color picker")

add_divider()

# Compact stroke size slider + live readout
size_lbl = tk.Label(
    main_frame, text="4px", font=("Segoe UI", 8),
    bg=THEME["bg"], fg=THEME["muted"], width=4
)
size_lbl.pack(side="left", padx=(0, 2))
attach_tooltip(size_lbl, lambda: f"Stroke size: {state['width']}px · text size: {text_font_size()}pt")


def set_width(v):
    val = int(float(v))
    state["width"] = val
    size_lbl.config(text=f"{val}px")


size_scale = tk.Scale(
    main_frame, from_=1, to=30, orient="horizontal", length=64,
    bg=THEME["bg"], fg=THEME["fg"], troughcolor=THEME["surface"],
    activebackground=THEME["active"], highlightthickness=0, bd=0,
    sliderlength=12, width=7, showvalue=False, command=set_width
)
size_scale.pack(side="left")
size_scale.set(4)
attach_tooltip(size_scale, lambda: f"Stroke size: {state['width']}px (1–30) · text size: {text_font_size()}pt")

add_divider()


# Action buttons (Save / Undo / Clear / Quit)
def make_action_btn(text, cmd, hover_bg=THEME["hover"], fg=THEME["fg"]):
    btn = tk.Button(
        main_frame, text=text, font=("Segoe UI", 8, "bold"),
        bg=THEME["surface"], fg=fg,
        activebackground=hover_bg, activeforeground="white",
        relief="flat", bd=0, padx=6, pady=3, cursor="hand2", command=cmd
    )
    btn.bind("<Enter>", lambda e, b=btn, hb=hover_bg: b.config(bg=hb, fg="white"))
    btn.bind("<Leave>", lambda e, b=btn, orig_fg=fg: b.config(bg=THEME["surface"], fg=orig_fg))
    return btn


save_btn = make_action_btn("💾", save_screenshot)
save_btn.pack(side="left", padx=1)
attach_tooltip(save_btn, "Save screenshot to Pictures\\Annotations")

undo_btn = make_action_btn("↶", undo)
undo_btn.pack(side="left", padx=1)
attach_tooltip(undo_btn, "Undo · Ctrl+Alt+Z")

clear_btn = make_action_btn("🗑", clear)
clear_btn.pack(side="left", padx=1)
attach_tooltip(clear_btn, "Delete / Clear all · Ctrl+Alt+C")

quit_btn = make_action_btn("✕", root.destroy, hover_bg=THEME["danger"], fg=THEME["muted"])
quit_btn.pack(side="left", padx=(3, 0))
attach_tooltip(quit_btn, "Quit · Ctrl+Alt+Q")

set_tool("pen")

# ---------- smooth collapse / expand ----------
def ease(t):
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def animate_bar(w_from, w_to, done, duration=0.26):
    h = bar.winfo_height()
    t0 = time.perf_counter()
    toolbar["animating"] = True

    def step():
        if not bar.winfo_exists():
            return
        t = min(1.0, (time.perf_counter() - t0) / duration)
        w = int(w_from + (w_to - w_from) * ease(t))
        bar.geometry(f"{w}x{h}+{bar.winfo_x()}+{bar.winfo_y()}")
        if t < 1.0:
            root.after(10, step)
        else:
            toolbar["animating"] = False
            done()

    step()


def toggle_toolbar():
    if toolbar["animating"]:
        return
    hide_tooltip()
    bar.update_idletasks()
    cur_w = bar.winfo_width()
    if not toolbar["collapsed"]:
        collapsed_w = 2 + logo.winfo_x() * 2 + LOGO_SIZE
        toolbar["collapsed"] = True
        animate_bar(cur_w, collapsed_w, lambda: None)
    else:
        full_w = bar.winfo_reqwidth()
        toolbar["collapsed"] = False

        def finished():
            # back to natural size so the bar keeps fitting its content
            x, y = bar.winfo_x(), bar.winfo_y()
            bar.wm_geometry("")
            bar.geometry(f"+{x}+{y}")

        animate_bar(cur_w, full_w, finished)


# ---------- global hotkeys (polled, no extra libraries) ----------
VK = {"ctrl": 0x11, "alt": 0x12, "D": 0x44, "Z": 0x5A, "C": 0x43, "Q": 0x51}
was_down = {k: False for k in "DZCQ"}
actions = {"D": toggle_mode, "Z": undo, "C": clear, "Q": lambda: root.destroy()}


def down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def poll():
    mods = down(VK["ctrl"]) and down(VK["alt"])
    for k in "DZCQ":
        d = mods and down(VK[k])
        if d and not was_down[k]:
            actions[k]()
            if not root.winfo_exists():
                return
        was_down[k] = d
    if bar.state() == "iconic":
        bar.deiconify()
    # keep ink + toolbar above other windows
    root.attributes("-topmost", True)
    if state["draw_mode"]:
        catcher.attributes("-topmost", True)
    if editor["win"] is not None:
        editor["win"].attributes("-topmost", True)
    bar.attributes("-topmost", True)
    if tip_win.winfo_viewable():
        tip_win.attributes("-topmost", True)
    root.after(60, poll)


poll()
bar.lift()
root.mainloop()