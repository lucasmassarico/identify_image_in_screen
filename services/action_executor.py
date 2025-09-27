from __future__ import annotations
import time
import json
import hashlib
import queue
import threading
import logging
from dataclasses import dataclass
from typing import Dict, Any, Optional
import requests

logger = logging.getLogger("win_cv_trigger.action_executor")

try:
    import keyboard  # type: ignore

    HAVE_KEYBOARD = True
except Exception:
    HAVE_KEYBOARD = False


@dataclass
class ActionEvent:
    timestamp: float
    rule_id: str
    template_name: str
    window_title: str
    match_score: float
    match_x: int
    match_y: int
    screenshot_sha1: str
    payload: Dict[str, Any]
    priority: int


def resolve_body(body: Dict[str, Any], mapping: Dict[str, Any]) -> Dict[str, Any]:
    def sub(v):
        if isinstance(v, str):
            for k, val in mapping.items():
                v = v.replace("${" + k + "}", str(val))
            return v
        if isinstance(v, dict):
            return {kk: sub(vv) for kk, vv in v.items()}
        if isinstance(v, list):
            return [sub(x) for x in v]
        return v

    return sub(body)  # type: ignore


class ActionExecutor:
    """
    Priority FIFO queue: ordered by timestamp; ties broken by higher priority.
    """

    def __init__(self) -> None:
        self._q: "queue.PriorityQueue[tuple]" = queue.PriorityQueue()
        self._stop = threading.Event()
        self._worker = threading.Thread(target=self._loop, name="ActionExecutor", daemon=True)
        self._counter = 0

    def start(self) -> None:
        self._worker.start()
        logger.info("ActionExecutor started")

    def stop(self) -> None:
        self._stop.set()
        try:
            self._q.put_nowait((0, 0, None))  # unblock
        except Exception:
            pass
        self._worker.join(timeout=2.0)
        logger.info("ActionExecutor stopped")

    def enqueue(self, ev: ActionEvent) -> None:
        # Priority: (timestamp asc, -priority desc, counter asc)
        self._counter += 1
        key = (ev.timestamp, -ev.priority, self._counter)
        self._q.put_nowait((key, ev))
        logger.info("Queued action | rule=%s tpl=%s score=%.3f", ev.rule_id, ev.template_name, ev.match_score)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                item = self._q.get(timeout=0.5)
            except queue.Empty:
                continue

            key, ev = item
            if ev is None:
                continue

            try:
                self._execute_event(ev)
            except Exception as e:
                logger.exception("Action execution error: %s", e)

    def _execute_event(self, ev: ActionEvent) -> None:
        mapping = {
            "timestamp": int(ev.timestamp),
            "rule_id": ev.rule_id,
            "template_name": ev.template_name,
            "window_title": ev.window_title,
            "match_score": ev.match_score,
            "match_x": ev.match_x,
            "match_y": ev.match_y,
            "screenshot_sha1": ev.screenshot_sha1,
        }
        actions: list = ev.payload.get("actions", [])
        if not actions:
            logger.warning("No actions in payload for rule=%s", ev.rule_id)
            return

        for a in actions:
            t = a.get("type")
            if t == "post":
                self._do_post(a, mapping)
            elif t == "shortcut":
                self._do_shortcut(a)
            else:
                logger.warning("Unknown action type: %s", t)

    def _do_post(self, a: Dict[str, Any], mapping: Dict[str, Any]) -> None:
        url = a["url"]
        headers = a.get("headers", {})
        body = a.get("body", {})
        timeout = float(a.get("timeout_sec", 3.0))
        retries = int(a.get("retries", 0))
        resolved = resolve_body(body, mapping)

        attempt = 0
        while True:
            try:
                r = requests.post(url, headers=headers, json=resolved, timeout=timeout)
                logger.info("POST %s -> %s", url, r.status_code)
                break
            except Exception as e:
                logger.warning("POST failed (%s), attempt %d", e, attempt)
                if attempt >= retries:
                    logger.error("POST giving up after %d retries", attempt)
                    break
                attempt += 1
                time.sleep(0.5)

    def _do_shortcut(self, a: Dict[str, Any]) -> None:
        combo = a.get("combo", "")
        repeat = int(a.get("repeat", 1))
        if HAVE_KEYBOARD:
            for _ in range(max(1, repeat)):
                keyboard.send(combo)
                time.sleep(0.03)
            logger.info("Shortcut sent: %s x%d", combo, repeat)
        else:
            logger.warning("keyboard module not available; shortcut skipped: %s", combo)
