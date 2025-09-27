from __future__ import annotations
import re
import ctypes
from ctypes import wintypes
from typing import Optional, Tuple, List
import psutil
import win32gui
import win32process
import mss
import numpy as np

user32 = ctypes.windll.user32
shcore = ctypes.windll.shcore


def set_process_dpi_aware() -> None:
    # Try per-monitor-DPI awareness on Win10/11
    try:
        shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def get_window_dpi(hwnd: int) -> int:
    try:
        dpi = user32.GetDpiForWindow(hwnd)
        return dpi or 96
    except Exception:
        return 96


def enum_windows_for_process(exe_name_contains: Optional[str], title_regex: Optional[str]) -> List[Tuple[int, str, int]]:
    """
    Return [(hwnd, title, pid), ...] matching filters.
    """
    results: List[Tuple[int, str, int]] = []

    def callback(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd)
        if not title:
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            p = psutil.Process(pid)
            exe_ok = True
            if exe_name_contains:
                exe_ok = (exe_name_contains.lower() in (p.name() or "").lower())
            title_ok = True
            if title_regex:
                try:
                    title_ok = re.search(title_regex, title, re.IGNORECASE) is not None
                except re.error:
                    title_ok = False
            if exe_ok and title_ok:
                results.append((hwnd, title, pid))
        except Exception:
            pass
        return True

    win32gui.EnumWindows(callback, None)
    return results


def get_window_rect(hwnd: int) -> Tuple[int, int, int, int]:
    """
    Returns (left, top, right, bottom) in screen coordinates.
    """
    rect = win32gui.GetWindowRect(hwnd)
    # Optionally exclude borders: for now use full window rect (game is typically borderless)
    return rect  # type: ignore


def grab_window_bgr(hwnd: int) -> Optional[np.ndarray]:
    """
    Capture window rectangle using MSS. Returns BGR numpy array (H, W, 3) or None.
    """
    try:
        l, t, r, b = get_window_rect(hwnd)
        w = max(1, r - l)
        h = max(1, b - t)
        monitor = {"left": l, "top": t, "width": w, "height": h}
        with mss.mss() as sct:
            shot = sct.grab(monitor)
            img = np.array(shot)  # RGBA
            bgr = img[:, :, :3][:, :, ::-1].copy()  # to BGR
            return bgr
    except Exception:
        return None
