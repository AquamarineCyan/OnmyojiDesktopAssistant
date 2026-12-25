import os
from typing import ClassVar

from PySide6.QtCore import Property, QAbstractAnimation, QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    CardWidget,
    ColorDialog,
    ComboBox,
    ExpandGroupSettingCard,
    FluentIcon,
    HyperlinkCard,
    HyperlinkLabel,
    IconWidget,
    IndicatorPosition,
    LineEdit,
    PasswordLineEdit,
    PushButton,
    PushSettingCard,
    QColor,
    ScrollArea,
    SettingCard,
    SubtitleLabel,
    SwitchButton,
)

from ..utils.application import (
    APP_NAME,
    HELP_DOC_LINK,
    HOME_PAGE_LINK,
    QQ_GROUP_LINK,
    VERSION,
    Connect,
)
from ..utils.config import (
    DEFAULT_LOG_COLORS,
    InteractionMode,
    LogColorLevel,
    UpdateDownload,
    config,
    default_config,
)
from ..utils.decorator import run_in_thread
from ..utils.emulator.mumu_handle import is_valid_mumu_folder
from ..utils.gpu_info import get_cuda_device_list
from ..utils.log import logger
from ..utils.signals import signal_manager
from ..utils.theme import apply_theme
from ..utils.update import MirrorChyanError, get_cdk_remaining_days, update_manager
from .game_function_selector_widget import GameFunctionSelectorWidget
from .mumu_emulator_widget import MumuEmulatorMessageBox
from .number_spin_box import CustomCompactSpinBox
from .ui_utils import open_log_folder


class AppCard(CardWidget):
    def __init__(self, icon, title, content, parent=None):
        super().__init__(parent)
        self.iconWidget = IconWidget(icon)
        self.titleLabel = BodyLabel(title, self)
        self.contentLabel = CaptionLabel(content, self)

        self.hBoxLayout = QHBoxLayout(self)
        self.vBoxLayout = QVBoxLayout()

        self.setFixedHeight(73)
        self.iconWidget.setFixedSize(16, 16)
        self.contentLabel.setTextColor("#606060", "#d2d2d2")

        self.hBoxLayout.setContentsMargins(20, 11, 11, 11)
        self.hBoxLayout.setSpacing(15)
        self.hBoxLayout.addWidget(self.iconWidget)

        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.addWidget(self.titleLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.addWidget(self.contentLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.setAlignment(Qt.AlignVCenter)
        self.hBoxLayout.addLayout(self.vBoxLayout)

        self.hBoxLayout.addStretch(1)


class SettingLanguageCard(AppCard):
    """设置项-游戏服务器"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.LANGUAGE,
            "游戏服务器",
            "重启后生效",
            parent,
        )

        self.combobox = ComboBox()
        self.combobox.addItems(default_config.game_language)
        self.combobox.setFixedWidth(120)
        self.combobox.currentIndexChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.combobox)

    def _config_update(self):
        text = self.combobox.currentText()
        if text != config.user.game_language:
            config.update("game_language", text)


class SettingXuanshangfengyinCard(AppCard):
    """设置项-悬赏封印"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.GAME,
            "悬赏封印",
            "长时间运行时可切换至忽略状态",
            parent,
        )

        self.combobox = ComboBox()
        self.combobox.addItems(default_config.xuanshangfengyin)
        self.combobox.setFixedWidth(120)
        self.combobox.currentIndexChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.combobox)

    def _config_update(self):
        text = self.combobox.currentText()
        if text != config.user.xuanshangfengyin:
            config.update("xuanshangfengyin", text)


class SettingGpuIdCard(AppCard):
    """设置项-使用GPU加速推理"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.ROBOT,
            "使用GPU加速推理",
            "使用GPU推理能够以极低的GPU占用显著降低CPU的负担，仅限NVIDIA显卡",
            parent,
        )

        self._gpu_supported = config.is_gpu
        self.combobox = ComboBox()
        if self._gpu_supported:
            self._device_names = get_cuda_device_list()
        else:
            self._device_names = []
        if self._device_names:
            for name in self._device_names:
                self.combobox.addItem(name)
        else:
            self.combobox.addItem("当前版本不支持GPU加速" if not self._gpu_supported else "未检测到可用N卡")
            self.combobox.setDisabled(True)
        self._sync_from_config()
        self.combobox.currentIndexChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.combobox)

    def _sync_from_config(self):
        """将当前配置的 gpu_id 同步到下拉框"""
        gpu_id = config.user.gpu_id
        self.combobox.setCurrentIndex(gpu_id if 0 <= gpu_id < self.combobox.count() else 0)

    def _config_update(self):
        gpu_id = self.combobox.currentIndex()
        if gpu_id != config.user.gpu_id:
            config.update("gpu_id", gpu_id)


class SettingThemeCard(AppCard):
    """设置项-界面主题"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.BRUSH,
            "界面主题",
            "切换界面的深浅色显示，跟随系统时随 Windows 深浅色自动切换",
            parent,
        )

        self.combobox = ComboBox()
        self.combobox.addItems(default_config.theme)
        self.combobox.setFixedWidth(120)
        # 连接信号前设好初始值，避免构造期间触发一次多余的主题应用
        self.combobox.setCurrentText(config.user.theme)
        self.combobox.currentIndexChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.combobox)

    def _config_update(self):
        text = self.combobox.currentText()
        if text != config.user.theme:
            config.update("theme", text)
            apply_theme(text)


class SettingRememberLastChoiceCard(AppCard):
    """设置项-记住上次选择的功能"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.APPLICATION,
            "记住上次选择的功能",
            "每次启动软件后自动选择上次选择的功能",
            parent,
        )

        self.switch = SwitchButton(indicatorPos=IndicatorPosition.RIGHT)  # 文本在左侧
        self.switch.setOnText("启用")
        self.switch.setOffText("禁用")
        self.switch.setChecked(default_config.remember_last_choice)
        self.switch.checkedChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.switch)

    def _config_update(self):
        choice = self.switch.isChecked()
        if choice != config.user.remember_last_choice:
            config.update("remember_last_choice", choice)


class SettingShortcutStartStopCard(AppCard):
    """设置项-快捷键"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.APPLICATION,
            "快捷键",
            "启动/停止快捷键",
            parent,
        )

        self.combobox = ComboBox()
        self.combobox.addItems(default_config.shortcut_start_stop)
        self.combobox.setFixedWidth(120)
        self.combobox.currentIndexChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.combobox)

    def _config_update(self):
        text = self.combobox.currentText()
        if text != config.user.shortcut_start_stop:
            config.update("shortcut_start_stop", text)


