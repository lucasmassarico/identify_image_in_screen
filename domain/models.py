from __future__ import annotations
from typing import Literal, List, Dict, Optional, Union
from pydantic import BaseModel, Field, ConfigDict
from datetime import timedelta

MatchMode = Literal["any", "all"]
MethodName = Literal["TM_CCOEFF_NORMED"]


class ROI(BaseModel):
    x: int
    y: int
    w: int
    h: int


class AntiSpam(BaseModel):
    max_per_minute: int = 10


class ProcessMatcher(BaseModel):
    exe_name_contains: Optional[str] = None
    window_title_regex: Optional[str] = None


class Template(BaseModel):
    id: str
    name: str
    image_path: str
    roi: ROI
    method: MethodName = "TM_CCOEFF_NORMED"
    threshold: float = 0.85
    multi_scale: bool = False
    scales: List[float] = Field(default_factory=lambda: [1.0])


class PostAction(BaseModel):
    type: Literal["post"] = "post"
    url: str
    headers: Dict[str, str] = Field(default_factory=dict)
    body: Dict[str, object] = Field(default_factory=dict)
    timeout_sec: float = 3.0
    retries: int = 0


class ShortcutAction(BaseModel):
    type: Literal["shortcut"] = "shortcut"
    combo: str  # e.g., "CTRL+SHIFT+1"
    repeat: int = 1


Action = Union[PostAction, ShortcutAction]


class Rule(BaseModel):
    id: str
    name: str
    enabled: bool = True
    match_mode: MatchMode = "any"
    fps_target: int = 8
    debounce_seconds: float = 2.0
    anti_spam: AntiSpam = Field(default_factory=AntiSpam)
    queue_priority: int = 10
    process_matcher: ProcessMatcher
    templates: List[Template]
    actions: List[Action]


class AppSettings(BaseModel):
    cpu_budget_percent: int = 50
    ram_budget_mb: int = 512
    log_level: Literal["DEBUG", "INFO", "WARN", "ERROR"] = "INFO"
    last_selected_process: Optional[str] = None
    last_selected_window_regex: Optional[str] = None


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    app: AppSettings = Field(default_factory=AppSettings)
    rules: List[Rule] = Field(default_factory=list)
