from datetime import date, datetime
from enum import StrEnum

import yaml
from pydantic import BaseModel, field_validator

from .application import GPU_MODE, RESOURCE_DIR_PATH, RESOURCE_JA_DIR_PATH, USER_DATA_DIR_PATH
from .log import logger
from .log_color import DEFAULT_LOG_COLORS, LogColorLevel, normalize_color
from .theme import AppTheme


class GameLanguage(StrEnum):
    """游戏语言"""

    CN = "国服"
    JA = "日服"


class UpdateDownload(StrEnum):
    """下载线路"""

    GITHUB = "GitHub"
    MIRRORCHYAN = "Mirror酱"
    MIRROR = "镜像站"


class XuanShangFengYin(StrEnum):
    """悬赏封印处理方式"""

    ACCEPT = "接受"
    REJECT = "拒绝"
    IGNORE = "忽略"
    CLOSE = "关闭"


class ScreenshotMethod(StrEnum):
    """截图方法"""

    BITBLT = "BitBlt"
    PRINTWINDOW = "PrintWindow"
    NEMU_IPC = "NemuIPC"


class InteractionMode(StrEnum):
    """交互模式"""

    FRONTEND = "前台"
    BACKEND = "后台"


_game_language_list = [GameLanguage.CN, GameLanguage.JA]
"""游戏语言"""
_update_download_list = [UpdateDownload.GITHUB, UpdateDownload.MIRRORCHYAN, UpdateDownload.MIRROR]
"""下载线路"""
_xuanshangfengyin_list = [
    XuanShangFengYin.ACCEPT,
    XuanShangFengYin.REJECT,
    XuanShangFengYin.IGNORE,
    XuanShangFengYin.CLOSE,
]
"""悬赏封印"""
_shortcut_start_stop_list = [
    "无",
    "F1",
    "F2",
    "F3",
    "F4",
    "F5",
    "F6",
    "F7",
    "F8",
    "F9",
    "F10",
    "F11",
    "F12",
]
"""快捷键-开始/停止"""
_theme_list = [AppTheme.LIGHT, AppTheme.DARK, AppTheme.AUTO]
"""界面主题候选值"""
_interaction_mode_list = [InteractionMode.FRONTEND, InteractionMode.BACKEND]
"""交互模式"""
# 前台/后台的子配置
_frontend_sub_config = {
    "force_window": [True, False],
}
_backend_sub_config = {
    "prevent_sleep": [True, False],
    "screenshot_method": [
        ScreenshotMethod.BITBLT,
        ScreenshotMethod.PRINTWINDOW,
        ScreenshotMethod.NEMU_IPC,
    ],
    # 自由文本（非候选值）：_check_outdated 不做枚举校验，见 validate() 的 list 分支
    "mumu_folder": "",
    "ipc_dll_override": "",
    "enable_mumu": False,
}


class FrontendConfig(BaseModel):
    """前台配置"""

    force_window: bool = True


class BackendConfig(BaseModel):
    """后台配置"""

    prevent_sleep: bool = True
    screenshot_method: str = "BitBlt"
    # 决策 A：模拟器支持开关，默认关闭；关闭后行为与旧版（仅桌面版）一致
    enable_mumu: bool = False
    # 已废弃：模拟器类型开关（保留字段以兼容存量 config.yaml，不再使用）
    emulator_type: str = ""
    mumu_folder: str = ""
    ipc_dll_override: str = ""


class InteractionModeConfig(BaseModel):
    """交互模式配置"""

    mode: str = InteractionMode.FRONTEND
    frontend: FrontendConfig = FrontendConfig()
    backend: BackendConfig = BackendConfig()