class ColorSettingRow(QWidget):
    """颜色设置项卡片"""

    _DIALOG_TRANSLATIONS: ClassVar[dict[str, str]] = {
        "yesButton": "确定",
        "cancelButton": "取消",
        "editLabel": "编辑颜色",
        "redLabel": "红",
        "greenLabel": "绿",
        "blueLabel": "蓝",
        "opacityLabel": "不透明度",
    }

    def __init__(self, config_key: str, dialog_title: str, parent=None):
        super().__init__(parent)
        self._config_key = config_key
        self._dialog_title = dialog_title

        self.preview = self._create_color_preview(self._read_color())
        self.open_button = PushButton("选择颜色")
        self.open_button.clicked.connect(self._open_color_dialog)
        self.reset_button = PushButton("重置")
        self.reset_button.clicked.connect(self._reset_color)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.preview, 0, Qt.AlignVCenter)
        layout.addWidget(self.open_button)
        layout.addWidget(self.reset_button)

    def _read_color(self) -> str:
        """按点分路径读取当前配置颜色"""
        value = config.user
        for key in self._config_key.split("."):
            value = getattr(value, key)
        return value

    def _open_color_dialog(self):
        w = self._localize_dialog(
            ColorDialog(
                QColor(self._read_color()),
                self._dialog_title,
                self.window(),
                enableAlpha=False,
            )
        )
        if w.exec():
            color = w.color.name()
            config.update(self._config_key, color)
            self._update_preview_color(color)

    @staticmethod
    def _localize_dialog(w: ColorDialog) -> ColorDialog:
        """强制将颜色选择框内的英文界面文本替换为中文"""
        for attr, text in ColorSettingRow._DIALOG_TRANSLATIONS.items():
            getattr(w, attr).setText(text)
        return w

    @staticmethod
    def _color_preview_style(color: str) -> str:
        """颜色预览块样式"""
        return f"background-color: {color};border: 1px solid rgba(0, 0, 0, 0.25);border-radius: 4px;"

    @classmethod
    def _create_color_preview(cls, color: str) -> QLabel:
        """创建颜色预览块"""
        preview = QLabel()
        preview.setFixedSize(36, 24)
        preview.setStyleSheet(cls._color_preview_style(color))
        return preview

    def _update_preview_color(self, color: str):
        """更新颜色预览块颜色"""
        self.preview.setStyleSheet(self._color_preview_style(color))

    def set_color(self, color: str):
        """写入指定颜色并同步配置与预览"""
        config.update(self._config_key, color)
        self._update_preview_color(color)

    def _reset_color(self):
        """将当前行日志颜色重置为默认值"""
        self.set_color(DEFAULT_LOG_COLORS[LogColorLevel(self._config_key.rsplit(".", 1)[-1])])


class CustomExpandGroupSettingCard(ExpandGroupSettingCard):
    """展开/折叠时直接动画卡片高度，避免基类逐帧滚动内容带来的画面抖动。

    基类靠动画滚动条的值间接改变高度，折叠时滚动区在每帧“滚动 + 缩小视口”，
    内容会被反复重绘/裁切，看起来抽搐；这里改为固定显示内容顶部、只动画高度。
    时长随内容高度伸缩（上限 450ms），在顺滑度与响应速度之间取平衡。"""

    _DURATION_MAX_MS = 450
    """展开/折叠动画时长上限（毫秒）"""

    def __init__(self, icon, title, content=None, parent=None):
        super().__init__(icon, title, content, parent)
        # 断开基类基于滚动条的动画，改用自己的高度动画
        self.expandAni.valueChanged.disconnect(self._onExpandValueChanged)
        self.heightAni = QPropertyAnimation(self, b"cardHeight", self)
        self.heightAni.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.heightAni.finished.connect(self._release_page_freeze)
        # 动画期间冻结外层滚动页高度，避免逐帧整页重排/重绘
        self._frozen_scroll: QAbstractScrollArea | None = None
        self._frozen_content: QWidget | None = None
        self._frozen_resizable = True
        self._frozen_constraints: tuple[int, int, int, int] | None = None

    def _get_card_height(self) -> int:
        return self.height()

    def _set_card_height(self, height: int):
        self.setFixedHeight(height)

    cardHeight = Property(int, _get_card_height, _set_card_height)

    def _find_page_scroll_area(self) -> QAbstractScrollArea | None:
        """向上查找承载设置页的滚动区（自身是卡片内部的滚动区，不算）"""
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, QAbstractScrollArea):
                content = parent.widget()
                if content is not None and parent.widgetResizable():
                    return parent
            parent = parent.parentWidget()
        return None

    def _freeze_page_freeze(self, content_height: int, expanding: bool) -> None:
        """动画期间固定外层页面高度，避免滚动区逐帧跟随 sizeHint 触发整页重绘"""
        scroll = self._find_page_scroll_area()
        if scroll is None:
            return
        content = scroll.widget()
        if content is None:
            return

        self._frozen_scroll = scroll
        self._frozen_content = content
        self._frozen_resizable = scroll.widgetResizable()
        self._frozen_constraints = (
            content.minimumWidth(),
            content.maximumWidth(),
            content.minimumHeight(),
            content.maximumHeight(),
        )

        current_height = content.height()
        # 折叠时保持展开高度，让下方内容在固定页面内上移；展开时先补足所需高度
        target_height = current_height + content_height if expanding else current_height
        scroll.setWidgetResizable(False)
        content.setFixedSize(scroll.viewport().width(), max(current_height, target_height))

    def _release_page_freeze(self) -> None:
        """动画结束后恢复外部滚动页的自动尺寸调整"""
        scroll = self._frozen_scroll
        content = self._frozen_content
        constraints = self._frozen_constraints
        self._frozen_scroll = None
        self._frozen_content = None
        self._frozen_constraints = None
        if scroll is None or content is None:
            return

        if constraints is not None:
            min_width, max_width, min_height, max_height = constraints
            content.setMinimumSize(min_width, min_height)
            content.setMaximumSize(max_width, max_height)
        scroll.setWidgetResizable(self._frozen_resizable)
        content.resize(scroll.viewport().width(), content.sizeHint().height())

    def setExpand(self, isExpand: bool):
        if isExpand == self.isExpand:
            return

        content_height = self.viewLayout.sizeHint().height()
        # 上一次动画未结束时先停掉动画、恢复页面，再按本次方向重新冻结
        self.heightAni.stop()
        if self._frozen_scroll is not None:
            self._release_page_freeze()
        self._freeze_page_freeze(content_height, isExpand)

        self._adjustViewSize()
        self.isExpand = isExpand
        self.setProperty("isExpand", isExpand)
        self.setStyle(QApplication.style())
        self.verticalScrollBar().setValue(0)

        self.heightAni.setStartValue(self.height())
        self.heightAni.setEndValue(self.card.height() + content_height if isExpand else self.card.height())
        self.heightAni.setDuration(max(300, min(self._DURATION_MAX_MS, content_height * 2)))
        self.heightAni.start()
        self.card.expandButton.setExpand(isExpand)


