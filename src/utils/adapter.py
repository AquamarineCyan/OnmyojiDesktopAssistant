import copy
import random
import time
from typing import ClassVar

import pyautogui
import pytweening
import win32api
import win32con

from .config import InteractionMode, config
from .coordinate import get_scale, to_actual, to_reference
from .event import event_thread, event_xuanshang
from .exception import GUIStopException
from .humanize import click_tracker, generate_bezier_trace, sample_hold_seconds
from .log import logger
from .point import Point
from .window import STANDARD_CLIENT_HEIGHT, window_manager

_back_click_point = Point(0, 0)  # 当前位置


def linear(n):
    """
    Returns ``n``, where ``n`` is the float argument between ``0.0`` and ``1.0``. This function is for the default
    linear tween for mouse moving functions.

    This function was copied from PyTweening module, so that it can be called even if PyTweening is not installed.
    """

    # We use this function instead of pytweening.linear for the default tween function just in case pytweening couldn't be imported.
    if not 0.0 <= n <= 1.0:
        raise ValueError("Argument must be between 0.0 and 1.0.")
    return n


class Mouse:
    """鼠标事件"""

    @classmethod
    def position(cls) -> Point:
        abs_x, abs_y = pyautogui.position()
        point = Point.from_screen(abs_x, abs_y)
        return Point(*to_reference(point.client_x, point.client_y))

    @staticmethod
    def random_tween():
        """补间移动，模拟真人运动轨迹"""
        tweens = [
            pytweening.easeInQuad,
            pytweening.easeOutQuad,
            pytweening.easeInOutQuad,
        ]
        return random.choice(tweens)

    @staticmethod
    def _mumu_backend() -> object | None:
        """当前窗口是 mumu 时返回缓存后端，否则 None（按窗口归属自动路由）。"""
        from .emulator import get_backend

        w = window_manager.current
        if w is None or getattr(w, "family", "pc") != "mumu":
            return None
        return get_backend(
            w.handle,
            w.instance_index,
            config.user.interaction_mode.backend.mumu_folder,
            config.user.interaction_mode.backend.ipc_dll_override,
        )

    # 鼠标后台点击事件参考 https://learn.microsoft.com/zh-cn/windows/win32/inputdev/mouse-input-notifications

    @staticmethod
    def _win_move(hwnd, lParam):
        # 没法发送原始输入(WM_INPUT)
        # win32api.SendMessage(hwnd, win32con.WM_NCHITTEST, 0, lParam) # NC前缀表示鼠标在屏幕的坐标
        # win32api.SendMessage(hwnd, win32con.WM_SETCURSOR, win32con.HTCLIENT, lParam) #未生效，不影响使用
        win32api.PostMessage(hwnd, win32con.WM_MOUSEMOVE, 0, lParam)

    @staticmethod
    def _use_humanize_trace() -> bool:
        h = getattr(config.user, "humanize", None)
        return bool(h and h.enabled and h.bezier_trajectory)

    @staticmethod
    def _win_left_click(hwnd, lParam, hold_s: float = 0.0, jitter_lparam: int | None = None):
        # 没法发送原始输入(WM_INPUT)
        # win32api.SendMessage(hwnd, win32con.WM_NCHITTEST, 0, lParam)
        # win32api.SendMessage(hwnd, win32con.WM_SETCURSOR, win32con.HTCLIENT, lParam) #未生效，不影响使用
        win32api.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lParam)
        if hold_s > 0:
            time.sleep(hold_s)
        up_lparam = jitter_lparam if jitter_lparam is not None else lParam
        if jitter_lparam is not None and jitter_lparam != lParam:
            win32api.PostMessage(hwnd, win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, up_lparam)
        win32api.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, up_lparam)
        win32api.SendMessage(hwnd, win32con.WM_CAPTURECHANGED, 0, 0)
        # win32api.SendMessage(hwnd, win32con.WM_NCHITTEST, 0, lParam)
        win32api.PostMessage(hwnd, win32con.WM_MOUSEMOVE, 0, up_lparam)

    @staticmethod
    def _win_scroll(hwnd, wheel_delta, lParam):
        win32api.PostMessage(hwnd, win32con.WM_MOUSEWHEEL, win32api.MAKELONG(0, wheel_delta), lParam)

    @classmethod
    def _move_front_humanized(cls, dst_x: int, dst_y: int) -> None:
        start_x, start_y = pyautogui.position()
        trace, hover_ms = generate_bezier_trace(start_x, start_y, dst_x, dst_y)
        for px, py, delay in trace:
            if bool(event_thread):
                raise GUIStopException
            pyautogui.moveTo(px, py, _pause=False)
            if delay > 0:
                time.sleep(delay)
        if hover_ms > 0:
            time.sleep(hover_ms / 1000.0)

    @classmethod
    def _deliver_backend_trace(cls, hwnd: int, start_point: Point, dst_point: Point) -> None:
        trace, hover_ms = generate_bezier_trace(
            start_point.client_x,
            start_point.client_y,
            dst_point.client_x,
            dst_point.client_y,
        )
        for px, py, delay in trace:
            if bool(event_thread):
                raise GUIStopException
            cls._win_move(hwnd, win32api.MAKELONG(px, py))
            if delay > 0:
                time.sleep(delay)
        if hover_ms > 0:
            time.sleep(hover_ms / 1000.0)

    @classmethod
    def _move_front(
        cls,
        dst_point: Point | None = None,
        x: float | None = None,
        y: float | None = None,
        xOffset: float | None = None,
        yOffset: float | None = None,
        duration: float = 0,
        tween=linear,
    ):
        try:
            if xOffset and yOffset:
                if cls._use_humanize_trace():
                    sx, sy = pyautogui.position()
                    cls._move_front_humanized(int(sx + xOffset), int(sy + yOffset))
                else:
                    pyautogui.move(xOffset, yOffset, duration, tween)
            else:
                if dst_point is None:
                    startx, starty = pyautogui.position()
                    x = int(x) if x else startx
                    y = int(y) if y else starty
                else:
                    x, y = dst_point.to_screen()
                if cls._use_humanize_trace():
                    cls._move_front_humanized(int(x), int(y))
                else:
                    pyautogui.moveTo(x, y, duration, tween)

        except pyautogui.FailSafeException:
            logger.error("鼠标移动失败，请检查是否点击了屏幕左上角，请重启后使用")
            return

    @classmethod
    def _move_backend(
        cls,
        dst_point: Point | None = None,
        x: float | None = None,
        y: float | None = None,
        xOffset: float | None = None,
        yOffset: float | None = None,
    ):
        global _back_click_point

        if cls._mumu_backend() is not None:
            if dst_point is not None:
                # mumu 的 move 不下发（IPC 无悬停），但必须同步锚点，否则后续
                # _drag_backend 从陈旧点起滑（tansuo.py"移动视角"即 move 后 drag）
                _back_click_point = dst_point
            logger.info("mumu backend: move 忽略（IPC 无悬停）")
            return

        # 使用客户区坐标作为目标位置
        if dst_point is None:
            if x is not None and y is not None:
                dst_point = Point(x, y)
            else:
                return

        hwnd = window_manager.get_current_handle()
        if hwnd is None:
            return
        current_point = _back_click_point

        if cls._use_humanize_trace():
            cls._deliver_backend_trace(hwnd, current_point, dst_point)
            _back_click_point = dst_point
            return

        # 计算移动的步数
        steps = int(
            max(abs(dst_point.client_x - current_point.client_x), abs(dst_point.client_y - current_point.client_y))
        )
        if steps == 0:
            logger.warning("steps is 0")
            steps = 1

        # 计算每一步的增量
        x_step = (dst_point.client_x - current_point.client_x) / steps
        y_step = (dst_point.client_y - current_point.client_y) / steps
        logger.info(f"steps:{steps}, x_step:{x_step}, y_step:{y_step}")

        temp_point = copy.copy(current_point)
        for _ in range(steps):
            temp_point.client_x += x_step
            temp_point.client_y += y_step
            lParam = win32api.MAKELONG(int(temp_point.client_x), int(temp_point.client_y))
            cls._win_move(hwnd, lParam)

        # 最后一步确保到达目标位置
        lParam = win32api.MAKELONG(int(dst_point.client_x), int(dst_point.client_y))
        cls._win_move(hwnd, lParam)

        _back_click_point = dst_point
        logger.info(f"update ({_back_click_point.client_x},{_back_click_point.client_y})")

    @classmethod
    def move(
        cls,
        point: Point | None = None,
        x: float | None = None,
        y: float | None = None,
        xOffset: float | None = None,
        yOffset: float | None = None,
        duration: float = 0,
        tween=linear,
    ):
        # 业务侧坐标是基准空间；xOffset/yOffset 是相对位移，不做换算
        if point is not None:
            point = Point(*to_actual(point.client_x, point.client_y))
        elif x is not None and y is not None:
            x, y = to_actual(x, y)
        if config.user.interaction_mode.mode == InteractionMode.BACKEND:
            cls._move_backend(point, x, y, xOffset, yOffset)
        else:
            cls._move_front(point, x, y, xOffset, yOffset, duration, tween)

    @classmethod
    def _click_front(cls, point: Point | None = None, duration: float = 0.5):
        if point is None:
            x, y = pyautogui.position()
            logger.info("click at current position")
        else:
            x, y = point.to_screen()
            logger.info(f"Point:({x},{y})")

        # cls.move(x=_x, y=_y, duration=duration, tween=random.choice(list_tween))
        # logger.info(f"click at ({x},{y})")
        # cls.send_mouse_event(0x6, x, y, 0)
        try:
            if cls._use_humanize_trace():
                cls._move_front_humanized(int(x), int(y))
                hold_s = sample_hold_seconds()
                pyautogui.mouseDown(x=int(x), y=int(y), _pause=False)
                time.sleep(hold_s)
                pyautogui.mouseUp(x=int(x), y=int(y), _pause=False)
            else:
                pyautogui.click(x, y, duration=duration, tween=cls.random_tween())
        except pyautogui.FailSafeException:
            logger.error(f"click error at ({x},{y})")
            logger.ui_error("安全错误，可能是您点击了屏幕左上角，请重启后使用")

    @classmethod
    def _click_backend(cls, point: Point | None = None):
        global _back_click_point

        if point is None:
            dst_point = _back_click_point
        else:
            dst_point = point

        backend = cls._mumu_backend()
        if backend is not None:
            backend.click(int(dst_point.client_x), int(dst_point.client_y))
            _back_click_point = dst_point
            return

        hwnd = window_manager.get_current_handle()
        if hwnd is None:
            return
        current_point = _back_click_point

        if cls._use_humanize_trace():
            cls._deliver_backend_trace(hwnd, current_point, dst_point)
            dx_j = random.randint(-1, 1)
            dy_j = random.randint(-1, 1)
            lParam = win32api.MAKELONG(int(dst_point.client_x), int(dst_point.client_y))
            jitter_lp = win32api.MAKELONG(
                max(0, int(dst_point.client_x) + dx_j),
                max(0, int(dst_point.client_y) + dy_j),
            )
            cls._win_left_click(hwnd, lParam, hold_s=sample_hold_seconds(60, 140), jitter_lparam=jitter_lp)
            _back_click_point = dst_point
            return

        # 计算移动的步数
        steps = int(
            max(
                abs(dst_point.client_x - current_point.client_x),
                abs(dst_point.client_y - current_point.client_y),
            )
        )
        if steps == 0:
            logger.info("steps is 0")
            steps = 1

        # 计算每一步的增量
        x_step = (dst_point.client_x - current_point.client_x) / steps
        y_step = (dst_point.client_y - current_point.client_y) / steps
        logger.info(f"steps:{steps}, x_step:{x_step}, y_step:{y_step}")

        temp_point = copy.copy(current_point)
        for _ in range(steps):
            temp_point.client_x += x_step
            temp_point.client_y += y_step
            lParam = win32api.MAKELONG(int(temp_point.client_x), int(temp_point.client_y))
            cls._win_move(hwnd, lParam)

        # 最后一步确保到达目标位置
        lParam = win32api.MAKELONG(int(dst_point.client_x), int(dst_point.client_y))
        cls._win_move(hwnd, lParam)

        # 模拟鼠标按下和释放
        cls._win_left_click(hwnd, lParam)

        _back_click_point = dst_point
        logger.info(f"update ({_back_click_point.client_x},{_back_click_point.client_y})")

    @classmethod
    def click(
        cls,
        point: Point | None = None,
        duration: float = 0.5,
        wait: float = 0,
    ) -> None:
        """点击

        参数:
            point (Point | None): 坐标
            duration (float): 持续时间
            wait (float): 前置等待时间
        """
        if bool(event_thread):
            raise GUIStopException

        # 延迟
        if wait:
            time.sleep(wait)

        if point is not None:
            if getattr(config.user, "humanize", None) and config.user.humanize.enabled:
                nx, ny = click_tracker.avoid_repeat(point.client_x, point.client_y)
                point = Point(nx, ny)
            # 业务侧坐标是基准空间 → 实际客户区
            point = Point(*to_actual(point.client_x, point.client_y))

        if config.user.interaction_mode.mode == InteractionMode.BACKEND:
            # logger.info(f"backend click {point.x},{point.y}")
            cls._click_backend(point)
        else:
            # logger.info(f"front click {point.x},{point.y}")
            cls._click_front(point, duration)

    @classmethod
    def _drag_front(cls, x_offset: int | None = None, y_offset: int | None = None, duration: float = 0.5):
        if cls._use_humanize_trace() and x_offset is not None and y_offset is not None:
            sx, sy = pyautogui.position()
            tx, ty = int(sx + x_offset), int(sy + y_offset)
            trace, hover_ms = generate_bezier_trace(sx, sy, tx, ty)
            pyautogui.mouseDown(x=sx, y=sy, _pause=False)
            time.sleep(sample_hold_seconds(35, 75))
            for px, py, delay in trace:
                if bool(event_thread):
                    pyautogui.mouseUp(_pause=False)
                    raise GUIStopException
                pyautogui.moveTo(px, py, _pause=False)
                if delay > 0:
                    time.sleep(delay)
            if hover_ms > 0:
                time.sleep(hover_ms / 1000.0)
            pyautogui.mouseUp(x=tx, y=ty, _pause=False)
            return
        pyautogui.dragRel(x_offset, y_offset, duration=duration, tween=cls.random_tween())

    @classmethod
    def _drag_backend(cls, x_offset: int | None = None, y_offset: int | None = None):
        global _back_click_point

        backend = cls._mumu_backend()
        if backend is not None:
            sx, sy = _back_click_point.client_x, _back_click_point.client_y
            backend.swipe(sx, sy, sx + x_offset, sy + y_offset)
            _back_click_point = Point(sx + x_offset, sy + y_offset)
            return

        hwnd = window_manager.get_current_handle()
        if hwnd is None:
            return
        temp_point = copy.copy(_back_click_point)
        # 计算移动的步数
        steps = max(abs(x_offset), abs(y_offset)) // 10
        if steps == 0:
            logger.info("steps is 0")
            steps = 1

        # 计算每一步的增量
        x_step = x_offset / steps
        y_step = y_offset / steps
        logger.info(f"steps:{steps}, x_step:{x_step}, y_step:{y_step}")

        lParam = win32api.MAKELONG(int(temp_point.client_x), int(temp_point.client_y))
        win32api.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lParam)

        for _ in range(steps):
            temp_point.client_x += x_step
            temp_point.client_y += y_step
            lParam = win32api.MAKELONG(int(temp_point.client_x), int(temp_point.client_y))
            win32api.PostMessage(hwnd, win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, lParam)
            time.sleep(0.01)  # 必要的等待时间，防止移动过快

        win32api.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, lParam)

        _back_click_point = temp_point
        logger.info(f"update ({_back_click_point.client_x},{_back_click_point.client_y})")

    @classmethod
    def drag(cls, x_offset: int | None = None, y_offset: int | None = None, duration: float = 0.5):
        """拖动，使用前需要先移动鼠标至当前位置

        参数:
            x_offset (int): 横轴拖动量
            y_offset (int): 纵轴拖动量
            duration (float): 持续时间
        """
        if x_offset is not None and y_offset is not None:
            # 业务侧拖动量是基准空间位移 → 实际客户区；get_scale 恒返回 float，
            # 必须收回 int，否则 _drag_backend 的 range(steps) 会抛 TypeError
            fx, fy = get_scale()
            x_offset, y_offset = int(x_offset * fx), int(y_offset * fy)
        if config.user.interaction_mode.mode == InteractionMode.BACKEND:
            cls._drag_backend(x_offset, y_offset)
        else:
            cls._drag_front(x_offset, y_offset, duration)

    @classmethod
    def _scroll_front(cls, distance: int):
        """前台滚轮：pyautogui 驱动"""
        pyautogui.scroll(distance)

    @classmethod
    def _scroll_mumu_backend(cls, backend, steps: int):
        """模拟器滚轮 → 纵向滑动（安卓无滚轮概念，IPC 只有触摸 down/up）

        每格 ≈ 显示区高度的 1/8：调用方（找章节等）是「滚一次 → 识别一次」的反馈循环，
        单次偏差由下一轮识别纠正，无需精确标定；IPC swipe 为带惯性的 fling，
        冲过头的场景（滚到列表尽头）也会被下一轮识别正确判定。

        与 drag 不同，这里不更新 _back_click_point：每次滚动都是自包含手势
        （起点自动入界），且该锚点同时是无参 click 的落点，不应被滚动改变。
        """
        sx = int(_back_click_point.client_x)
        sy = int(_back_click_point.client_y)
        cur = window_manager.current
        content_h = int(getattr(cur, "content_height", 0) or 0)
        if content_h <= 0:
            content_h = STANDARD_CLIENT_HEIGHT  # 尺寸未知时按基准估算
        dy = abs(int(steps)) * content_h // 8
        # 终点越界时把整段滑动重新入界（保持手势长度，方向语义不变）
        if steps < 0:  # 向下滚（看靠后的章节/条目）= 手指上滑
            start_y = max(sy, min(dy + 20, content_h - 20))
            end_y = start_y - dy
        else:  # 向上滚（看靠前的章节/条目）= 手指下滑
            start_y = min(sy, max(content_h - dy - 20, 20))
            end_y = start_y + dy
        backend.swipe(sx, start_y, sx, end_y)
        logger.info(f"模拟器滚轮转换为滑动：({sx},{start_y}) → ({sx},{end_y})，手势长度 {dy}px")

    @classmethod
    def _scroll_backend(cls, distance: int, steps: int) -> bool:
        """后台滚轮：windows事件；模拟器家族转换为纵向滑动（IPC 无滚轮）

        Args:
            distance (int): 滚轮距离（steps × WHEEL_DELTA），PC 分支使用
            steps (int): 滚动格数，正数向上，负数向下，模拟器分支使用

        Returns:
            bool: 是否真实执行（false=窗口无效等，不应打印「滚动N格」日志）
        """
        backend = cls._mumu_backend()
        if backend is not None:
            cls._scroll_mumu_backend(backend, steps)
            return True
        hwnd = window_manager.get_current_handle()
        if hwnd is None:
            return False
        temp_point = copy.copy(_back_click_point)
        lParam = win32api.MAKELONG(int(temp_point.client_x), int(temp_point.client_y))
        cls._win_scroll(hwnd, distance, lParam)
        return True

    @classmethod
    def micro_drift(cls) -> None:
        """低频无害微漂移：仅前台模式在当前窗口内小幅晃动鼠标，不点击"""
        if config.user.interaction_mode.mode != InteractionMode.FRONTEND:
            return
        cur = window_manager.current
        if cur is None:
            return
        try:
            sx, sy = pyautogui.position()
            pt = Point.from_screen(sx, sy)
            cw = getattr(cur, "client_width", 0) or 0
            ch = getattr(cur, "client_height", 0) or 0
            if cw <= 40 or ch <= 40:
                return
            if not (20 <= pt.client_x <= cw - 20 and 20 <= pt.client_y <= ch - 20):
                return
            tx = max(20, min(cw - 20, pt.client_x + random.randint(-18, 18)))
            ty = max(20, min(ch - 20, pt.client_y + random.randint(-14, 14)))
            screen_tx, screen_ty = Point(tx, ty).to_screen()
            cls._move_front_humanized(screen_tx, screen_ty)
        except Exception:
            pass

    @classmethod
    def scroll(cls, steps: int) -> None:
        """滚动鼠标滚轮

        Args:
            steps (int): 滚动格数，正数向上，负数向下
        """
        distance = int(steps * win32con.WHEEL_DELTA)
        if config.user.interaction_mode.mode == InteractionMode.BACKEND:
            executed = cls._scroll_backend(distance, steps)
        else:
            cls._scroll_front(distance)
            executed = True
        # 仅在真实执行后打印，避免模拟器通道空操作时日志与实际不符
        if executed:
            logger.info(f"向{'上' if steps > 0 else '下'}滚动{abs(steps)}格")