class HumanizeConfig(BaseModel):
    """拟人化与防风控配置"""

    enabled: bool = True
    """拟人化总开关"""
    bezier_trajectory: bool = True
    """Fitts 变速 + 二次贝塞尔轨迹与按压停顿"""
    zoushen_enabled: bool = True
    """定时随机走神开关"""
    zoushen_trigger_min: int = 120
    """随机走神触发间隔下限（秒）"""
    zoushen_trigger_max: int = 300
    """随机走神触发间隔上限（秒）"""
    zoushen_duration_min: int = 5
    """随机走神持续时长下限（秒）"""
    zoushen_duration_max: int = 18
    """随机走神持续时长上限（秒）"""
    auto_rest_enabled: bool = True
    """长时运行自动休息开关"""
    auto_rest_work_min: int = 45
    """连续工作触发休息下限（分钟）"""
    auto_rest_work_max: int = 60
    """连续工作触发休息上限（分钟）"""
    auto_rest_duration_min: int = 120
    """自动休息时长下限（秒）"""
    auto_rest_duration_max: int = 240
    """自动休息时长上限（秒）"""
    edge_inset_ratio: float = 0.12
    """识别框四边内缩比例，避开边缘误触"""


class LogColorConfig(BaseModel):
    """日志颜色配置"""

    info: str = DEFAULT_LOG_COLORS[LogColorLevel.INFO]
    """普通信息颜色"""
    hint: str = DEFAULT_LOG_COLORS[LogColorLevel.HINT]
    """提示信息颜色"""
    warn: str = DEFAULT_LOG_COLORS[LogColorLevel.WARN]
    """警告信息颜色"""
    error: str = DEFAULT_LOG_COLORS[LogColorLevel.ERROR]
    """错误信息颜色"""

    @field_validator("info", "hint", "warn", "error")
    @classmethod
    def _normalize_color(cls, v: str, info) -> str:
        """非法颜色回退默认值，并归一化为 #RRGGBB 格式"""
        return normalize_color(v, DEFAULT_LOG_COLORS[LogColorLevel(info.field_name)])


class DefaultConfig(BaseModel):
    """默认配置，用于UI显示选项"""

    game_language: list = _game_language_list
    """游戏服务器"""
    auto_update: bool = True
    """自动更新"""
    update_download: list = _update_download_list
    """下载线路"""
    xuanshangfengyin: list = _xuanshangfengyin_list
    """悬赏封印"""
    remember_last_choice: bool = False
    """记住上次选择"""
    theme: list = _theme_list
    """界面主题候选值"""
    shortcut_start_stop: list = _shortcut_start_stop_list
    """快捷键-开始/停止"""
    win_toast: bool = True
    """是否启用系统通知"""
    interaction_mode: dict = {
        "mode": _interaction_mode_list,
        "frontend": _frontend_sub_config,
        "backend": _backend_sub_config,
    }
    """交互模式"""
    function_order: list = []
    """功能排序默认值"""
    battle_theme_recognition: bool = False
    """战斗主题识别（识别特殊胜利/失败画面）"""
    screenshot_interval: int = 100
    """截图时间间隔（毫秒）"""
    remember_force_zoom_choice: bool = False
    """记住强制缩放的选择（不再弹窗提醒）"""
    log_color: dict = LogColorConfig().model_dump()
    """日志颜色配置"""
    debug_preview: bool = False
    """调试时显示图像匹配结果框（开发者设置）"""
    package_miwen_reminder: bool = False
    """每周秘闻提醒"""
    package_miwen_completed_date: str = "1970-01-01"
    """每周秘闻最近一次完成或忽略的日期（YYYY-MM-DD）"""
    humanize: dict = HumanizeConfig().model_dump()
    """拟人化与防风控配置"""


default_config = DefaultConfig()