class SettingLoggerColorCard(CustomExpandGroupSettingCard):
    """设置项-日志颜色"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.PALETTE,
            "日志颜色",
            "自定义普通、提示、警告、错误日志在界面显示的颜色",
            parent,
        )

        self._color_rows = {}
        for config_key, title in (
            ("log_color.info", "普通信息"),
            ("log_color.hint", "提示信息"),
            ("log_color.warn", "警告信息"),
            ("log_color.error", "错误信息"),
        ):
            row = ColorSettingRow(config_key, f"选择{title}的颜色")
            self._color_rows[config_key] = row
            self.addGroup(QIcon(), title, "", row)

        self.reset_button = PushButton("重置")
        self.reset_button.clicked.connect(self.reset_colors)
        self.card.addWidget(self.reset_button)

    def reset_colors(self):
        """重置所有日志颜色为默认值"""
        for config_key, row in self._color_rows.items():
            row.set_color(DEFAULT_LOG_COLORS[LogColorLevel(config_key.rsplit(".", 1)[-1])])


class SettingWinToastCard(AppCard):
    """设置项-系统通知"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.RINGER,
            "系统通知",
            "使用Windows系统通知推送关键事件",
            parent,
        )

        self.switch = SwitchButton(indicatorPos=IndicatorPosition.RIGHT)  # 文本在左侧
        self.switch.setOnText("启用")
        self.switch.setOffText("禁用")
        self.switch.setChecked(default_config.win_toast)
        self.switch.checkedChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.switch)

    def _config_update(self):
        status = self.switch.isChecked()
        if status != config.user.win_toast:
            config.update("win_toast", status)


class SettingDebugPreviewCard(AppCard):
    """设置项-显示图像匹配框"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.DEVELOPER_TOOLS,
            "显示图像匹配框",
            "图像匹配命中时在预览窗口中显示截图与匹配框，仅用于开发者调试",
            parent,
        )

        self.switch = SwitchButton(indicatorPos=IndicatorPosition.RIGHT)
        self.switch.setOnText("启用")
        self.switch.setOffText("禁用")
        self.switch.setChecked(config.user.debug_preview)
        self.switch.checkedChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.switch)

    def _config_update(self):
        status = self.switch.isChecked()
        if status != config.user.debug_preview:
            config.update("debug_preview", status)


class SettingLogFolderCard(AppCard):
    """设置项-日志文件夹"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.FOLDER,
            "日志文件夹",
            "打开日志文件夹，反馈问题时请附上日志",
            parent,
        )

        self.open_button = PushButton("打开日志文件夹")
        self.open_button.clicked.connect(open_log_folder)

        self.hBoxLayout.addWidget(self.open_button)


class SettingBattleThemeCard(AppCard):
    """设置项-战斗主题识别"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.APPLICATION,
            "战斗主题识别Beta",
            "识别特殊战斗主题的胜利/失败画面（登云问翠、茸茨跃动等），开启此功能会延长识别时间",
            parent,
        )

        self.switch = SwitchButton(indicatorPos=IndicatorPosition.RIGHT)
        self.switch.setOnText("启用")
        self.switch.setOffText("禁用")
        self.switch.setChecked(config.user.battle_theme_recognition)
        self.switch.checkedChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.switch)

    def _config_update(self):
        status = self.switch.isChecked()
        if status != config.user.battle_theme_recognition:
            config.update("battle_theme_recognition", status)


class SettingPackageMiWenReminderCard(AppCard):
    """设置项-秘闻提醒"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.CALENDAR,
            "秘闻提醒",
            "启用后完成10层秘闻会自动更新；本周未完成时启动软件会提示",
            parent,
        )

        self.switch = SwitchButton(indicatorPos=IndicatorPosition.RIGHT)
        self.switch.setOnText("启用")
        self.switch.setOffText("禁用")
        self.switch.setChecked(config.user.package_miwen_reminder)
        self.switch.checkedChanged.connect(self._config_update)

        self.reset_button = PushButton("重置")
        self.reset_button.clicked.connect(self._reset_completed_date)

        self.hBoxLayout.addWidget(self.reset_button)
        self.hBoxLayout.addWidget(self.switch)

    def _config_update(self):
        status = self.switch.isChecked()
        if status == config.user.package_miwen_reminder:
            return

        config.update("package_miwen_reminder", status)
        if not status:
            # 关闭功能时清空记录的日期，避免残留状态影响再次启用
            self._clear_completed_date()

    def _clear_completed_date(self):
        """把完成日期恢复为默认值；已是默认值时跳过写盘"""
        default = default_config.package_miwen_completed_date
        if config.user.package_miwen_completed_date == default:
            logger.info("秘闻完成日期已是默认值，跳过写入")
            return
        config.update("package_miwen_completed_date", default)

    def _reset_completed_date(self):
        """重置完成日期，使本周未完成的提醒重新生效"""
        self._clear_completed_date()
        signal_manager.main.info_bar_requested.emit("秘闻提醒", "已重置本周完成记录", "success", 5)