class KeyBoard:
    """键盘事件"""

    _KEY_MAPPING: ClassVar[dict[str, int]] = {
        "enter": win32con.VK_RETURN,
        "esc": win32con.VK_ESCAPE,
    }

    @classmethod
    def _front_operation(cls, key: str) -> None:
        pyautogui.press(key)

    @classmethod
    def _backend_operation(cls, key: str) -> None:
        if Mouse._mumu_backend() is not None:
            logger.ui_warn("模拟器后台暂不支持键盘输入（范围外）")
            return

        vk_code = cls._KEY_MAPPING.get(key.lower())
        if not vk_code:
            raise ValueError(f"Unsupported key: {key}")

        hwnd = window_manager.get_current_handle()
        if hwnd is None:
            return
        win32api.PostMessage(hwnd, win32con.WM_KEYDOWN, vk_code, 0)
        win32api.PostMessage(hwnd, win32con.WM_KEYUP, vk_code, 1)

    @classmethod
    def _dispatch(cls, key: str) -> None:
        """按交互模式分发按键"""
        if config.user.interaction_mode.mode == InteractionMode.BACKEND:
            cls._backend_operation(key)
        else:
            cls._front_operation(key)

    @classmethod
    def send(cls, key: str, delay: float = 0) -> None:
        """发送按键事件"""
        if delay:
            time.sleep(delay)

        event_xuanshang.wait()
        logger.info(f"Sending key: {key.upper()}")
        cls._dispatch(key)

    @classmethod
    def enter(cls, delay: float = 0) -> None:
        """发送回车键

        注意：模拟器里回车无法确认弹窗（游戏不响应），确认请改用 `BasePackage.confirm()`。
        """
        if Mouse._mumu_backend() is not None:
            logger.ui_warn("模拟器下回车无法确认弹窗，请改用 BasePackage.confirm()")
        cls.send("enter", delay)

    @classmethod
    def esc(cls, delay: float = 0) -> None:
        """发送「返回」键

        模拟器改用鼠标后退侧键（XBUTTON1）——模拟器后端不转发键盘输入，
        但鼠标后退侧键会被识别为安卓返回，效果等价 esc；桌面版行为不变。
        """
        if delay:
            time.sleep(delay)

        event_xuanshang.wait()
        backend = Mouse._mumu_backend()
        if backend is not None:
            logger.info("Sending back button: mouse XBUTTON1")
            backend.press_back()
            return
        logger.info("Sending key: ESC (back)")
        cls._dispatch("esc")
