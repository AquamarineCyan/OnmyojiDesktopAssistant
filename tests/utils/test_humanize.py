import math
import time

import pytest

from src.utils.config import HumanizeConfig
from src.utils.emulator.mumu_input import build_trace
from src.utils.event import event_thread
from src.utils.exception import GUIStopException
from src.utils.humanize import (
    ClickHistoryTracker,
    HumanizeScheduler,
    generate_bezier_trace,
    human_delay,
    inset_rect,
    jitter_interval_ms,
    sample_hold_seconds,
)


def test_generate_bezier_trace_short_and_long():
    # 短距离退化为单步直达
    short_trace, short_hover = generate_bezier_trace(100, 100, 104, 103)
    assert short_trace[-1][0] == 104
    assert short_trace[-1][1] == 103
    assert 10 <= short_hover <= 28

    # 长距离生成多点微弧，末点精确命中目标
    long_trace, long_hover = generate_bezier_trace(100, 200, 700, 500)
    assert len(long_trace) >= 4
    assert long_trace[-1][0] == 700
    assert long_trace[-1][1] == 500
    assert 15 <= long_hover <= 55
    assert all(delay >= 0 for _, _, delay in long_trace)


def test_inset_rect_protects_small_and_normal_boxes():
    # 正常框内缩 12%
    x1, y1, x2, y2 = inset_rect(100, 100, 200, 200, 0.12)
    assert math.isclose(x1, 112.0)
    assert math.isclose(y1, 112.0)
    assert math.isclose(x2, 188.0)
    assert math.isclose(y2, 188.0)

    # 极小框不做破坏性内缩
    sx1, sy1, sx2, sy2 = inset_rect(10, 10, 15, 15, 0.2)
    assert (sx1, sy1, sx2, sy2) == (10, 10, 15, 15)


def test_click_history_tracker_avoids_repeat():
    tracker = ClickHistoryTracker(min_distance=4.0)
    bounds = (100.0, 100.0, 160.0, 160.0)

    p1 = tracker.avoid_repeat(130, 130, bounds=bounds)
    assert p1 == (130, 130)

    # 连续同点应被推开且仍在 bounds 内
    p2 = tracker.avoid_repeat(130, 130, bounds=bounds)
    assert math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= 4.0
    assert 100 <= p2[0] <= 160
    assert 100 <= p2[1] <= 160


def test_timing_helpers_within_bounds():
    for _ in range(20):
        h = sample_hold_seconds(55, 125)
        assert 0.055 <= h <= 0.125
        d = human_delay(0.5, 1.5)
        assert 0.5 <= d <= 1.5
        iv = jitter_interval_ms(100, ratio=0.2)
        assert 0.08 <= iv <= 0.12


def test_humanize_scheduler_whitelist_and_zoushen(monkeypatch):
    scheduler = HumanizeScheduler()
    cfg = HumanizeConfig(
        enabled=True,
        zoushen_enabled=True,
        zoushen_trigger_min=10,
        zoushen_trigger_max=10,
        zoushen_duration_min=1,
        zoushen_duration_max=1,
        auto_rest_enabled=False,
    )

    # 白名单场景不调度走神
    scheduler.tick("baiguiyexing", cfg)
    assert scheduler._next_zoushen_at is None

    # 非白名单场景完成调度，并在到期后触发中断式走神
    sleeps = []
    monkeypatch.setattr("src.utils.humanize.interruptible_sleep", lambda s: sleeps.append(s))

    scheduler.tick("yuhun", cfg)
    assert scheduler._next_zoushen_at is not None

    # 强制过期触发
    scheduler._next_zoushen_at = time.monotonic() - 1.0
    scheduler.tick("yuhun", cfg)
    assert sleeps == [1]


def test_humanize_scheduler_interruptible_stop():
    scheduler = HumanizeScheduler()
    cfg = HumanizeConfig(
        enabled=True,
        zoushen_enabled=True,
        zoushen_duration_min=5,
        zoushen_duration_max=5,
        auto_rest_enabled=False,
    )
    scheduler._next_zoushen_at = time.monotonic() - 1.0
    event_thread.set()
    try:
        with pytest.raises(GUIStopException):
            scheduler.tick("yuhun", cfg)
    finally:
        event_thread.clear()


def test_mumu_build_trace_endpoints():
    pts = build_trace(120, 240, 480, 360)
    assert pts[0] == (120, 240)
    assert pts[-1] == (480, 360)
    assert len(pts) >= 4