class SettingScreenshotIntervalCard(AppCard):
    """设置项-截图时间间隔"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.SPEED_HIGH,
            "截图时间间隔（毫秒）",
            "任务运行中两次截图之间的间隔，调大可降低 CPU 占用。范围10-1000毫秒，默认100毫秒",
            parent,
        )

        self.spinbox = CustomCompactSpinBox()
        self.spinbox.setRange(10, 1000)
        self.spinbox.setValue(config.user.screenshot_interval)
        self.spinbox.valueChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.spinbox)

    def _config_update(self, value: int):
        """只允许10-1000的整数"""
        interval = min(max(int(value), 10), 1000)
        if interval != config.user.screenshot_interval:
            config.update("screenshot_interval", interval)


class SettingHumanizeCard(CustomExpandGroupSettingCard):
    """设置项-拟人化与防风控"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.FINGERPRINT,
            "拟人化与防风控",
            "前台/后台贝塞尔轨迹、按压停顿、定时随机走神与长时自动休息",
            parent,
        )

        cfg = config.user.humanize

        self.enabled_switch = SwitchButton()
        self.enabled_switch.setOnText("")
        self.enabled_switch.setOffText("")
        self.enabled_switch.setChecked(cfg.enabled)
        self.enabled_switch.checkedChanged.connect(lambda v: config.update("humanize.enabled", bool(v)))

        self.bezier_switch = SwitchButton()
        self.bezier_switch.setOnText("")
        self.bezier_switch.setOffText("")
        self.bezier_switch.setChecked(cfg.bezier_trajectory)
        self.bezier_switch.checkedChanged.connect(lambda v: config.update("humanize.bezier_trajectory", bool(v)))

        self.zoushen_switch = SwitchButton()
        self.zoushen_switch.setOnText("")
        self.zoushen_switch.setOffText("")
        self.zoushen_switch.setChecked(cfg.zoushen_enabled)
        self.zoushen_switch.checkedChanged.connect(lambda v: config.update("humanize.zoushen_enabled", bool(v)))

        self.zoushen_trigger_min = CustomCompactSpinBox()
        self.zoushen_trigger_min.setRange(15, 3600)
        self.zoushen_trigger_min.setValue(cfg.zoushen_trigger_min)
        self.zoushen_trigger_min.valueChanged.connect(
            lambda v: config.update("humanize.zoushen_trigger_min", int(v))
        )

        self.zoushen_trigger_max = CustomCompactSpinBox()
        self.zoushen_trigger_max.setRange(15, 3600)
        self.zoushen_trigger_max.setValue(cfg.zoushen_trigger_max)
        self.zoushen_trigger_max.valueChanged.connect(
            lambda v: config.update("humanize.zoushen_trigger_max", int(v))
        )

        zoushen_trigger_widget = QWidget()
        zoushen_trigger_layout = QHBoxLayout(zoushen_trigger_widget)
        zoushen_trigger_layout.setContentsMargins(0, 0, 0, 0)
        zoushen_trigger_layout.addWidget(self.zoushen_trigger_min)
        zoushen_trigger_layout.addWidget(BodyLabel("~"))
        zoushen_trigger_layout.addWidget(self.zoushen_trigger_max)

        self.zoushen_dur_min = CustomCompactSpinBox()
        self.zoushen_dur_min.setRange(1, 300)
        self.zoushen_dur_min.setValue(cfg.zoushen_duration_min)
        self.zoushen_dur_min.valueChanged.connect(lambda v: config.update("humanize.zoushen_duration_min", int(v)))

        self.zoushen_dur_max = CustomCompactSpinBox()
        self.zoushen_dur_max.setRange(1, 300)
        self.zoushen_dur_max.setValue(cfg.zoushen_duration_max)
        self.zoushen_dur_max.valueChanged.connect(lambda v: config.update("humanize.zoushen_duration_max", int(v)))

        zoushen_dur_widget = QWidget()
        zoushen_dur_layout = QHBoxLayout(zoushen_dur_widget)
        zoushen_dur_layout.setContentsMargins(0, 0, 0, 0)
        zoushen_dur_layout.addWidget(self.zoushen_dur_min)
        zoushen_dur_layout.addWidget(BodyLabel("~"))
        zoushen_dur_layout.addWidget(self.zoushen_dur_max)

        self.auto_rest_switch = SwitchButton()
        self.auto_rest_switch.setOnText("")
        self.auto_rest_switch.setOffText("")
        self.auto_rest_switch.setChecked(cfg.auto_rest_enabled)
        self.auto_rest_switch.checkedChanged.connect(lambda v: config.update("humanize.auto_rest_enabled", bool(v)))

        self.rest_work_min = CustomCompactSpinBox()
        self.rest_work_min.setRange(10, 240)
        self.rest_work_min.setValue(cfg.auto_rest_work_min)
        self.rest_work_min.valueChanged.connect(lambda v: config.update("humanize.auto_rest_work_min", int(v)))

        self.rest_work_max = CustomCompactSpinBox()
        self.rest_work_max.setRange(10, 240)
        self.rest_work_max.setValue(cfg.auto_rest_work_max)
        self.rest_work_max.valueChanged.connect(lambda v: config.update("humanize.auto_rest_work_max", int(v)))

        rest_work_widget = QWidget()
        rest_work_layout = QHBoxLayout(rest_work_widget)
        rest_work_layout.setContentsMargins(0, 0, 0, 0)
        rest_work_layout.addWidget(self.rest_work_min)
        rest_work_layout.addWidget(BodyLabel("~"))
        rest_work_layout.addWidget(self.rest_work_max)

        self.viewLayout.setContentsMargins(0, 0, 0, 0)
        self.viewLayout.setSpacing(0)
        self.addGroup(
            FluentIcon.FINGERPRINT,
            "启用拟人化总开关",
            "关闭后恢复原始极速点击与固定间隔",
            self.enabled_switch,
        )
        self.addGroup(
            FluentIcon.MOVE,
            "拟人鼠标轨迹与按压停顿",
            "Fitts 变速 + 贝塞尔微弧 + 过冲回拉 + 按压保持（前台/PC后台均生效）",
            self.bezier_switch,
        )
        self.addGroup(
            FluentIcon.PAUSE,
            "定时随机走神",
            "定期随机暂停数秒（百鬼/斗技/道馆自动跳过）",
            self.zoushen_switch,
        )
        self.addGroup(
            FluentIcon.HISTORY,
            "走神触发间隔（秒）",
            "在此区间内随机抽取下次走神时间",
            zoushen_trigger_widget,
        )
        self.addGroup(
            FluentIcon.IOT,
            "走神暂停时长（秒）",
            "每次走神随机暂停的秒数区间",
            zoushen_dur_widget,
        )
        self.addGroup(
            FluentIcon.CAFE,
            "长时自动休息",
            "连续挂机较久后自动暂停数分钟（默认 2~4 分钟）",
            self.auto_rest_switch,
        )
        self.addGroup(
            FluentIcon.CALENDAR,
            "自动休息周期（分钟）",
            "连续运行达到该区间后触发一次长休息",
            rest_work_widget,
        )


class SettingRememberForceZoomCard(AppCard):
    """设置项-强制缩放不再提醒"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.APPLICATION,
            "强制缩放不再提醒",
            "勾选后不再弹出强制缩放提示，并按上次的选择自动处理",
            parent,
        )

        self.switch = SwitchButton(indicatorPos=IndicatorPosition.RIGHT)
        self.switch.setOnText("启用")
        self.switch.setOffText("禁用")
        self.switch.setChecked(config.user.remember_force_zoom_choice)
        self.switch.checkedChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.switch)

    def _config_update(self):
        status = self.switch.isChecked()
        if status != config.user.remember_force_zoom_choice:
            config.update("remember_force_zoom_choice", status)


class SettingForceZoomAcceptedCard(AppCard):
    """设置项-强制缩放方式（启用“不再提醒”后按此选择自动处理）"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.ZOOM,
            "强制缩放方式",
            "启用“强制缩放不再提醒”后，按此选择自动处理",
            parent,
        )

        self.combobox = ComboBox()
        self.combobox.addItems(["接受缩放", "拒绝缩放"])
        self.combobox.setCurrentIndex(0 if config.user.force_zoom_accepted else 1)
        self.combobox.setFixedWidth(120)
        self.combobox.currentIndexChanged.connect(self._config_update)

        self.hBoxLayout.addWidget(self.combobox)

    def _config_update(self):
        accepted = self.combobox.currentIndex() == 0
        if accepted != config.user.force_zoom_accepted:
            config.update("force_zoom_accepted", accepted)