class UserConfig(BaseModel):
    """用户配置"""

    game_language: str = GameLanguage.CN
    """游戏服务器"""
    auto_update: bool = True
    """自动更新"""
    update_download: str = UpdateDownload.MIRROR
    """下载线路"""
    mirrorchyan_cdk: str = ""
    """Mirror酱 CDK（选择 Mirror酱 线路时使用的卡密）"""
    xuanshangfengyin: str = XuanShangFengYin.ACCEPT
    """悬赏封印"""
    remember_last_choice: bool = False
    """记忆上次所选功能"""
    theme: str = AppTheme.AUTO
    """界面主题：浅色/深色/跟随系统"""
    last_function: str = ""
    """上次选择的功能名（GameFunction.name），与remember_last_choice配合使用"""
    shortcut_start_stop: str = _shortcut_start_stop_list[0]
    """快捷键-开始/停止"""
    win_toast: bool = True
    """系统通知"""
    interaction_mode: InteractionModeConfig = InteractionModeConfig()
    """交互模式"""
    function_order: list[str] = []
    """功能排序，可通过GameFunctionSelectorWidget修改"""
    battle_theme_recognition: bool = False
    """战斗主题识别（识别特殊胜利/失败画面）"""
    screenshot_interval: int = default_config.screenshot_interval
    """截图时间间隔（毫秒）"""
    remember_force_zoom_choice: bool = False
    """记住强制缩放的选择（不再弹窗提醒）"""
    force_zoom_accepted: bool = True
    """记住的强制缩放选择：True=接受缩放，False=拒绝"""
    custom_window_width: int = 0
    """自定义窗口缩放宽度（0=未自定义，使用基准 1136）"""
    custom_window_height: int = 0
    """自定义窗口缩放高度（0=未自定义，使用基准 640）"""
    gpu_id: int = 0
    """GPU编号，默认0"""
    log_color: LogColorConfig = LogColorConfig()
    """日志颜色配置"""
    debug_preview: bool = False
    """调试时显示图像匹配结果框（开发者设置）"""
    package_miwen_reminder: bool = False
    """每周秘闻提醒"""
    package_miwen_completed_date: str = default_config.package_miwen_completed_date
    """每周秘闻最近一次完成或忽略的日期（YYYY-MM-DD）"""
    announcement_id: int = 19700101
    """已读公告的最新 id"""
    humanize: HumanizeConfig = HumanizeConfig()
    """拟人化与防风控配置"""


class XuanShangFengYinState:
    """悬赏封印运行时状态"""

    def __init__(self):
        self.count: int = 0

    def add(self):
        self.count += 1

    def reset(self):
        self.count = 0

    def get(self):
        return self.count


class RuntimeState:
    """运行时状态，不序列化保存"""

    def __init__(self):
        self.xuanshangfengyin: XuanShangFengYinState = XuanShangFengYinState()


