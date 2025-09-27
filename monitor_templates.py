#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Continuous desktop monitoring for multiple templates (hardcoded), grayscale, cooldown,
priority queue with global block window, hotkey on hit, and LoL game-only capture.

Changes delivered:
1) Global "block window" after executing an event (e.g., 15s): during this time,
   no other template will execute. Events are queued and run after the block expires.
2) Capture only the League of Legends game window (not the client). The script
   finds the HWND for the game (prefers process name "League of Legends.exe";
   fallback by window title contains "League of Legends" and NOT "Client").
"""

from __future__ import annotations
import os
import re
import time
import threading
import queue
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Optional

import cv2
import numpy as np
import mss
import psutil  # NEW: to confirm process exe name

# =====================
# ----- CONFIG ----------
# =====================

DEBUG_DIR = "debug"
FPS_TARGET = 8  # capture/match rate (frames per second)
COOLDOWN_SECONDS = 30.0  # per-template debounce after a hit
MATCH_METHOD = cv2.TM_CCOEFF_NORMED

# Target LoL game hints (hardcoded)
TARGET_WINDOW_HINT = "League of Legends"  # must be in window title
TARGET_WINDOW_EXCLUDE = "Client"  # exclude client windows by title
TARGET_EXE_HINT = "League of Legends.exe"  # preferred by process name

# Hardcoded templates:
# - path: file path to template image
# - threshold: score threshold (0..1)
# - priority: 1..100 (higher executes earlier in the queue)
# - scales: list of floats (e.g., [0.9, 1.0, 1.1]) -- keep short for CPU
# - shortcut: hotkey string (e.g., "f12", "ctrl+shift+1") to send when matched
# - block_seconds: GLOBAL block time after executing this event (no other events run during this time)
TEMPLATES = [
    {
        "id": "tpl_anc",
        "name": "Ancient Dragon Died",
        "path": "templates/ancient_dragon_ico.png",
        "threshold": 0.87,
        "priority": 90,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,  # NEW
    },
    {
        "id": "tpl_arauto",
        "name": "Arauto Died",
        "path": "templates/arauto.png",
        "threshold": 0.90,
        "priority": 80,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_baron",
        "name": "Baron Died",
        "path": "templates/baron_nashor.png",
        "threshold": 0.90,
        "priority": 70,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_cloud_dragon",
        "name": "Cloud Dragon died",
        "path": "templates/cloud_dragon.png",
        "threshold": 0.90,
        "priority": 69,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_hextec_dragon",
        "name": "Hextec Dragon died",
        "path": "templates/hextec_dragon.png",
        "threshold": 0.90,
        "priority": 68,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_infernal_dragon",
        "name": "Infernal Dragon died",
        "path": "templates/infernal_dragon.png",
        "threshold": 0.90,
        "priority": 67,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_mountain_dragon",
        "name": "Mountain Dragon Died",
        "path": "templates/mountain_dragon.png",
        "threshold": 0.90,
        "priority": 66,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_ocean_dragon",
        "name": "Ocean Dragon Died",
        "path": "templates/ocean_dragon.png",
        "threshold": 0.90,
        "priority": 65,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_quimtec_dragon",
        "name": "Quimtec Dragon Died",
        "path": "templates/quimtec_dragon.png",
        "threshold": 0.90,
        "priority": 64,
        "scales": [1.0],
        "shortcut": "alt+z",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_vastilarva",
        "name": "Vastilarva Died",
        "path": "templates/vastilarva.png",
        "threshold": 0.90,
        "priority": 63,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
    {
        "id": "tpl_atakhan",
        "name": "Atakhan Died",
        "path": "templates/atakhan.png",
        "threshold": 0.90,
        "priority": 62,
        "scales": [1.0],
        "shortcut": "f12",
        "block_seconds": 15.0,
    },
]

# =====================
# ----- HOTKEYS --------
# =====================

try:
    import keyboard  # type: ignore

    HAVE_KEYBOARD = True
except Exception:
    HAVE_KEYBOARD = False

user32 = ctypes.windll.user32

VK = {
    "SHIFT": 0x10,
    "CTRL": 0x11,
    "CONTROL": 0x11,
    "ALT": 0x12,
    "WIN": 0x5B,  # Left Windows key
}
KEYEVENTF_KEYUP = 0x0002


def _vk_from_token(tok: str) -> Optional[int]:
    t = tok.upper()
    if t in VK:
        return VK[t]
    m = re.fullmatch(r"F(\d{1,2})", t)  # F1..F24
    if m:
        n = int(m.group(1))
        if 1 <= n <= 24:
            return 0x6F + n
    if len(t) == 1:
        if "A" <= t <= "Z" or "0" <= t <= "9":
            return ord(t)
    return None


def send_hotkey(combo: str, repeat: int = 1) -> None:
    combo = combo.strip()
    if not combo:
        return
    if HAVE_KEYBOARD:
        for _ in range(max(1, repeat)):
            try:
                keyboard.send(combo.lower(), do_press=True, do_release=True)
                time.sleep(0.03)
            except Exception:
                pass
        return
    tokens = re.split(r"[+\- ]+", combo.strip(), flags=re.IGNORECASE)
    tokens = [t for t in tokens if t]
    if not tokens:
        return
    mods: List[int] = []
    main_vk: Optional[int] = None
    for tok in tokens:
        vk = _vk_from_token(tok)
        if vk is None:
            continue
        if tok.upper() in ("CTRL", "CONTROL", "SHIFT", "ALT", "WIN"):
            mods.append(vk)
        else:
            main_vk = vk
    if main_vk is None:
        return
    for _ in range(max(1, repeat)):
        for m in mods:
            user32.keybd_event(m, 0, 0, 0)
        user32.keybd_event(main_vk, 0, 0, 0)
        user32.keybd_event(main_vk, 0, KEYEVENTF_KEYUP, 0)
        for m in reversed(mods):
            user32.keybd_event(m, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


# =====================
# ----- MODELS ----------
# =====================

@dataclass
class TemplateCfg:
    id: str
    name: str
    threshold: float
    priority: int
    shortcut: Optional[str] = None
    block_seconds: float = 0.0  # NEW: global lock-out after execution
    gray_scales: List[Tuple[float, np.ndarray]] = field(default_factory=list)


@dataclass(order=True)
class ActionEvent:
    sort_index: Tuple[int, float, int] = field(init=False, repr=False)
    priority: int
    timestamp: float
    counter: int
    template_id: str
    template_name: str
    score: float
    abs_x: int
    abs_y: int
    w: int
    h: int
    debug_path: str
    shortcut: Optional[str] = None
    repeat: int = 1
    block_seconds: float = 0.0  # NEW: per-event block window

    def __post_init__(self):
        self.sort_index = (-int(self.priority), float(self.timestamp), int(self.counter))


# =====================
# ----- UTILS ----------
# =====================

def ensure_dirs() -> None:
    os.makedirs(DEBUG_DIR, exist_ok=True)
    os.makedirs("templates", exist_ok=True)


def load_template_gray(path: str) -> np.ndarray:
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise FileNotFoundError(f"Template not found: {path}")
    if img.ndim == 3 and img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    elif img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    elif img.ndim == 2:
        pass
    else:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return img


def build_templates(cfg_list: List[dict]) -> List[TemplateCfg]:
    out: List[TemplateCfg] = []
    for c in cfg_list:
        base = load_template_gray(c["path"])
        scales = c.get("scales", [1.0]) or [1.0]
        scaled: List[Tuple[float, np.ndarray]] = []
        for s in scales:
            if s == 1.0:
                scaled.append((1.0, base))
            else:
                interp = cv2.INTER_AREA if s < 1.0 else cv2.INTER_CUBIC
                resized = cv2.resize(base, (0, 0), fx=s, fy=s, interpolation=interp)
                scaled.append((s, resized))
        out.append(TemplateCfg(
            id=c["id"],
            name=c["name"],
            threshold=float(c["threshold"]),
            priority=int(c["priority"]),
            shortcut=c.get("shortcut"),
            block_seconds=float(c.get("block_seconds", 0.0)),  # NEW
            gray_scales=scaled
        ))
    return out


# ---------- Windows helpers to find LoL game window ----------
# Using ctypes + psutil (no pywin32 needed)

def _enum_windows() -> List[int]:
    hwnds: List[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, ctypes.c_void_p)
    def enum_proc(hWnd, lParam):
        if user32.IsWindowVisible(hWnd) and user32.GetWindowTextLengthW(hWnd) > 0:
            hwnds.append(hWnd)
        return True

    user32.EnumWindows(enum_proc, 0)
    return hwnds


def _get_window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd) + 1
    buf = ctypes.create_unicode_buffer(length)
    user32.GetWindowTextW(hwnd, buf, length)
    return buf.value


def _get_pid(hwnd: int) -> int:
    _tid = wintypes.DWORD()
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _proc_name(pid: int) -> str:
    try:
        p = psutil.Process(pid)
        return p.name() or ""
    except Exception:
        return ""


def find_lol_game_hwnd() -> Optional[int]:
    """
    Prefer process name == 'League of Legends.exe'.
    Fallback: title contains 'League of Legends' and NOT contains 'Client'.
    Returns a single best candidate HWND or None.
    """
    candidates: List[int] = _enum_windows()
    # Try by process name first
    for hwnd in candidates:
        pid = _get_pid(hwnd)
        name = _proc_name(pid)
        if name.lower() == TARGET_EXE_HINT.lower():
            return hwnd
    # Fallback by title heuristics
    best: Optional[int] = None
    for hwnd in candidates:
        title = _get_window_text(hwnd)
        if not title:
            continue
        if TARGET_WINDOW_HINT.lower() in title.lower() and TARGET_WINDOW_EXCLUDE.lower() not in title.lower():
            best = hwnd
            break
    return best


def get_window_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    """
    Return (left, top, right, bottom) for the given hwnd, or None if invalid.
    """
    if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)


def grab_lol_window_gray() -> Tuple[Optional[np.ndarray], Tuple[int, int]]:
    """
    Capture ONLY the LoL game window region (borderless/windowed).
    Returns (gray_image or None, (left, top) offset).
    """
    hwnd = find_lol_game_hwnd()
    if not hwnd:
        return None, (0, 0)
    r = get_window_rect(hwnd)
    if not r:
        return None, (0, 0)
    left, top, right, bottom = r
    w = max(1, right - left)
    h = max(1, bottom - top)
    with mss.mss() as sct:
        shot = sct.grab({"left": left, "top": top, "width": w, "height": h})
        bgr = cv2.cvtColor(np.array(shot), cv2.COLOR_BGRA2BGR)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        return gray, (left, top)


def draw_and_save_debug_color(
        screen_gray: np.ndarray,
        xy: Tuple[int, int],
        wh: Tuple[int, int],
        out_path: str,
        label: str = ""
) -> None:
    x, y = xy
    w, h = wh
    dbg = cv2.cvtColor(screen_gray, cv2.COLOR_GRAY2BGR)
    cv2.rectangle(dbg, (x, y), (x + w, y + h), (0, 255, 0), 2)
    if label:
        cv2.putText(dbg, label, (x, max(0, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)
    cv2.imwrite(out_path, dbg)


# ==========================
# ----- WORKER THREAD -------
# ==========================

class EventWorker:
    """
    Consumes ActionEvents by priority. NEW: global busy window (block_until).
    While busy, no event is executed; events remain queued and will execute after block.
    """

    def __init__(self) -> None:
        self.q: "queue.PriorityQueue[ActionEvent]" = queue.PriorityQueue()
        self._stop = threading.Event()
        self._thr = threading.Thread(target=self._loop, name="EventWorker", daemon=True)
        self._counter_dbg = 0
        self._block_until: float = 0.0  # NEW: global busy-until timestamp

    def start(self) -> None:
        self._thr.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            self.q.put_nowait(ActionEvent(
                priority=-9999, timestamp=time.time(), counter=0,
                template_id="_", template_name="_", score=0.0,
                abs_x=0, abs_y=0, w=0, h=0, debug_path="", shortcut=None, block_seconds=0.0
            ))
        except Exception:
            pass
        self._thr.join(timeout=2.0)

    def enqueue(self, ev: ActionEvent) -> None:
        self.q.put_nowait(ev)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                ev = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            if ev.template_id == "_" and ev.priority == -9999:
                continue

            # If globally busy, put back and wait until free
            now = time.time()
            if now < self._block_until:
                self.q.put(ev)  # re-queue the same event
                time.sleep(min(0.25, self._block_until - now))
                continue

            # Execute event
            print(
                f"[QUEUE] Executing | prio={ev.priority} | tpl={ev.template_name} | "
                f"score={ev.score:.3f} | at=({ev.abs_x},{ev.abs_y}) | debug={ev.debug_path}"
            )
            if ev.shortcut:
                try:
                    send_hotkey(ev.shortcut, repeat=ev.repeat)
                    print(f"[QUEUE] Shortcut sent: {ev.shortcut}")
                except Exception as e:
                    print(f"[QUEUE] Shortcut failed ({ev.shortcut}): {e}")

            # Set global block window after execution (NEW)
            if ev.block_seconds and ev.block_seconds > 0:
                self._block_until = time.time() + float(ev.block_seconds)
                print(f"[QUEUE] Global block for {ev.block_seconds:.1f}s")


# =====================
# ----- DETECTOR -------
# =====================

class TemplateMonitor:
    def __init__(self, templates: List[TemplateCfg], worker: EventWorker) -> None:
        self.templates = templates
        self.worker = worker
        self._cooldowns: Dict[str, float] = {}  # template_id -> last_hit_ts
        self._counter = 0

    def run(self) -> None:
        print("[INFO] Starting monitor (LoL game-only). Press Ctrl+C to stop.")
        try:
            while True:
                t0 = time.time()

                # --- Capture ONLY the LoL game window ---
                frame_gray, (off_left, off_top) = grab_lol_window_gray()
                if frame_gray is None:
                    print("[INFO] Waiting for League of Legends game window...")
                    time.sleep(1.0)
                    continue

                H, W = frame_gray.shape[:2]

                for tpl in self.templates:
                    # Per-template cooldown
                    last = self._cooldowns.get(tpl.id, 0.0)
                    if (t0 - last) < COOLDOWN_SECONDS:
                        continue

                    best_score = -1.0
                    best_xy = (0, 0)
                    best_wh = (0, 0)

                    for scale, tgray in tpl.gray_scales:
                        th, tw = tgray.shape[:2]
                        if th > H or tw > W:
                            continue
                        res = cv2.matchTemplate(frame_gray, tgray, MATCH_METHOD)
                        _minVal, maxVal, _minLoc, maxLoc = cv2.minMaxLoc(res)
                        if maxVal > best_score:
                            best_score = float(maxVal)
                            best_xy = (int(maxLoc[0]), int(maxLoc[1]))
                            best_wh = (tw, th)

                    if best_score >= tpl.threshold and best_wh != (0, 0):
                        # Set template cooldown and emit event
                        self._cooldowns[tpl.id] = t0

                        # Save debug (relative to game window)
                        os.makedirs(DEBUG_DIR, exist_ok=True)
                        ts = int(t0)
                        dbg_name = f"{ts}_{tpl.id}_{best_score:.3f}.jpg".replace(":", "_")
                        dbg_path = os.path.join(DEBUG_DIR, dbg_name)
                        label = f"{tpl.name} score={best_score:.3f}"
                        draw_and_save_debug_color(frame_gray, best_xy, best_wh, dbg_path, label=label)

                        abs_x = off_left + best_xy[0]
                        abs_y = off_top + best_xy[1]
                        self._counter += 1

                        ev = ActionEvent(
                            priority=tpl.priority,
                            timestamp=t0,
                            counter=self._counter,
                            template_id=tpl.id,
                            template_name=tpl.name,
                            score=best_score,
                            abs_x=abs_x, abs_y=abs_y,
                            w=best_wh[0], h=best_wh[1],
                            debug_path=dbg_path,
                            shortcut=tpl.shortcut,
                            repeat=1,
                            block_seconds=tpl.block_seconds,  # NEW: pass per-template global block time
                        )
                        self.worker.enqueue(ev)
                        print(f"[HIT] {tpl.name} | score={best_score:.3f} | abs=({abs_x},{abs_y}) | saved={dbg_path}")

                # FPS throttle
                elapsed = time.time() - t0
                frame_interval = 1.0 / float(max(1, int(FPS_TARGET)))
                time.sleep(max(0.0, frame_interval - elapsed))
        except KeyboardInterrupt:
            print("\n[INFO] Stopping monitor...")


# =====================
# ----- MAIN -----------
# =====================

def main() -> int:
    os.makedirs(DEBUG_DIR, exist_ok=True)
    os.makedirs("templates", exist_ok=True)

    templates = build_templates(TEMPLATES)
    worker = EventWorker()
    worker.start()

    monitor = TemplateMonitor(templates, worker)
    monitor.run()

    worker.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