class SettingInteractionModeCard(CustomExpandGroupSettingCard):
    """设置项-交互模式"""

    _MUMU_SUPPORT_CONTENT = "关闭后与旧版行为一致：仅识别桌面版客户端，不探测模拟器"

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.APPLICATION,
            "交互模式",
            "",
            parent,
        )

        self.mode_combobox = ComboBox()
        self.mode_combobox.addItems(default_config.interaction_mode["mode"])
        self.mode_combobox.setFixedWidth(120)
        self.mode_combobox.currentIndexChanged.connect(self._config_update)

        self.frontend_force_window_switch = SwitchButton()
        self.frontend_force_window_switch.setOnText("")
        self.frontend_force_window_switch.setOffText("")
        self.frontend_force_window_switch.setChecked(default_config.interaction_mode["frontend"]["force_window"][0])
        self.frontend_force_window_switch.checkedChanged.connect(self._config_update_frontend_force_window)

        self.backend_prevent_sleep_switch = SwitchButton()
        self.backend_prevent_sleep_switch.setOnText("")
        self.backend_prevent_sleep_switch.setOffText("")
        self.backend_prevent_sleep_switch.setChecked(default_config.interaction_mode["backend"]["prevent_sleep"][0])
        self.backend_prevent_sleep_switch.checkedChanged.connect(self._config_update_backend_prevent_sleep)

        self.backend_screenshot_combobox = ComboBox()
        self.backend_screenshot_combobox.addItems(default_config.interaction_mode["backend"]["screenshot_method"])
        self.backend_screenshot_combobox.currentIndexChanged.connect(self._config_update_backend_screenshot_method)

        self.backend_enable_mumu_switch = SwitchButton()
        self.backend_enable_mumu_switch.setOnText("")
        self.backend_enable_mumu_switch.setOffText("")
        self.backend_enable_mumu_switch.setChecked(config.user.interaction_mode.backend.enable_mumu)
        self.backend_enable_mumu_switch.checkedChanged.connect(self._config_update_backend_enable_mumu)

        self.viewLayout.setContentsMargins(0, 0, 0, 0)
        self.viewLayout.setSpacing(0)

        self.addGroup(
            FluentIcon.APPLICATION,
            "交互模式",
            "切换到后台模式，如遇黑边请调整阴阳师的DPI属性",
            self.mode_combobox,
        )
        self.addGroup(FluentIcon.APPLICATION, "前台运行时前置游戏窗口", "", self.frontend_force_window_switch)
        self.addGroup(FluentIcon.APPLICATION, "后台运行时禁止系统休眠", "", self.backend_prevent_sleep_switch)
        self.addGroup(
            FluentIcon.APPLICATION,
            "后台截图模式",
            "切换后可在窗口管理处预览是否能够正常截图显示",
            self.backend_screenshot_combobox,
        )

        self.mumu_support_group = self.addGroup(
            FluentIcon.APPLICATION,
            "启用 MuMu 模拟器支持",
            self._MUMU_SUPPORT_CONTENT,
            self.backend_enable_mumu_switch,
        )

        self.backend_mumu_folder_edit = LineEdit()
        self.backend_mumu_folder_edit.setPlaceholderText("留空自动探测，或手动填写")
        self.backend_mumu_folder_edit.setText(config.user.interaction_mode.backend.mumu_folder)
        self.backend_mumu_folder_edit.editingFinished.connect(self._config_update_backend_mumu_folder)

        self.backend_browse_button = PushButton("选择目录")
        self.backend_browse_button.clicked.connect(self._browse_mumu_folder_clicked)

        self.backend_detect_button = PushButton("自动探测")
        self.backend_detect_button.clicked.connect(self._detect_mumu_folder_clicked)

        # 两行排布（路径独占一行、按钮另起一行）：单行时本行最小宽度超出设置页
        # 默认窗口宽度，按钮会被滚动区裁掉；输入框不固定宽度，随卡片宽度自适应。
        self.backend_mumu_box = QWidget()
        mumu_layout = QVBoxLayout(self.backend_mumu_box)
        mumu_layout.setContentsMargins(0, 0, 0, 0)
        mumu_layout.setSpacing(8)
        mumu_layout.addWidget(self.backend_mumu_folder_edit)

        mumu_buttons_layout = QHBoxLayout()
        mumu_buttons_layout.setContentsMargins(0, 0, 0, 0)
        mumu_buttons_layout.setSpacing(8)
        mumu_buttons_layout.addWidget(self.backend_browse_button)
        mumu_buttons_layout.addWidget(self.backend_detect_button)
        mumu_buttons_layout.addStretch(1)
        mumu_layout.addLayout(mumu_buttons_layout)

        self.backend_mumu_folder_group = self.addGroup(
            FluentIcon.APPLICATION,
            "MuMu 安装目录",
            "可手动修改；选择目录或自动探测（优先用进程 exe 反推）",
            self.backend_mumu_box,
        )
        # 两行内容高于 GroupWidget 默认最小高度（60）：把最小值抬到实际高度，
        # 否则展开视图按 60 分配高度会把第二行按钮压扁/裁掉。
        self.backend_mumu_folder_group.setMinimumHeight(max(60, self.backend_mumu_folder_group.sizeHint().height()))

        self._sync_mumu_folder_group_visible()

        self.setExpand(True)

        text = self.mode_combobox.currentText()
        disabled = text == InteractionMode.FRONTEND
        self.frontend_force_window_switch.setDisabled(not disabled)
        self._set_backend_controls_disabled(disabled)

    def _set_backend_controls_disabled(self, disabled: bool) -> None:
        """前台模式下后台控件整体禁用（MuMu 目录行与其它后台项保持一致）。"""
        self.backend_prevent_sleep_switch.setDisabled(disabled)
        self.backend_screenshot_combobox.setDisabled(disabled)
        self.backend_enable_mumu_switch.setDisabled(disabled)
        self.backend_mumu_folder_edit.setDisabled(disabled)
        self.backend_browse_button.setDisabled(disabled)
        self.backend_detect_button.setDisabled(disabled)
        # 前台模式下 MuMu 开关不可用，描述行同步提示原因，切回后台时恢复
        self.mumu_support_group.setContent(
            "需将交互模式切换为「后台」后才可开启" if disabled else self._MUMU_SUPPORT_CONTENT
        )

    def _config_update(self):
        text = self.mode_combobox.currentText()
        disabled = text == InteractionMode.FRONTEND
        self.frontend_force_window_switch.setDisabled(not disabled)
        self._set_backend_controls_disabled(disabled)
        if text != config.user.interaction_mode.mode:
            config.update("interaction_mode.mode", text)

    def _config_update_frontend_force_window(self):
        status = self.frontend_force_window_switch.isChecked()
        if status != config.user.interaction_mode.frontend.force_window:
            config.update("interaction_mode.frontend.force_window", status)

    def _config_update_backend_prevent_sleep(self):
        status = self.backend_prevent_sleep_switch.isChecked()
        if status != config.user.interaction_mode.backend.prevent_sleep:
            config.update("interaction_mode.backend.prevent_sleep", status)

    def _config_update_backend_screenshot_method(self):
        text = self.backend_screenshot_combobox.currentText()
        if text != config.user.interaction_mode.backend.screenshot_method:
            config.update("interaction_mode.backend.screenshot_method", text)

    def _config_update_backend_mumu_folder(self):
        text = self.backend_mumu_folder_edit.text().strip()
        if text != config.user.interaction_mode.backend.mumu_folder:
            config.update("interaction_mode.backend.mumu_folder", text)
        if text and not is_valid_mumu_folder(text):
            logger.ui_warn(f"MuMu 安装目录无效（未找到 {text}\\nx_main\\mumu-cli.exe），已保留该值")

    def _config_update_backend_enable_mumu(self, checked: bool):
        if checked:
            # 开启前先弹窗，未确认则回退开关、不写入配置
            if not MumuEmulatorMessageBox(self.window()).exec():
                logger.info("用户取消 MuMu 模拟器提示，未启用 MuMu 模拟器支持")
                self.backend_enable_mumu_switch.blockSignals(True)
                self.backend_enable_mumu_switch.setChecked(False)
                self.backend_enable_mumu_switch.blockSignals(False)
                self._sync_mumu_folder_group_visible()
                return
            logger.info("用户确认 MuMu 模拟器提示，开启 MuMu 模拟器支持")
        if checked != config.user.interaction_mode.backend.enable_mumu:
            config.update("interaction_mode.backend.enable_mumu", checked)
        self._sync_mumu_folder_group_visible()

    def _sync_mumu_folder_group_visible(self):
        """安装目录行随“启用 MuMu 模拟器支持”开关显隐。

        关闭时整组移出卡片（分隔线与卡片高度一并收拢），开启时原样加回末尾；
        已填写的路径保留不变。"""
        visible = self.backend_enable_mumu_switch.isChecked()
        group = self.backend_mumu_folder_group
        if visible == (not group.isHidden()):
            return
        if visible:
            group.setVisible(True)
            self.addGroupWidget(group)
        else:
            group.setVisible(False)
            self.removeGroupWidget(group)

    def _adjustViewSize(self):
        """按各行的实际占位高度重算展开高度。

        基类按 `group.sizeHint()+3` 求和会低估高度（GroupWidget 有 60px 最小高度），
        显隐切换后一旦算少就会裁掉最后一行，故按 `max(sizeHint, minimumHeight)`
        逐项累加；隐藏的行始终会被移出布局，不做额外可见性过滤。"""
        # 动画未结束时增删行：动画下一帧会用启动前算好的终值覆盖这里重算的高度，
        # 先停掉动画并恢复被冻结的外层页面，否则卡片高度会先缩后涨。
        if self.heightAni.state() != QAbstractAnimation.State.Stopped:
            self.heightAni.stop()
            self._release_page_freeze()
        h = 0
        for i in range(self.viewLayout.count()):
            w = self.viewLayout.itemAt(i).widget()
            if w is not None:
                h += max(w.sizeHint().height(), w.minimumHeight())
        self.spaceWidget.setFixedHeight(h)
        if self.isExpand:
            self.setFixedHeight(self.card.height() + h)

    def _browse_mumu_folder_clicked(self):
        """弹出资源管理器选择安装目录；取消则不改动。

        选中的目录照常校验（无效仅告警并保留），与手动输入行为一致。"""
        folder = QFileDialog.getExistingDirectory(
            self, "选择 MuMu 安装目录", self.backend_mumu_folder_edit.text().strip()
        )
        if not folder:
            return
        folder = os.path.normpath(folder)
        self.backend_mumu_folder_edit.setText(folder)
        self._config_update_backend_mumu_folder()
        if is_valid_mumu_folder(folder):
            logger.ui(f"已选择 MuMu 安装目录：{folder}")

    def _detect_mumu_folder_clicked(self):
        from ..utils.emulator.mumu_handle import detect_mumu_folder

        folder = detect_mumu_folder(config.user.interaction_mode.backend.mumu_folder)
        if folder:
            self.backend_mumu_folder_edit.setText(folder)
            config.update("interaction_mode.backend.mumu_folder", folder)
            logger.ui(f"自动探测到 MuMu 安装目录：{folder}")
        else:
            logger.ui_warn("自动探测失败：请确认 MuMu 已安装/实例已运行，或手动填写路径")


