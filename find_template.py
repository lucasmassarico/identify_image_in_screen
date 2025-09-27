#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Simple template-on-screen finder for Windows (works on multi-monitor too).
- Captures a screenshot (primary or all monitors) with MSS
- Runs cv2.matchTemplate (TM_CCOEFF_NORMED) at one or many scales
- Prints best match location/score and optionally saves a debug image

Usage:
  python find_template.py --template path/to/tpl.png
  python find_template.py --template tpl.png --threshold 0.92 --scales 0.9,1.0,1.1 --all-monitors --save debug.jpg
"""

from __future__ import annotations
import argparse
import sys
from typing import Tuple, Optional, List

import cv2
import numpy as np
import mss


def grab_screenshot(all_monitors: bool = False, monitor_index: int = 1) -> tuple[np.ndarray, Tuple[int, int]]:
    """
    Capture screen using MSS.
    Returns:
      - bgr image as np.ndarray (H, W, 3)
      - (left, top) absolute offset of the capture region
    Notes:
      * monitors[0] is the "virtual" full area spanning all displays
      * monitors[1] is the primary monitor, 2..N others
    """
    with mss.mss() as sct:
        mon = sct.monitors[0] if all_monitors else sct.monitors[monitor_index]
        shot = sct.grab(mon)  # BGRA
        bgr = cv2.cvtColor(np.array(shot), cv2.COLOR_BGRA2BGR)
        return bgr, (mon["left"], mon["top"])


def load_template_bgr(path: str) -> np.ndarray:
    """
    Load template as BGR; if image has alpha, ignore it.
    """
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise FileNotFoundError(f"Template not found: {path}")
    if img.ndim == 3 and img.shape[2] == 4:
        # Convert BGRA -> BGR (discard alpha)
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    elif img.ndim == 2:
        # Grayscale -> BGR
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


def parse_scales(s: str) -> List[float]:
    out: List[float] = []
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            v = float(part)
            if 0.2 <= v <= 5.0:
                out.append(v)
        except ValueError:
            pass
    return out or [1.0]


def find_template_on_image(
        screen_bgr: np.ndarray,
        tpl_bgr: np.ndarray,
        threshold: float = 0.9,
        scales: Optional[List[float]] = None,
) -> tuple[float, Tuple[int, int], Tuple[int, int]]:
    """
    Find best match of template on screen using TM_CCOEFF_NORMED.
    Returns:
      (best_score, (best_x, best_y), (tpl_w, tpl_h))
    Raises:
      RuntimeError if template never fits the screen at provided scales.
    """
    if scales is None:
        scales = [1.0]

    H, W = screen_bgr.shape[:2]
    best_score = -1.0
    best_xy = (0, 0)
    best_wh = (tpl_bgr.shape[1], tpl_bgr.shape[0])
    any_fit = False

    for s in scales:
        if s == 1.0:
            tpl = tpl_bgr
        else:
            tpl = cv2.resize(tpl_bgr, (0, 0), fx=s, fy=s, interpolation=cv2.INTER_AREA)

        th, tw = tpl.shape[:2]
        if th > H or tw > W:
            # template bigger than screen at this scale: skip
            continue

        any_fit = True
        res = cv2.matchTemplate(screen_bgr, tpl, cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)

        if max_val > best_score:
            best_score = float(max_val)
            best_xy = (int(max_loc[0]), int(max_loc[1]))
            best_wh = (int(tw), int(th))

    if not any_fit:
        raise RuntimeError("Template never fits the screen at provided scales.")

    return best_score, best_xy, best_wh


def draw_and_save_debug(
        screen_bgr: np.ndarray,
        xy: Tuple[int, int],
        wh: Tuple[int, int],
        out_path: str,
        label: str = "",
) -> None:
    x, y = xy
    w, h = wh
    dbg = screen_bgr.copy()
    cv2.rectangle(dbg, (x, y), (x + w, y + h), (0, 255, 0), 2)
    if label:
        cv2.putText(dbg, label, (x, max(0, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)
    cv2.imwrite(out_path, dbg)


def main() -> int:
    ap = argparse.ArgumentParser(description="Find template on screen using OpenCV matchTemplate.")
    ap.add_argument("--template", required=True, help="Path to template image (PNG/JPG).")
    ap.add_argument("--threshold", type=float, default=0.90, help="Score threshold (0..1). Default: 0.90")
    ap.add_argument("--scales", type=str, default="1.0", help="Comma-separated scales, e.g. '0.9,1.0,1.1'")
    ap.add_argument("--all-monitors", action="store_true", help="Search on all monitors (virtual desktop).")
    ap.add_argument("--monitor", type=int, default=1, help="Monitor index if not using --all-monitors (1=primary).")
    ap.add_argument("--save", type=str, default="", help="Optional path to save debug image with rectangle.")
    args = ap.parse_args()

    try:
        screen_bgr, (off_left, off_top) = grab_screenshot(all_monitors=args.all_monitors, monitor_index=args.monitor)
        tpl_bgr = load_template_bgr(args.template)
        scales = parse_scales(args.scales)

        score, (x, y), (w, h) = find_template_on_image(screen_bgr, tpl_bgr, threshold=args.threshold, scales=scales)
        abs_x = off_left + x
        abs_y = off_top + y

        print(f"[INFO] Best score: {score:.4f}")
        if score >= args.threshold:
            print(f"[HIT] top-left (screen coords): x={abs_x}, y={abs_y}, w={w}, h={h}")
            if args.save:
                draw_and_save_debug(
                    screen_bgr, (x, y), (w, h), args.save,
                    label=f"score={score:.3f}"
                )
                print(f"[INFO] Debug image saved to: {args.save}")
            return 0
        else:
            print("[MISS] No match above threshold.")
            if args.save:
                # Still save rectangle of best guess (thin red) to help tuning
                dbg = screen_bgr.copy()
                cv2.rectangle(dbg, (x, y), (x + w, y + h), (0, 0, 255), 1)
                cv2.imwrite(args.save, dbg)
                print(f"[INFO] Debug image (best guess) saved to: {args.save}")
            return 1

    except Exception as e:
        print(f"[ERROR] {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