class Config:
    """配置"""

    config_path = USER_DATA_DIR_PATH / "config.yaml"

    def __init__(self):
        self.user: UserConfig = UserConfig()
        self.is_first_run: bool = False  # 是否首次运行
        self.data_error: int = 0
        self.resource_dir = RESOURCE_DIR_PATH
        self.runtime = RuntimeState()
        self._init()

    @property
    def is_gpu(self) -> bool:
        return GPU_MODE

    def _init(self):
        """初始化"""
        if self.config_path.is_file():
            logger.info("Find config file.")
            data = self._check_outdated(self._read())
            # 注意：isinstance(True, int) 为 True，需先排除 bool 类型
            # TODO v2.2：删除兼容代码
            val = data.get("remember_last_choice")
            if isinstance(val, int) and not isinstance(val, bool):
                data["remember_last_choice"] = val == 0
            self.user = UserConfig(**data)
            if self.data_error:
                logger.warning("Data error, reset config.")
                self._save(self.user)
        else:
            logger.ui_warn("Cannot find config file.")
            self.is_first_run = True
            self._save(self.user)
            logger.ui("create file config.yaml success.")

        if self.user.game_language == GameLanguage.JA:
            self.resource_dir = RESOURCE_JA_DIR_PATH

        from .log_color import update_log_colors

        update_log_colors(
            self.user.log_color.info,
            self.user.log_color.hint,
            self.user.log_color.warn,
            self.user.log_color.error,
        )

    def _read(self) -> dict:
        with open(self.config_path, encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _save(self, data) -> bool:
        if isinstance(data, UserConfig):
            data = data.model_dump(mode="json")
        if isinstance(data, dict):
            with open(self.config_path, "w", encoding="utf-8") as f:
                yaml.dump(data, f, indent=4, allow_unicode=True, sort_keys=False)
        else:
            logger.ui_error("file config.yaml save failed.")
            return False
        return True

    def show_log(self):
        _dump = yaml.dump(self.user.model_dump(mode="json"), allow_unicode=True, sort_keys=False)
        if self.user.mirrorchyan_cdk:
            _dump = _dump.replace(self.user.mirrorchyan_cdk, "***")
        logger.info(f"配置更新完成\n{_dump}")

    def update(self, key: str, value: str):
        """设置项更新

        参数:
            key (str): 设置项，可以是一级("xuanshangfengyin")或二级("notifications.sound")或三级("interaction_mode.frontend.force_window")
            value (str): 属性

        示例：
        ``` python
            config.update("interaction_mode.mode", "后台")
            config.update("interaction_mode.frontend.force_window", False)
            config.update("interaction_mode.backend.prevent_sleep", False)
        ```
        """
        # CDK 属于敏感信息，日志中不输出明文
        _show_value = "***" if key == "mirrorchyan_cdk" and value else value
        logger.info(f"配置项 [{key}] 更新为 [{_show_value}]")
        config_dict = self.user.model_dump(mode="json")

        keys = key.split(".")
        target = config_dict
        for k in keys[:-1]:
            target = target.setdefault(k, {})
        target[keys[-1]] = value

        self.user = UserConfig.model_validate(config_dict)
        self._save(self.user)

        if key.startswith("log_color."):
            from .log_color import update_log_colors

            update_log_colors(
                self.user.log_color.info,
                self.user.log_color.hint,
                self.user.log_color.warn,
                self.user.log_color.error,
            )

    def _check_outdated(self, data: dict) -> dict:
        """仅检查不符合配置项的部分，不存在的设置项可以通过UserConfig的model_dump()方法获取默认值"""

        def default_of(spec):
            """把默认值规格解析为可直接写入配置的实际值：候选列表取首项，字典递归。"""
            if isinstance(spec, list):
                return default_of(spec[0])
            if isinstance(spec, dict):
                return {k: default_of(v) for k, v in spec.items()}
            return spec

        def validate(value, default_value):
            # YAML 显式留空的键（如 `mumu_folder:`）解析为 None：一律回落默认值，
            # 否则 UserConfig(**data) 校验失败（启动崩溃）
            if value is None:
                return default_of(default_value), True
            # 如果 default 是列表，表示候选值
            if isinstance(default_value, list):
                if value not in default_value:
                    return default_of(default_value), True
                return value, False
            # 如果 default 是字典，递归检查
            elif isinstance(default_value, dict):
                if not isinstance(value, dict):
                    # 整棵子树缺失/损坏：回落为默认值（不得注入含候选列表的原始规格）
                    return default_of(default_value), True
                fixed = {}
                changed = False
                for k, v in default_value.items():
                    if k in value:
                        sub_val, sub_changed = validate(value[k], v)
                    elif isinstance(v, list):
                        # 缺失的候选项：回落默认并记一次整改
                        sub_val, sub_changed = default_of(v), True
                    else:
                        # 缺失的标量/子树：回落默认值，不算数据错误（否则 None 会打崩 UserConfig）
                        sub_val, sub_changed = default_of(v), False
                    fixed[k] = sub_val
                    if sub_changed:
                        changed = True
                return fixed, changed
            # 其他类型，直接返回
            return value, False

        for key, default_value in default_config.model_dump().items():
            if key not in data:
                continue
            # function_order 是列表类型，不走候选值校验逻辑
            if key == "function_order":
                continue
            fixed_value, changed = validate(data[key], default_value)
            if changed:
                data[key] = fixed_value
                self.data_error += 1
        return data


config = Config()


def package_miwen_completed_this_week() -> bool:
    """本周是否已完成（或被忽略）每周秘闻"""
    raw = config.user.package_miwen_completed_date
    if not raw:
        return False
    try:
        completed = date.fromisoformat(raw)
    except ValueError:
        return False
    # isocalendar() 返回 (ISO年, ISO周, ISO周中的第几天)
    # 检查是否在本周（ISO年+ISO周比较）
    return completed.isocalendar()[:2] == datetime.now().astimezone().date().isocalendar()[:2]


def should_show_miwen_reminder() -> bool:
    """启动时是否需要提示本周秘闻未完成"""
    return config.user.package_miwen_reminder and not package_miwen_completed_this_week()


def ignore_miwen_reminder_this_week() -> None:
    """忽略本周的秘闻提醒：记录当天日期，本周不再提示"""
    config.update("package_miwen_completed_date", datetime.now().astimezone().date().isoformat())
