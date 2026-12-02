# OverDraw

Draw arrows, shapes, highlights, and text over anything on your screen, and save full-screen captures to `Pictures\Annotations`.

## Download & Install (No Python Required)
1. Go to the **Releases** page on GitHub and download **`OverDraw-Setup.exe`** (or **`OverDraw-Portable.zip`**).
2. Run the installer and launch **OverDraw**.

> **Note on Windows SmartScreen / Antivirus Warnings:**  
> Because OverDraw is a small independent open-source tool without a paid code-signing certificate, Windows SmartScreen or an antivirus scanner may occasionally show a warning or flag the `.exe` as unfamiliar.  
> - **Why this happens:** It uses standard Windows APIs (`ctypes` / `user32` / `gdi32`) for global hotkeys and screen capture, which heuristic scanners sometimes flag on unsigned Python bundles.  
> - **What you can do:** You can inspect the full source code in `annotate.py` (pure Python + `tkinter`, zero external packages) or run it directly with `python annotate.py`. If you use the `.exe` and see SmartScreen, click **More info → Run anyway**.

## Hotkeys
- `Ctrl + Alt + D` — Toggle **Draw** / **Pass-through** mode
- `Ctrl + Alt + Z` — Undo
- `Ctrl + Alt + C` — Clear all
- `Ctrl + Alt + Q` — Quit