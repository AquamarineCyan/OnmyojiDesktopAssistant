"""拟人化与防风控模块

提供：
1. Fitts 定律变速 + 二次贝塞尔微弧 + 长距过冲回拉轨迹生成（前台/PC后台/模拟器共用）
2. 停顿与按压保持时长采样（三角分布）
3. 识别框四边内缩保护与连续点击防同点偏移
4. 定时随机走神（zoushen）与长时自动休息（auto_rest）调度（带白名单与可中断分片等待）
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable

from .event import event_thread
from .exception import GUIStopException
from .log import logger

# 默认不触发走神/长时休息的高时效场景（resource_path 名称）
DEFAULT_IDLE_WHITELIST: frozenset[str] = frozenset(
    {
        "baiguiyexing",  # 百鬼夜行：实时投豆
        "douji",  # 斗技：实时选人/倒计时
        "daoguantupo",  # 道馆突破：限时挑战
    }
)


def compute_move_params(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> tuple[int, int, int, int, int]:
    """根据起止坐标计算 Fitts 变速与二次贝塞尔微弧参数。

    Returns:
        (move_ms, curve_x, curve_y, overshoot_px, hover_ms)
    """
    dx = x2 - x1
    dy = y2 - y1
    dist = math.hypot(dx, dy)

    if dist < 12.0:
        return 0, 0, 0, 0, random.randint(10, 28)

    speed_jitter = random.uniform(0.85, 1.15)
    move_ms = round((70.0 + 11.0 * math.sqrt(dist)) * speed_jitter)
    move_ms = max(85, min(420, move_ms))

    sign = 1.0 if random.random() < 0.5 else -1.0
    arc_ratio = sign * random.uniform(0.04, 0.15)
    curve_x = round(max(-110.0, min(110.0, -dy * arc_ratio)))
    curve_y = round(max(-110.0, min(110.0, dx * arc_ratio)))

    overshoot_px = 0
    if dist > 260.0 and random.random() < 0.25:
        overshoot_px = random.randint(5, 12)

    hover_ms = round(random.triangular(15, 55, 30))
    return move_ms, curve_x, curve_y, overshoot_px, hover_ms


def generate_bezier_trace(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    step_ms: float = 10.0,
) -> tuple[list[tuple[int, int, float]], int]:
    """生成带变速平滑、微弧与过冲回拉的采样轨迹。

    Args:
        x1, y1: 起点坐标
        x2, y2: 终点坐标
        step_ms: 单步期望间隔（毫秒）

    Returns:
        (trace, hover_ms)
        trace 为 [(x, y, step_delay_seconds), ...]
        hover_ms 为到达终点后的自然停顿毫秒数
    """
    move_ms, curve_x, curve_y, overshoot_px, hover_ms = compute_move_params(x1, y1, x2, y2)
    ix2, iy2 = round(x2), round(y2)

    if move_ms <= 0:
        return [(ix2, iy2, 0.0)], hover_ms

    steps = max(4, min(60, round(move_ms / max(4.0, step_ms))))
    base_delay = (move_ms / 1000.0) / steps

    ctrl_x = (x1 + x2) * 0.5 + curve_x
    ctrl_y = (y1 + y2) * 0.5 + curve_y

    dx = x2 - x1
    dy = y2 - y1
    dist = math.hypot(dx, dy)

    trace: list[tuple[int, int, float]] = []
    for i in range(1, steps + 1):
        u = i / steps
        t = u * u * (3.0 - 2.0 * u)  # Smoothstep
        omt = 1.0 - t

        bx = omt * omt * x1 + 2.0 * omt * t * ctrl_x + t * t * x2
        by = omt * omt * y1 + 2.0 * omt * t * ctrl_y + t * t * y2

        if overshoot_px > 0 and dist > 1.0:
            bump = math.sin(math.pi * u) * u * u * overshoot_px
            bx += (dx / dist) * bump
            by += (dy / dist) * bump

        # 末点精确落在目标点
        if i == steps:
            px, py = ix2, iy2
        else:
            px, py = round(bx), round(by)

        # 每步间隔附带轻微抖动
        delay = base_delay * random.uniform(0.8, 1.2)
        trace.append((px, py, delay))

    return trace, hover_ms


def sample_hold_seconds(min_ms: int = 55, max_ms: int = 125) -> float:
    """按三角分布采样鼠标按下保持时长（秒）"""
    mode = min_ms + (max_ms - min_ms) * 0.4
    return random.triangular(min_ms, max_ms, mode) / 1000.0


def human_delay(minimum: float, maximum: float) -> float:
    """三角分布自然等待时间（秒）"""
    if maximum <= minimum:
        return max(0.0, float(minimum))
    mode = minimum + (maximum - minimum) * 0.38
    return round(random.triangular(minimum, maximum, mode), 3)


def jitter_interval_ms(base_ms: int, ratio: float = 0.2) -> float:
    """给固定轮询间隔加入对称随机抖动，返回秒数"""
    base = max(10, int(base_ms))
    low = max(10.0, base * (1.0 - ratio))
    high = base * (1.0 + ratio)
    return random.triangular(low, high, base) / 1000.0


def inset_rect(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    inset_ratio: float = 0.12,
) -> tuple[float, float, float, float]:
    """对识别矩形四边内缩，避开按钮边缘误触"""
    w = x2 - x1
    h = y2 - y1
    if w <= 6 or h <= 6 or inset_ratio <= 0:
        return x1, y1, x2, y2

    ratio = min(0.35, max(0.0, float(inset_ratio)))
    dx = min(w * ratio, max(0.0, (w - 4.0) / 2.0))
    dy = min(h * ratio, max(0.0, (h - 4.0) / 2.0))
    return x1 + dx, y1 + dy, x2 - dx, y2 - dy


class ClickHistoryTracker:
    """记录最近点击坐标，防止连续点击同一按钮时命中完全相同的像素"""

    def __init__(self, min_distance: float = 4.0) -> None:
        self.min_distance = min_distance
        self._last_point: tuple[int, int] | None = None

    def avoid_repeat(
        self,
        x: int,
        y: int,
        bounds: tuple[float, float, float, float] | None = None,
    ) -> tuple[int, int]:
        """若与上次落点过近，在允许范围内偏移或重采样"""
        if self._last_point is None:
            self._last_point = (x, y)
            return x, y

        lx, ly = self._last_point
        if math.hypot(x - lx, y - ly) >= self.min_distance:
            self._last_point = (x, y)
            return x, y

        if bounds is not None:
            bx1, by1, bx2, by2 = bounds
            bw = bx2 - bx1
            bh = by2 - by1
            if bw >= self.min_distance * 2 or bh >= self.min_distance * 2:
                for _ in range(5):
                    nx = round(random.triangular(bx1, bx2, (bx1 + bx2) / 2))
                    ny = round(random.triangular(by1, by2, (by1 + by2) / 2))
                    if math.hypot(nx - lx, ny - ly) >= self.min_distance:
                        self._last_point = (nx, ny)
                        return nx, ny

        # 小区域兜底：随机推开 3~6 px
        angle = random.uniform(0, 2 * math.pi)
        dist = random.uniform(self.min_distance, self.min_distance + 3.0)
        nx = round(x + math.cos(angle) * dist)
        ny = round(y + math.sin(angle) * dist)
        if bounds is not None:
            bx1, by1, bx2, by2 = bounds
            nx = max(math.floor(bx1), min(math.ceil(bx2), nx))
            ny = max(math.floor(by1), min(math.ceil(by2), ny))
        self._last_point = (nx, ny)
        return nx, ny

    def reset(self) -> None:
        self._last_point = None


click_tracker = ClickHistoryTracker()


def interruptible_sleep(seconds: float, chunk: float = 0.25) -> None:
    """可被 event_thread 立即打断的分片等待"""
    end_time = time.monotonic() + max(0.0, seconds)
    while True:
        if bool(event_thread):
            raise GUIStopException
        remaining = end_time - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(chunk, remaining))


class HumanizeScheduler:
    """管理运行期「定时随机走神」与「长时自动休息」"""

    def __init__(self) -> None:
        self._next_zoushen_at: float | None = None
        self._next_rest_at: float | None = None
        self._last_drift_at: float = 0.0

    def reset_session(self) -> None:
        """每次启动新任务时重置调度时间戳"""
        self._next_zoushen_at = None
        self._next_rest_at = None
        self._last_drift_at = time.monotonic()

    @staticmethod
    def is_whitelisted(scene_key: str) -> bool:
        return (scene_key or "").strip().lower() in DEFAULT_IDLE_WHITELIST

    def _schedule_zoushen(self, min_s: int, max_s: int) -> None:
        lo = max(10, min(min_s, max_s))
        hi = max(lo, max(min_s, max_s))
        self._next_zoushen_at = time.monotonic() + random.randint(lo, hi)

    def _schedule_rest(self, min_m: int, max_m: int) -> None:
        lo = max(5, min(min_m, max_m)) * 60
        hi = max(lo, max(min_m, max_m) * 60)
        self._next_rest_at = time.monotonic() + random.randint(lo, hi)

    def tick(
        self,
        scene_key: str,
        humanize_cfg: object,
        drift_callback: Callable[[], None] | None = None,
    ) -> None:
        """在主循环空闲轮询点调用，按需触发走神、长时休息或低频微漂移"""
        if not getattr(humanize_cfg, "enabled", True):
            return

        if self.is_whitelisted(scene_key):
            return

        now = time.monotonic()

        # 1. 长时自动休息（优先级高于短走神）
        if getattr(humanize_cfg, "auto_rest_enabled", False):
            w_min = getattr(humanize_cfg, "auto_rest_work_min", 45)
            w_max = getattr(humanize_cfg, "auto_rest_work_max", 60)
            if self._next_rest_at is None:
                self._schedule_rest(w_min, w_max)
            elif now >= self._next_rest_at:
                d_min = max(10, getattr(humanize_cfg, "auto_rest_duration_min", 120))
                d_max = max(d_min, getattr(humanize_cfg, "auto_rest_duration_max", 240))
                rest_s = random.randint(d_min, d_max)
                logger.ui_hint(f"长时防风控休息：暂停 {rest_s} 秒")
                interruptible_sleep(rest_s)
                logger.ui_hint("休息结束，恢复运行")
                self._schedule_rest(w_min, w_max)
                # 刚大休完，顺延下一次短走神
                if getattr(humanize_cfg, "zoushen_enabled", False):
                    self._schedule_zoushen(
                        getattr(humanize_cfg, "zoushen_trigger_min", 120),
                        getattr(humanize_cfg, "zoushen_trigger_max", 300),
                    )
                return

        # 2. 定时随机走神
        if getattr(humanize_cfg, "zoushen_enabled", False):
            t_min = getattr(humanize_cfg, "zoushen_trigger_min", 120)
            t_max = getattr(humanize_cfg, "zoushen_trigger_max", 300)
            if self._next_zoushen_at is None:
                self._schedule_zoushen(t_min, t_max)
            elif now >= self._next_zoushen_at:
                d_min = max(1, getattr(humanize_cfg, "zoushen_duration_min", 5))
                d_max = max(d_min, getattr(humanize_cfg, "zoushen_duration_max", 18))
                pause_s = random.randint(d_min, d_max)
                logger.ui_hint(f"随机走神中：暂停 {pause_s} 秒")
                interruptible_sleep(pause_s)
                logger.ui("走神结束，继续任务")
                self._schedule_zoushen(t_min, t_max)
                return

        # 3. 低频无害微漂移（不点击，仅模拟极低频晃动）
        if drift_callback is not None and (now - self._last_drift_at) >= 18.0 and random.random() < 0.03:
            self._last_drift_at = now
            try:
                drift_callback()
            except Exception:
                pass


humanize_scheduler = HumanizeScheduler()