class SettingUpdateCard(CustomExpandGroupSettingCard):
    """设置项-软件更新"""

    cdk_days_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.UPDATE,
            "软件更新",
            "获取软件的最新版本",
            parent,
        )

        self.mode_switch = SwitchButton(indicatorPos=IndicatorPosition.RIGHT)  # 文本在左侧
        self.mode_switch.setOnText("自动更新")
        self.mode_switch.setOffText("关闭更新")
        self.mode_switch.setChecked(default_config.auto_update)
        self.mode_switch.checkedChanged.connect(self._config_update)

        self.check_update_button = PushButton("立即检查")
        self.check_update_button.clicked.connect(self._check_update_manually)
        signal_manager.main.update_check_finished.connect(self._on_check_finished)

        self.download_combobox = ComboBox()
        self.download_combobox.addItems(default_config.update_download)
        self.download_combobox.setFixedWidth(135)
        self.download_combobox.setCurrentText(config.user.update_download)
        self.download_combobox.currentIndexChanged.connect(self._config_update)

        # Mirror酱 CDK 分组
        self.cdk_group = None
        self.cdk_edit: PasswordLineEdit = None
        self.cdk_days_label: BodyLabel = None
        self._cdk_days_seq = 0
        self.cdk_days_changed.connect(self._set_cdk_days_text)

        self.viewLayout.setContentsMargins(0, 0, 0, 0)
        self.viewLayout.setSpacing(0)

        self.card.addWidget(self.check_update_button)
        self.addGroup(FluentIcon.UPDATE, "自动更新", "在应用程序启动时检查更新", self.mode_switch)
        self.addGroup(FluentIcon.DOWNLOAD, "下载站点", "使用镜像源可加快下载速度", self.download_combobox)
        self._sync_mirrorchyan_group()

    def _check_update_manually(self):
        """手动检查更新，期间禁用按钮"""
        self.check_update_button.setEnabled(False)
        update_manager.check_latest(manual=True)

    def _on_check_finished(self):
        """检查结束后恢复按钮"""
        self.check_update_button.setEnabled(True)

    def _config_update(self):
        status = self.mode_switch.isChecked()
        if status != config.user.auto_update:
            config.update("auto_update", status)

        text = self.download_combobox.currentText()
        if text != config.user.update_download:
            config.update("update_download", text)

        self._sync_mirrorchyan_group()

    def _sync_mirrorchyan_group(self):
        """按当前线路增删 Mirror酱 CDK 分组"""
        if config.user.update_download == UpdateDownload.MIRRORCHYAN and self.cdk_group is None:
            self.cdk_edit = PasswordLineEdit()
            self.cdk_edit.setPlaceholderText("请输入Mirror酱CDK")
            self.cdk_edit.setFixedWidth(200)
            self.cdk_edit.setText(config.user.mirrorchyan_cdk)
            self.cdk_edit.editingFinished.connect(self._config_update_cdk)

            self.get_cdk_link = HyperlinkLabel("获取CDK")
            self.get_cdk_link.setUrl(Connect.MirrorChyan.project_from_settings)
            self.get_cdk_link.setToolTip(Connect.MirrorChyan.project_from_settings)

            self.cdk_days_label = BodyLabel("")

            self.cdk_box = QWidget()
            cdk_layout = QHBoxLayout(self.cdk_box)
            cdk_layout.setContentsMargins(0, 0, 0, 0)
            cdk_layout.setSpacing(12)
            cdk_layout.addWidget(self.cdk_edit)
            cdk_layout.addWidget(self.get_cdk_link, alignment=Qt.AlignmentFlag.AlignVCenter)
            cdk_layout.addWidget(self.cdk_days_label, alignment=Qt.AlignmentFlag.AlignVCenter)
            cdk_layout.addStretch(1)

            self.cdk_group = self.addGroup(
                FluentIcon.PIN,
                "Mirror酱 CDK",
                "选择 Mirror酱 线路下载时使用的卡密",
                self.cdk_box,
            )
            self._refresh_cdk_days()

        elif config.user.update_download != UpdateDownload.MIRRORCHYAN and self.cdk_group is not None:
            # 先隐藏再移出布局：仅 removeGroupWidget 不会隐藏/删除控件，会留下残影
            self.cdk_group.setVisible(False)
            self.removeGroupWidget(self.cdk_group)
            self.cdk_group.deleteLater()
            self.cdk_group = None
            self.cdk_edit = None
            self.cdk_days_label = None

    def _config_update_cdk(self):
        """CDK 输入完成（失焦或回车）后才保存并查询剩余天数"""
        text = self.cdk_edit.text().strip()
        if text != config.user.mirrorchyan_cdk:
            config.update("mirrorchyan_cdk", text)
            self._refresh_cdk_days()

    def _refresh_cdk_days(self):
        """查询 Mirror酱 CDK 剩余天数"""
        self._cdk_days_seq += 1
        cdk = self.cdk_edit.text().strip() if self.cdk_edit else ""
        self._query_cdk_days(cdk, self._cdk_days_seq)

    @run_in_thread
    def _query_cdk_days(self, cdk: str, seq: int):
        if not cdk:
            if seq == self._cdk_days_seq:
                self.cdk_days_changed.emit("")
            return

        try:
            days = get_cdk_remaining_days(cdk)
        except MirrorChyanError as e:
            logger.ui_warn(f"查询 Mirror酱 CDK 剩余天数失败: {e}")
            if seq == self._cdk_days_seq:
                self.cdk_days_changed.emit("")
            return
        except Exception as e:
            logger.ui_warn(f"查询 Mirror酱 CDK 剩余天数异常: {e}")
            if seq == self._cdk_days_seq:
                self.cdk_days_changed.emit("")
            return

        if days is None:
            text = ""
        elif days <= 0:
            text = "CDK 已过期"
        else:
            text = f"剩余 {days} 天"

        # 丢弃过期请求的结果，避免旧 CDK 的天数覆盖新值
        if seq == self._cdk_days_seq:
            self.cdk_days_changed.emit(text)

    def _set_cdk_days_text(self, text: str):
        if self.cdk_days_label:
            self.cdk_days_label.setText(text)


