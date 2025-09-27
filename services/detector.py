from __future__ import annotations
import time
import threading
import hashlib
import logging
from typing import Optional, Tuple
import numpy as np
import cv2

from domain.models import Rule, Template
from infra.capture.window_capture import grab_window_bgr, get_window_rect
from services.action_executor import ActionExecutor, ActionEvent

logger = logging.getLogger("win_cv_trigger.detector")


class DetectorStatus:
    def __init__(self) -> None:
        self.running: bool = False
        self.last_score: float = 0.0
        self.last_hit_ts: float = 0.0
        self.last_msg: str = "idle"


class Detector:
    """
    Simple per-rule detector loop with FPS throttling and per-rule debounce.
    """

    def __init__(self, executor: ActionExecutor) -> None:
        self._stop = threading.Event()
        self._thr: Optional[threading.Thread] = None
        self._rule: Optional[Rule] = None
        self._hwnd: Optional[int] = None
        self._executor = executor
        self.status = DetectorStatus()

    def start(self, rule: Rule, hwnd: int, window_title: str) -> None:
        if self._thr and self._thr.is_alive():
            self.stop()
        self._stop.clear()
        self._rule = rule
        self._hwnd = hwnd
        self._window_title = window_title
        self._thr = threading.Thread(target=self._loop, name=f"Detector:{rule.id}", daemon=True)
        self._thr.start()
        logger.info("Detector started for rule=%s", rule.id)

    def stop(self) -> None:
        self._stop.set()
        if self._thr:
            self._thr.join(timeout=2.0)
        self.status.running = False
        logger.info("Detector stopped")

    def _loop(self) -> None:
        assert self._rule and self._hwnd
        rule = self._rule
        hwnd = self._hwnd
        self.status.running = True
        fps = max(1, int(rule.fps_target))
        frame_interval = 1.0 / float(fps)
        debounce = float(rule.debounce_seconds)
        last_fire_ts = 0.0

        tpl_data = []
        for tpl in rule.templates:
            img = cv2.imread(tpl.image_path, cv2.IMREAD_COLOR)
            if img is None:
                logger.error("Template not found: %s", tpl.image_path)
                continue
            tpl_data.append((tpl, img))

        if not tpl_data:
            self.status.last_msg = "no templates loaded"
            self.status.running = False
            return

        while not self._stop.is_set():
            t0 = time.time()
            frame = grab_window_bgr(hwnd)
            if frame is None:
                self.status.last_msg = "capture failed"
                time.sleep(0.2)
                continue

            # Evaluate all templates
            hits = []
            best_any_score = -1.0
            best_any = None  # (tpl, score, match_x, match_y)

            for tpl, img in tpl_data:
                roi = tpl.roi
                x0, y0, x1, y1 = roi.x, roi.y, roi.x + roi.w, roi.y + roi.h
                x0 = max(0, min(x0, frame.shape[1]-1)); x1 = max(1, min(x1, frame.shape[1]))
                y0 = max(0, min(y0, frame.shape[0]-1)); y1 = max(1, min(y1, frame.shape[0]))
                roi_img = frame[y0:y1, x0:x1]

                best_score = -1.0
                best_loc = (0, 0)
                scales = tpl.scales if tpl.multi_scale else [1.0]
                for s in scales:
                    resized = img if s == 1.0 else cv2.resize(img, (0,0), fx=s, fy=s, interpolation=cv2.INTER_AREA)
                    if roi_img.shape[0] < resized.shape[0] or roi_img.shape[1] < resized.shape[1]:
                        continue
                    res = cv2.matchTemplate(roi_img, resized, cv2.TM_CCOEFF_NORMED)
                    _minVal, maxVal, _minLoc, maxLoc = cv2.minMaxLoc(res)
                    if maxVal > best_score:
                        best_score = maxVal
                        best_loc = maxLoc

                # Track global best (for UI feedback and ANY mode)
                if best_score > best_any_score:
                    best_any_score = best_score
                    best_any = (tpl, best_score, int(best_loc[0] + roi.x), int(best_loc[1] + roi.y))

                hits.append((tpl, best_score, int(best_loc[0] + roi.x), int(best_loc[1] + roi.y)))

            # For status (last_score shows best 'any' score)
            self.status.last_score = float(max(best_any_score, 0.0))

            # Decide fire
            should_fire = False
            chosen = None  # (tpl, score, x, y)

            if rule.match_mode == "any":
                # fire if any cross its own threshold
                for tpl, score, mx, my in hits:
                    if score >= tpl.threshold:
                        should_fire = True
                        chosen = (tpl, score, mx, my)
                        break
            else:  # "all"
                all_ok = all(score >= tpl.threshold for tpl, score, _, _ in hits)
                if all_ok:
                    should_fire = True
                    # choose the highest-scoring template to report in payload
                    chosen = max(hits, key=lambda h: h[1])

            if should_fire and chosen:
                now = time.time()
                if (now - last_fire_ts) >= debounce:
                    last_fire_ts = now
                    self.status.last_hit_ts = now
                    self.status.last_msg = f"hit {chosen[0].name} score={chosen[1]:.3f}"
                    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
                    sha1 = hashlib.sha1(buf.tobytes()).hexdigest() if ok else ""
                    event_payload = {"actions": [a.model_dump() for a in rule.actions]}
                    ev = ActionEvent(
                        timestamp=now,
                        rule_id=rule.id,
                        template_name=chosen[0].name,
                        window_title=self._window_title,
                        match_score=float(chosen[1]),
                        match_x=int(chosen[2]),
                        match_y=int(chosen[3]),
                        screenshot_sha1=sha1,
                        payload=event_payload,
                        priority=int(rule.queue_priority),
                    )
                    self._executor.enqueue(ev)
                else:
                    self.status.last_msg = "debounced"
            else:
                self.status.last_msg = "no match"

            elapsed = time.time() - t0
            frame_interval = 1.0 / float(max(1, int(rule.fps_target)))  # in case user changed fps on the fly later
            time.sleep(max(0.0, frame_interval - elapsed))
