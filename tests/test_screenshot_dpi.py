from unittest.mock import patch

import numpy as np

from src.utils import screenshot as ss


def test_normalize_printwindow_dpi_fixes_shrunk_frame():
    # 模拟 150% DPI 缩放：1136x640 画布中有效内容位于左上 757x427，右下为黑边
    canvas = np.zeros((640, 1136, 3), dtype=np.uint8)
    canvas[:427, :757] = 180

    fixed, did_fix = ss.normalize_printwindow_dpi(canvas, 1.5)
    assert did_fix is True
    assert fixed.shape == (640, 1136, 3)
    # 放大回全画布后右下角也应为有效亮色内容
    assert float(fixed[580:, 1000:].mean()) > 150.0


def test_normalize_printwindow_dpi_skips_full_content_frame():
    # 正常无黑边画面绝不应被误裁
    canvas = np.full((640, 1136, 3), 120, dtype=np.uint8)

    fixed, did_fix = ss.normalize_printwindow_dpi(canvas, 1.5)
    assert did_fix is False
    assert fixed is canvas


def test_normalize_printwindow_dpi_skips_when_scale_is_one():
    canvas = np.zeros((640, 1136, 3), dtype=np.uint8)
    canvas[:427, :757] = 180

    fixed, did_fix = ss.normalize_printwindow_dpi(canvas, 1.0)
    assert did_fix is False
    assert fixed is canvas


def test_get_window_dpi_scale_unaware_and_aware():
    with patch.object(ss, "windll") as mock_windll:
        mock_windll.user32.GetWindowDpiAwarenessContext.return_value = 123
        mock_windll.user32.GetAwarenessFromDpiAwarenessContext.return_value = 0  # UNAWARE
        mock_windll.user32.GetDpiForSystem.return_value = 144  # 150%
        assert ss.get_window_dpi_scale(999) == 1.5

        mock_windll.user32.GetAwarenessFromDpiAwarenessContext.return_value = 2  # PER_MONITOR_AWARE
        assert ss.get_window_dpi_scale(999) == 1.0

        assert ss.get_window_dpi_scale(0) == 1.0