class SettingFunctionSelectorCard(AppCard):
    """设置项-功能排序"""

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.VIEW,
            "功能排序",
            "功能太多找不到？点击按钮配置常用功能",
            parent,
        )

        self.open_button = PushButton("配置")
        self.open_button.clicked.connect(self._open_function_selector)

        self.hBoxLayout.addWidget(self.open_button)

    def _open_function_selector(self):
        self.game_function_selector = GameFunctionSelectorWidget()
        self.game_function_selector.applied.connect(self._on_function_order_applied)
        self.game_function_selector.show()

    def _on_function_order_applied(self):
        """功能排序应用后，刷新首页的下拉框与高级设置"""
        window = self.window()
        if hasattr(window, "homeInterface"):
            window.homeInterface.refresh_function_list()


class SettingAboutCard(QWidget):
    """设置项-关于"""

    def __init__(self, parent=None):
        super().__init__(parent=parent)

        self.version_card = PushSettingCard(
            f"当前版本: v{VERSION}",
            FluentIcon.INFO,
            APP_NAME,
            f"作者: {Connect.owner}",
            self,
        )

        self.github_card = HyperlinkCard(
            HOME_PAGE_LINK,
            "前往 GitHub",
            FluentIcon.GITHUB,
            "GitHub 仓库",
            "如果您觉得本软件对您有帮助，在 GitHub 给个 star 支持一下！",
            self,
        )

        self.disclaimer_card = SettingCard(
            FluentIcon.INFO,
            "免责声明",
            "本软件完全免费，严禁私自倒卖，收费，用于任何商业用途。",
            self,
        )

        self.short_cut_button = PushButton("创建快捷方式")
        self.app_restart_button = PushButton("重启应用程序")
        self.update_record_button = PushButton("查看更新记录")
        self.announcement_button = PushButton("查看公告")

        self.hBoxLayout1 = QHBoxLayout()
        self.hBoxLayout1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hBoxLayout1.addWidget(self.short_cut_button)
        self.hBoxLayout1.addWidget(self.app_restart_button)
        self.hBoxLayout1.addWidget(self.update_record_button)
        self.hBoxLayout1.addWidget(self.announcement_button)

        self.home_page_label = HyperlinkLabel("项目主页")
        self.home_page_label.setUrl(HOME_PAGE_LINK)
        self.help_doc_label = HyperlinkLabel("帮助文档")
        self.help_doc_label.setUrl(HELP_DOC_LINK)
        self.qq_group_label = HyperlinkLabel("QQ群")
        self.qq_group_label.setUrl(QQ_GROUP_LINK)
        self.mirrorchyan_label = HyperlinkLabel("Mirror酱")
        self.mirrorchyan_label.setUrl(Connect.MirrorChyan.project_from_about)
        self.mirrorchyan_label.setToolTip(Connect.MirrorChyan.project_from_about)

        self.hBoxLayout2 = QHBoxLayout()
        self.hBoxLayout2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hBoxLayout2.addWidget(self.home_page_label)
        self.hBoxLayout2.addWidget(BodyLabel("|"))
        self.hBoxLayout2.addWidget(self.help_doc_label)
        self.hBoxLayout2.addWidget(BodyLabel("|"))
        self.hBoxLayout2.addWidget(self.qq_group_label)
        self.hBoxLayout2.addWidget(BodyLabel("|"))
        self.hBoxLayout2.addWidget(self.mirrorchyan_label)

        self.vBoxLayout = QVBoxLayout(self)
        self.vBoxLayout.addWidget(self.version_card)
        self.vBoxLayout.addWidget(self.github_card)
        self.vBoxLayout.addWidget(self.disclaimer_card)
        self.vBoxLayout.addLayout(self.hBoxLayout1)
        self.vBoxLayout.addLayout(self.hBoxLayout2)


class SettingWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.setObjectName("Setting")

        # 游戏设置
        self.game_setting_label = SubtitleLabel("游戏设置")
        font = self.game_setting_label.font()
        font.setWeight(QFont.Weight.Normal)  # 字体不加粗
        self.game_setting_label.setFont(font)

        self.language_card = SettingLanguageCard()
        self.xuanshangfengyin_card = SettingXuanshangfengyinCard()
        self.battle_theme_card = SettingBattleThemeCard()
        self.package_miwen_reminder_card = SettingPackageMiWenReminderCard()
        self.remember_force_zoom_card = SettingRememberForceZoomCard()
        self.force_zoom_accepted_card = SettingForceZoomAcceptedCard()
        self.interaction_mode_card = SettingInteractionModeCard()
        self.humanize_card = SettingHumanizeCard()

        # 性能设置
        self.performance_setting_label = SubtitleLabel("性能设置")
        font = self.performance_setting_label.font()
        font.setWeight(QFont.Weight.Normal)  # 字体不加粗
        self.performance_setting_label.setFont(font)

        self.screenshot_interval_card = SettingScreenshotIntervalCard()
        self.gpu_id_card = SettingGpuIdCard()

        # 软件设置
        self.software_setting_label = SubtitleLabel("软件设置")
        font = self.software_setting_label.font()
        font.setWeight(QFont.Weight.Normal)  # 字体不加粗
        self.software_setting_label.setFont(font)

        self.remember_last_choice_card = SettingRememberLastChoiceCard()
        self.theme_card = SettingThemeCard()
        self.function_selector_card = SettingFunctionSelectorCard()
        self.shortcut_start_stop_card = SettingShortcutStartStopCard()
        self.logger_color_card = SettingLoggerColorCard()
        self.log_folder_card = SettingLogFolderCard()
        self.win_toast_card = SettingWinToastCard()
        self.group_update = SettingUpdateCard()

        # 开发者设置
        self.developer_setting_label = SubtitleLabel("开发者设置")
        font = self.developer_setting_label.font()
        font.setWeight(QFont.Weight.Normal)  # 字体不加粗
        self.developer_setting_label.setFont(font)

        self.debug_preview_card = SettingDebugPreviewCard()

        self.about_label = SubtitleLabel("关于")
        font = self.about_label.font()
        font.setWeight(QFont.Weight.Normal)  # 字体不加粗
        self.about_label.setFont(font)
        self.about_card = SettingAboutCard()

        self._widget = QWidget()
        self._layout = QVBoxLayout(self._widget)
        self._layout.addWidget(self.game_setting_label)
        self._layout.addWidget(self.language_card)
        self._layout.addWidget(self.xuanshangfengyin_card)
        self._layout.addWidget(self.battle_theme_card)
        self._layout.addWidget(self.package_miwen_reminder_card)
        self._layout.addWidget(self.remember_force_zoom_card)
        self._layout.addWidget(self.force_zoom_accepted_card)
        self._layout.addWidget(self.interaction_mode_card)
        self._layout.addWidget(self.humanize_card)
        self._layout.addSpacing(24)
        self._layout.addWidget(self.performance_setting_label)
        self._layout.addWidget(self.screenshot_interval_card)
        self._layout.addWidget(self.gpu_id_card)
        self._layout.addSpacing(24)
        self._layout.addWidget(self.software_setting_label)
        self._layout.addWidget(self.theme_card)
        self._layout.addWidget(self.remember_last_choice_card)
        self._layout.addWidget(self.function_selector_card)
        self._layout.addWidget(self.shortcut_start_stop_card)
        self._layout.addWidget(self.logger_color_card)
        self._layout.addWidget(self.log_folder_card)
        self._layout.addWidget(self.win_toast_card)
        self._layout.addWidget(self.group_update)
        self._layout.addSpacing(24)
        self._layout.addWidget(self.developer_setting_label)
        self._layout.addWidget(self.debug_preview_card)
        self._layout.addSpacing(24)
        self._layout.addWidget(self.about_label)
        self._layout.addWidget(self.about_card)
        # 底部弹性占位：展开卡片动画期间多余空间由这里吸收，避免卡片被拉伸
        self._layout.addStretch(1)

        self.scroll_area = ScrollArea()
        self.scroll_area.setWidgetResizable(True)  # 使滚动区域可调整大小以适应内容
        self.scroll_area.setWidget(self._widget)

        layout = QVBoxLayout(self)
        layout.addWidget(self.scroll_area)

    def refresh_force_zoom(self):
        """刷新强制缩放相关设置卡片，使其与当前配置同步"""
        self.remember_force_zoom_card.switch.setChecked(config.user.remember_force_zoom_choice)
        self.force_zoom_accepted_card.combobox.setCurrentIndex(0 if config.user.force_zoom_accepted else 1)
        self.gpu_id_card._sync_from_config()
