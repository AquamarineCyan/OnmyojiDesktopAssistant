from contextlib import suppress
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageQt
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from qfluentwidgets import Dialog, InfoBar, InfoBarIcon, MessageBox, PushButton

from ..package import *
from ..package.types import GameFunction, MiWenMode, XiaJianAnYuMode
from ..ui import icon_rc  # noqa: F401
from ..ui.announcement_widget import AnnouncementWindow
from ..ui.debug_preview_widget import DebugPreviewWindow
from ..ui.first_use_widget import FirstUseMessageBox
from ..ui.fluent import CustomWindow
from ..ui.force_zoom_dialog import ForceZoomDialog
from ..ui.home_widget import StackedWidgetIndex
from ..ui.update_new_version_widget import UpdateNewVersionWidget
from ..ui.update_record_widget import UpdateRecordWindow
from ..ui.window_manager_widget import ResizeWindowDialog
from .announcement import check_announcements, show_all_announcements
from .application import APP_NAME, APP_PATH, DEBUG_VERSION, VERSION, clear_debug_screenshot_dir
from .config import GameLanguage, InteractionMode, config, ignore_miwen_reminder_this_week, should_show_miwen_reminder
from .decorator import log_function_call, run_in_thread
from .event import event_thread
from .function import is_Chinese_Path
from .global_task import global_task
from .gpu_info import log_gpu_info
from .keyboard_listener import KeyListenerThread
from .log import logger
from .message import MessageBoxPayload
from .ocr_engine import check_ocr_folder, ocr_manager
from .restart import Restart
from .screenshot import ScreenShot
from .shortcut import create_desktop_shortcut
from .signals import signal_manager
from .update import update_manager
from .window import SCREEN_SIZE, GameWindow, window_manager


class MainWindow(CustomWindow):
    def __init__(self):
        super().__init__()

        language = config.user.game_language
        suffix = "" if language == GameLanguage.CN else f" - {language}"
        debug_suffix = f".{DEBUG_VERSION} - 测试版" if DEBUG_VERSION and DEBUG_VERSION != "0" else ""
        gpu_suffix = " - GPU" if config.is_gpu else ""
        title = f"{APP_NAME} - v{VERSION}{debug_suffix}{suffix}{gpu_suffix}"
        self.setWindowTitle(title)

        self.debug_preview_window: DebugPreviewWindow | None = None  # 匹配结果预览窗口
        self.package_miwen_reminder_bar: InfoBar | None = None  # 每周秘闻提醒条
        self.update_new_version_window: UpdateNewVersionWidget | None = None  # 更新新版本窗口
        self.update_new_version_window_version: str | None = None  # 更新窗口对应的版本

        # 通过先启动GUI再初始化各控件，提高启动加载速度
        self.ui_init()
        self.software_init()

    def ui_init(self):
        """初始化UI"""
        self.homeInterface.basic_group.func_combobox.setEnabled(False)
        self.homeInterface.basic_group.number_spinbox.setEnabled(False)
        self.homeInterface.button_status.setEnabled(False)

        self._init_settings()
        self._init_signals()
        self._init_events()

        self.key_listener = KeyListenerThread()
        signal_manager.main.key_pressed.connect(self._shortcut_handle)
        self.key_listener.start()

        # 首次启动提示弹窗
        if config.is_first_run:
            QTimer.singleShot(0, self._show_first_run_dialog)

        # 窗口显示后提示本周秘闻是否完成
        QTimer.singleShot(0, self._show_miwen_reminder)

    def _show_first_run_dialog(self):
        """首次启动提示弹窗"""
        if not config.is_first_run:
            return
        config.is_first_run = False  # 防止重复弹出
        first_use_box = FirstUseMessageBox(self)
        first_use_box.exec()

    def _init_settings(self):
        """初始化设置"""
        card = self.settingInterface
        setting = config.user

        card.language_card.combobox.setCurrentText(setting.game_language)
        card.xuanshangfengyin_card.combobox.setCurrentText(setting.xuanshangfengyin)
        card.interaction_mode_card.mode_combobox.setCurrentText(setting.interaction_mode.mode)
        card.interaction_mode_card.frontend_force_window_switch.setChecked(
            setting.interaction_mode.frontend.force_window
        )
        card.interaction_mode_card.backend_prevent_sleep_switch.setChecked(
            setting.interaction_mode.backend.prevent_sleep
        )
        card.interaction_mode_card.backend_screenshot_combobox.setCurrentText(
            setting.interaction_mode.backend.screenshot_method
        )
        card.remember_last_choice_card.switch.setChecked(setting.remember_last_choice)
        card.shortcut_start_stop_card.combobox.setCurrentText(setting.shortcut_start_stop)
        card.win_toast_card.switch.setChecked(setting.win_toast)
        card.group_update.mode_switch.setChecked(setting.auto_update)
        card.group_update.download_combobox.setCurrentText(setting.update_download)

    def _init_signals(self):
        """初始化信号"""
        signal_manager.main.message_box_requested.connect(self.message_box_requested_handle)
        signal_manager.main.ui_text_info_appended.connect(self.homeInterface.ui_text_info_appended_handle)
        signal_manager.main.is_fighting_changed.connect(self.is_fighting)
        signal_manager.main.ui_text_progress_changed.connect(self.ui_text_progress_changed_handle)
        signal_manager.main.info_bar_requested.connect(self.info_bar_requested_handle)
        signal_manager.main.sys_exit.connect(self._exit_handle)
        signal_manager.main.debug_preview_requested.connect(self.debug_preview_handle)
        signal_manager.announcement.show_ui.connect(self.show_announcement_window)
        signal_manager.update_new_version.show_ui.connect(self.show_update_new_version_window)

    def _init_events(self):
        """初始化事件"""
        self.homeInterface.basic_group.func_combobox.currentIndexChanged.connect(self.game_function_description)
        self.homeInterface.basic_group.force_detect_window_button.clicked.connect(self.force_detect_window_handle)
        self.homeInterface.button_status.clicked.connect(self.app_running)

        self.windowManagerInterface.preview_button.clicked.connect(self.preview_window)
        self.windowManagerInterface.apply_button.clicked.connect(self.apply_selected_window)
        self.windowManagerInterface.resize_button.clicked.connect(self.resize_window_handle)

        self.settingInterface.about_card.short_cut_button.clicked.connect(create_desktop_shortcut)
        self.settingInterface.about_card.app_restart_button.clicked.connect(self.app_restart_handle)
        self.settingInterface.about_card.update_record_button.clicked.connect(self.show_update_record_window)
        self.settingInterface.about_card.announcement_button.clicked.connect(show_all_announcements)

    def _shortcut_handle(self, key: str):
        """快捷键处理"""
        try:
            logger.info(f"Key pressed: {key}")
            if key.lower() == config.user.shortcut_start_stop.lower():
                logger.info(f"Shortcut key pressed: {config.user.shortcut_start_stop}")
                self.app_running()
        except AttributeError:
            # 特殊键处理
            logger.warning(f"Key pressed: {key}")

    @log_function_call
    @run_in_thread
    def software_init(self):
        """程序初始化"""
        logger.info(f"application path: {APP_PATH}")
        logger.info(f"resource path: {config.resource_dir}")
        logger.info(f"[VERSION] {VERSION}")
        config.show_log()
        logger.ui("程序初始化中，请稍候")
        Restart.clean_lib_backup()
        if config.is_gpu:
            logger.ui_warn("当前为GPU版本，请勿与正式版混合使用，不支持自动下载更新包。")
            log_gpu_info()

        if not config.is_gpu:
            update_manager.check_latest()
        check_announcements()

        if not self.software_selfcheck():
            logger.ui_error("初始化失败")
            return
        logger.ui("初始化成功")

        if config.user.game_language != GameLanguage.CN:
            logger.ui_warn("当前非国服，请注意部分资源可能不兼容")

        if config.user.interaction_mode.mode == InteractionMode.BACKEND:
            logger.ui_warn(
                "当前为后台交互模式，需要在窗口管理中检查截图是否正常。如果在移动游戏窗口后截图黑屏，可尝试切换后台截图模式解决"
            )

        self._global_task_init()

    def _global_task_init(self):
        """全局任务初始化"""
        window_manager.set_window_title(config.user.game_language)
        window_manager.set_gui_button_callback(self._window_button_enabled_handle)
        window_manager.set_gui_window_manager_list_callback(self.refresh_window_list)
        logger.ui(f"屏幕分辨率：{SCREEN_SIZE[0]}x{SCREEN_SIZE[1]}")
        self._update_screen_resolution_handle()

        global_task.add(window_manager.update_window_task)
        global_task.add(XuanShangFengYin().check_task)
        global_task.start()

    def message_box_requested_handle(self, payload: MessageBoxPayload):
        if payload.level == MessageBoxPayload.Level.ERROR:
            message_box = MessageBox("错误", payload.content, self)
            message_box.yesButton.setText("确定")
            message_box.hideCancelButton()  # 隐藏取消按钮
            message_box.exec()

        elif payload.level == MessageBoxPayload.Level.QUESTION:
            if payload.action == MessageBoxPayload.Action.FORCE_ZOOM:
                logger.error("游戏窗口大小不匹配")

                target_w, target_h = window_manager.zoom_target
                dialog = ForceZoomDialog(target_width=target_w, target_height=target_h)
                result = dialog.exec()
                self.settingInterface.refresh_force_zoom()
                if result:
                    logger.info("用户接受强制缩放")
                    window_manager.resize_window()
                else:
                    logger.info("用户拒绝强制缩放")

            elif payload.action == MessageBoxPayload.Action.UPDATE_RESTART:
                logger.info("提示：更新重启")
                title = "检测到更新包"
                content = "是否更新重启？\n如有自己替换的素材，请在取消后手动解压更新包。"
                dialog = Dialog(title, content)

                if dialog.exec():
                    logger.info("用户接受更新重启")
                    update_manager.restart()
                else:
                    logger.info("用户拒绝更新重启")

            elif payload.action == MessageBoxPayload.Action.EXTRACT_CONFIRM:
                warning = MessageBox(
                    "更新包校验失败",
                    "更新包校验失败，是否继续解压？",
                    self,
                )
                warning.yesButton.setText("继续")
                warning.cancelButton.setText("取消")
                if warning.exec():
                    logger.info("用户选择继续解压")
                    update_manager.restart(force=True)
                else:
                    logger.info("用户取消解压")
                    update_manager.reset_verification_state()
                    signal_manager.main.info_bar_requested.emit("已取消解压", "请重新检查更新后重试", "warning", 5)

            else:
                logger.warning(f"未处理的弹窗操作标识: {payload.action}")

        else:
            logger.warning(f"未处理的弹窗级别: {payload.level}")

    def ui_text_progress_changed_handle(self, msg: str):
        """输出内容至文本框`完成情况`

        Args:
            msg (str): 文本
        """
        self.homeInterface.output_info_group.progress_text.setText(msg)

    def _show_miwen_reminder(self):
        """启动后在主界面右上角提示本周秘闻未完成"""
        if self.package_miwen_reminder_bar is not None or not should_show_miwen_reminder():
            return

        bar = self.show_info_bar(
            InfoBarIcon.WARNING,
            "秘闻提醒",
            "本周秘闻还未完成",
            duration=10,
            is_closable=False,
            auto_show=False,
        )
        ignore_button = PushButton("忽略本周提醒")
        ignore_button.clicked.connect(self._ignore_miwen_reminder)
        bar.addWidget(ignore_button)
        bar.closedSignal.connect(self._on_miwen_reminder_closed)
        self.package_miwen_reminder_bar = bar
        bar.show()

    def _on_miwen_reminder_closed(self):
        """提示条关闭（含10秒自动关闭）后清除引用"""
        self.package_miwen_reminder_bar = None

    def _ignore_miwen_reminder(self):
        """忽略本周的秘闻提醒"""
        ignore_miwen_reminder_this_week()
        self._dismiss_miwen_reminder()

    def _dismiss_miwen_reminder(self):
        """关闭秘闻提醒条"""
        if self.package_miwen_reminder_bar is None:
            return
        self.package_miwen_reminder_bar.close()
        self.package_miwen_reminder_bar = None

    @log_function_call
    def software_selfcheck(self) -> bool:
        """软件自检，打开软件时调用，只执行一次

        返回:
            bool: 是否正常
        """
        # 中文路径
        if is_Chinese_Path():
            logger.ui_error("当前是中文路径，请在英文路径打开！")
            signal_manager.main.message_box_requested.emit(
                MessageBoxPayload.error(f"请在英文路径打开！\n\n当前路径：{APP_PATH}")
            )
            return False

        # 资源文件夹完整度
        if not self.is_resource_directory_complete():
            logger.ui_error("资源丢失")
            return False

        # 检查文字识别资源
        if check_ocr_folder():
            logger.info("文字识别资源检查通过")
        else:
            logger.ui_error("未检测到文字识别资源")
            return False

        # 初始化文字识别
        try:
            ocr_manager.init(gpu_id=config.user.gpu_id)
            logger.info("文字识别资源初始化成功")
        except Exception as e:
            logger.ui_error(f"文字识别资源初始化失败: {e}")
            return False

        return True

    def _window_button_enabled_handle(self):
        logger.ui("检测到游戏窗口")
        self.homeInterface.basic_group.func_combobox.setEnabled(True)
        self.homeInterface.basic_group.number_spinbox.setEnabled(True)

        # 记忆上次所选功能
        if config.user.remember_last_choice and config.user.last_function:
            combo = self.homeInterface.basic_group.func_combobox
            for i in range(combo.count()):
                item_data = combo.itemData(i)
                if item_data is not None and item_data.name == config.user.last_function:
                    combo.setCurrentIndex(i)
                    break

    @log_function_call
    def is_resource_directory_complete(self) -> bool:
        """资源文件夹完整度

        返回:
            bool: 是否完整
        """
        logger.info("开始检查资源")
        if not config.resource_dir.exists():
            return False

        _package_resource_list = get_package_resource_list()
        for P in _package_resource_list:
            # 检查子文件夹
            if not Path(config.resource_dir / P.resource_path).exists():
                _msg = f"资源文件夹 {config.resource_dir} 不存在！"
                logger.ui_error(_msg)
                signal_manager.main.message_box_requested.emit(MessageBoxPayload.error(_msg))
                return False

            # 检查资源文件
            if not check_assets(P.resource_path):
                return False

        logger.info("资源完整")
        return True

    def force_detect_window_handle(self):
        return window_manager.force_update()

    def game_function_description(self):
        """功能描述"""

        def set_stack(index: StackedWidgetIndex):
            self.homeInterface.advanced_stack.setCurrentIndex(index.value)

        basic_group = self.homeInterface.basic_group
        advanced_stack = self.homeInterface.advanced_stack

        self.game_function_choice = basic_group.func_combobox.currentData()
        if config.user.remember_last_choice:
            config.update("last_function", self.game_function_choice.name)
        self.homeInterface.button_status.setEnabled(True)
        basic_group.number_spinbox.setEnabled(True)
        basic_group.set_number_spinbox_value(1, 1, 999)
        set_stack(StackedWidgetIndex.NONE)

        match self.game_function_choice:
            case GameFunction.YUHUN:
                YuHun.description()
                set_stack(StackedWidgetIndex.YUHUN)
                card = advanced_stack.yuhun_card
                card.mode_team_button.setEnabled(True)
                card.mode_single_button.setEnabled(True)
                card.mode_team_button.setChecked(True)
                card.driver_no_button.setChecked(True)
                card.passengers_2_button.setEnabled(True)
                card.passengers_3_button.setEnabled(True)
                card.passengers_2_button.setChecked(True)

            case GameFunction.YONGSHENGZHIHAI:
                YongShengZhiHai.description()
                set_stack(StackedWidgetIndex.YUHUN)
                basic_group.set_number_spinbox_value(30)
                card = advanced_stack.yuhun_card
                card.mode_team_button.setEnabled(True)
                card.mode_single_button.setEnabled(True)
                card.mode_team_button.setChecked(True)
                card.driver_no_button.setChecked(True)
                # 组队最多2人
                card.passengers_2_button.setChecked(True)
                card.passengers_2_button.setEnabled(False)
                card.passengers_3_button.setEnabled(False)

            case GameFunction.YEYUANHUO:
                YeYuanHuo.description()

            case GameFunction.YULING:
                YuLing.description()
                basic_group.set_number_spinbox_value(1, 1, 400)  # 桌面版上限300

            case GameFunction.GERENTUPO:
                JieJieTuPoGeRen.description()
                set_stack(StackedWidgetIndex.JIEJIETUPO)
                basic_group.set_number_spinbox_value(0, 0, 30)
                card = advanced_stack.jiejietupo_card
                card.mode_level.setChecked(True)
                card.fail_checkbox.setChecked(True)

            case GameFunction.LIAOTUPO:
                times = JieJieTuPoYinYangLiao.description()
                basic_group.set_number_spinbox_value(times, 1, 200)
                set_stack(StackedWidgetIndex.LIAOTUPO)

            case GameFunction.DAOGUANTUPO:
                DaoGuanTuPo.description()
                set_stack(StackedWidgetIndex.DAOGUANTUPO)

            case GameFunction.ZHAOHUAN:
                ZhaoHuan.description()

            case GameFunction.BAIGUIYEXING:
                BaiGuiYeXing.description()
                set_stack(StackedWidgetIndex.BAIGUIYEXING)

            case GameFunction.HUODONG:
                HuoDong.description()
                basic_group.set_number_spinbox_value(1, 1, 9999)

            case GameFunction.RILUN:
                RiLun.description()
                set_stack(StackedWidgetIndex.YUHUN)
                basic_group.set_number_spinbox_value(50)
                card = advanced_stack.yuhun_card
                card.mode_team_button.setEnabled(True)
                card.mode_single_button.setEnabled(True)
                card.mode_team_button.setChecked(True)
                card.driver_no_button.setChecked(True)
                card.passengers_2_button.setEnabled(True)
                card.passengers_3_button.setEnabled(True)
                card.passengers_2_button.setChecked(True)

            case GameFunction.TANSUO:
                TanSuo.description()
                set_stack(StackedWidgetIndex.TANSUO)

            case GameFunction.QILING:
                QiLing.description()
                set_stack(StackedWidgetIndex.QILING)
                basic_group.number_spinbox.setEnabled(False)
                advanced_stack.qiling_card.tancha_spinbox.setMaximum(999)

            case GameFunction.JUEXING:
                JueXing.description()

            case GameFunction.LIUDAOZHIMEN:
                LiuDaoZhiMen.description()

            case GameFunction.DOUJI:
                DouJi.description()

            case GameFunction.YINGJIESHILIAN:
                set_stack(StackedWidgetIndex.YINGJIESHILIAN)
                self.buttonGroup_yingjieshilian_handle()

            case GameFunction.HUIJUAN:
                set_stack(StackedWidgetIndex.HUIJUAN)
                HuiJuan.description()
                # basic_group.number_spinbox.setEnabled(False)
                card = advanced_stack.huijuan_card
                card.mode_level.setChecked(True)
                card.fail_checkbox.setChecked(True)
                card.mode_refresh.setChecked(False)

            case GameFunction.MIWEN:
                set_stack(StackedWidgetIndex.MIWEN)
                basic_group.set_number_spinbox_value(10, 1, 10)
                MiWen.description()

            case GameFunction.XIAJIANANYU:
                set_stack(StackedWidgetIndex.XIAJIANANYU)
                basic_group.number_spinbox.setEnabled(False)
                XiaJianAnYu.description()

    def _app_start(self):
        # 没有选功能前禁止通过快捷键启动程序
        if self.homeInterface.basic_group.func_combobox.currentIndex() == -1:
            logger.ui_error("请选择功能")
            return

        selected_number: int = self.homeInterface.basic_group.number_spinbox.value()
        self.homeInterface.output_info_group.progress_text.clear()
        self.is_fighting(True)

        advanced_stack = self.homeInterface.advanced_stack

        match self.game_function_choice:
            case GameFunction.YUHUN:
                card = advanced_stack.yuhun_card
                temp_pop = card.temporary_popup_checkbox.isChecked()
                if card.mode_group.checkedButton() == card.mode_team_button:
                    driver = card.driver_group.checkedButton() == card.driver_yes_button
                    passengers = int(card.passengers_group.checkedButton().text())
                    YuHunTeam(
                        n=selected_number,
                        flag_driver=driver,
                        flag_passengers=passengers,
                        temp_pop=temp_pop,
                    ).task_start()
                else:
                    YuHunSingle(n=selected_number, temp_pop=temp_pop).task_start()

            case GameFunction.YONGSHENGZHIHAI:
                card = advanced_stack.yuhun_card
                temp_pop = card.temporary_popup_checkbox.isChecked()
                if card.mode_group.checkedButton() == card.mode_team_button:
                    driver = card.driver_group.checkedButton() == card.driver_yes_button
                    YongShengZhiHaiTeam(n=selected_number, flag_driver=driver).task_start()
                else:
                    YongShengZhiHaiSingle(n=selected_number, temp_pop=temp_pop).task_start()

            case GameFunction.YEYUANHUO:
                YeYuanHuo(n=selected_number).task_start()

            case GameFunction.YULING:
                YuLing(n=selected_number).task_start()

            case GameFunction.GERENTUPO:
                flag_refresh_need: int = 0
                current_level = target_level = 57
                card = advanced_stack.jiejietupo_card
                if card.mode_group.checkedButton() == card.mode_level:
                    current_level = int(card.current_combobox.currentText())
                    target_level = int(card.target_combobox.currentText())
                else:
                    flag_refresh_need = 3  # 3胜
                JieJieTuPoGeRen(
                    n=selected_number,
                    flag_refresh_rule=flag_refresh_need,
                    flag_current_level=current_level,
                    flag_target_level=target_level,
                    flag_first_round_failure=card.fail_checkbox.isChecked(),
                ).task_start()

            case GameFunction.LIAOTUPO:
                card = advanced_stack.liaotupo_card
                JieJieTuPoYinYangLiao(
                    n=selected_number,
                    process_threshold=card.process_slider.value(),
                ).task_start()

            case GameFunction.DAOGUANTUPO:
                card = advanced_stack.daoguantupo_card
                DaoGuanTuPo(
                    n=selected_number,
                    flag_guanzhan=card.checkbox.isChecked(),
                    flag_screenshot=card.screenshot_checkbox.isChecked(),
                ).task_start()

            case GameFunction.ZHAOHUAN:
                ZhaoHuan(n=selected_number).task_start()

            case GameFunction.BAIGUIYEXING:
                card = advanced_stack.baiguiyexing_card
                BaiGuiYeXing(
                    n=selected_number,
                    flag_screenshot=card.screenshot_checkbox.isChecked(),
                ).task_start()

            case GameFunction.HUODONG:
                HuoDong(n=selected_number).task_start()

            case GameFunction.RILUN:
                card = advanced_stack.yuhun_card
                if card.mode_group.checkedButton() == card.mode_team_button:
                    driver = card.driver_group.checkedButton() == card.driver_yes_button
                    passengers = int(card.passengers_group.checkedButton().text())
                    RiLunTeam(
                        n=selected_number,
                        flag_driver=driver,
                        flag_passengers=passengers,
                    ).task_start()
                else:
                    RiLunSingle(n=selected_number).task_start()

            case GameFunction.TANSUO:
                card = advanced_stack.tansuo_card
                has_temp_pop = card.temporary_popup_checkbox.isChecked()
                TanSuo(n=selected_number, temp_pop=has_temp_pop).task_start()

            case GameFunction.QILING:
                card = advanced_stack.qiling_card
                _tancha = card.tancha_checkbox.isChecked()
                tancha_times = card.tancha_spinbox.value()
                _jieqi = card.jieqi_checkbox.isChecked()
                stone_pokemon = card.jieqi_stone_combobox.currentText()
                stone_numbers = card.jieqi_stone_spinbox.value()
                QiLing(
                    n=tancha_times,
                    if_tancha=_tancha,
                    if_jieqi=_jieqi,
                    stone_pokemon=stone_pokemon,
                    stone_numbers=stone_numbers,
                ).task_start()

            case GameFunction.JUEXING:
                JueXing(n=selected_number).task_start()

            case GameFunction.LIUDAOZHIMEN:
                LiuDaoZhiMen(n=selected_number).task_start()

            case GameFunction.DOUJI:
                DouJi(n=selected_number).task_start()

            case GameFunction.YINGJIESHILIAN:
                card = advanced_stack.yingjieshilian_card
                yingjie = card.combobox.currentText()
                if card.button_group.checkedButton() == card.skill_button:
                    YingJieShiLianSkill(yingjie, n=selected_number).task_start()
                else:
                    YingJieShiLianExp(yingjie, n=selected_number).task_start()

            case GameFunction.HUIJUAN:
                card = advanced_stack.huijuan_card
                flag_refresh_need: int = 0
                current_level = target_level = 57
                if card.mode_group.checkedButton() == card.mode_level:
                    current_level = int(card.current_combobox.currentText())
                    target_level = int(card.target_combobox.currentText())
                else:
                    flag_refresh_need = 3
                has_temp_pop = card.temporary_popup_checkbox.isChecked()
                HuiJuan(
                    n=selected_number,
                    loop_count=card.tansuo_count_spinbox.value(),
                    flag_refresh_rule=flag_refresh_need,
                    flag_current_level=current_level,
                    flag_target_level=target_level,
                    flag_first_round_failure=card.fail_checkbox.isChecked(),
                    has_temp_pop=has_temp_pop,
                ).task_start()

            case GameFunction.MIWEN:
                card = advanced_stack.miwen_card
                mode = MiWenMode(card.combobox.currentText())
                MiWen(n=selected_number, mode=mode).task_start()

            case GameFunction.XIAJIANANYU:
                card = advanced_stack.xiajiananyu_card
                mode = XiaJianAnYuMode(card.combobox.currentText())
                XiaJianAnYu(
                    mode=mode,
                    flag_auto_exit=card.auto_exit_checkbox.isChecked(),
                    auto_exit_time=card.auto_exit_spinbox.value(),
                ).task_start()

    def _app_stop(self):
        event_thread.set()
        logger.ui("停止中，请稍候")

    def app_running(self):
        if not self.homeInterface.button_status.is_start():
            event_thread.clear()
            self._app_start()
        else:
            self._app_stop()

    def is_fighting(self, flag: bool):
        """程序是否运行中，启用/禁用其他控件"""
        if flag:
            self.homeInterface.button_status.start()
        else:
            self.homeInterface.button_status.stop()

    def buttonGroup_yingjieshilian_handle(self):
        card = self.homeInterface.advanced_stack.yingjieshilian_card
        flag = card.button_group.checkedButton() == card.skill_button
        if flag:
            self.homeInterface.basic_group.set_number_spinbox_value(50, 0, 999)
            YingJieShiLianSkill.description()
        else:
            self.homeInterface.basic_group.set_number_spinbox_value(1, 0, 999)
            YingJieShiLianExp.description()

    def refresh_window_list(self, game_window_list: list[GameWindow]):
        """刷新窗口列表

        Args:
            game_window_list (list[GameWindow]): 窗口句柄列表
        """
        combobox = self.windowManagerInterface.comboBox
        combobox.clear()
        if game_window_list:
            for item in game_window_list:
                combobox.addItem(item.label, userData=item.handle)  # 存储窗口句柄
            combobox.setCurrentIndex(0)

            logger.info(f"刷新窗口列表，当前窗口数量：{len(game_window_list)}")
        else:
            logger.info("刷新窗口列表，当前窗口数量：0")

        self.windowManagerInterface.comboBox.setEnabled(len(game_window_list) > 0)
        self.windowManagerInterface.preview_button.setEnabled(len(game_window_list) > 0)
        self.windowManagerInterface.apply_button.setEnabled(len(game_window_list) > 0)
        self.windowManagerInterface.resize_button.setEnabled(len(game_window_list) > 0)

    def _update_screen_resolution_handle(self):
        """更新屏幕分辨率显示"""
        self.windowManagerInterface.update_screen_resolution(SCREEN_SIZE[0], SCREEN_SIZE[1])

    def debug_preview_handle(self, image: Image.Image, title: str):
        """显示匹配结果预览（debug 模式）

        Args:
            image (Image.Image): 待预览图像（RGB）
            title (str): 标题
        """
        if self.debug_preview_window is None:
            self.debug_preview_window = DebugPreviewWindow()
            self.sub_windows.append(self.debug_preview_window)
        self.debug_preview_window.show_image(image, title)

    def preview_window(self):
        """预览选中的窗口"""
        widget = self.windowManagerInterface
        data = widget.comboBox.currentData()
        if data and int(data):
            handle = int(data)
            logger.info(f"当前窗口：{handle}")
            image = ScreenShot(handle=handle).get_image()
            if image is None:
                logger.ui_error("窗口预览失败：截图不可用")
                return
            qimage = ImageQt.ImageQt(image)
            pixmap = QPixmap.fromImage(qimage)
            # 缩放图像以适应预览区域
            scaled_pixmap = pixmap.scaled(
                widget.preview_image.width(),
                widget.preview_image.height(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            widget.preview_image.setPixmap(scaled_pixmap)
            widget.update_capture_size_label(f"{image.size[0]} X {image.size[1]}")
            widget.update_capture_time_label(f"{datetime.now().astimezone().strftime('%H:%M:%S.%f')[:-3]}")

            logger.info(f"预览窗口：{handle}")
        else:
            logger.warning("未选中窗口")
            signal_manager.main.message_box_requested.emit(MessageBoxPayload.error("未选中窗口"))

    def apply_selected_window(self):
        """应用选中的窗口"""
        widget = self.windowManagerInterface
        data = widget.comboBox.currentData()
        if data and int(data):
            handle = int(data)
            window_manager.force_update(handle)
            logger.info(f"应用选中的窗口：{handle}")
        else:
            logger.warning("未选中窗口")
            signal_manager.main.message_box_requested.emit(MessageBoxPayload.error("未选中窗口"))

    def resize_window_handle(self):
        """主动缩放当前游戏窗口（支持自定义宽高）"""
        current = window_manager.current
        if not current:
            logger.ui_error("请先获取游戏窗口")
            return
        current_width = int(getattr(current, "content_width", 0) or current.client_width)
        current_height = int(getattr(current, "content_height", 0) or current.client_height)
        dialog = ResizeWindowDialog(
            self.windowManagerInterface,
            window_label=self.windowManagerInterface.comboBox.currentText(),
            width=current_width,
            height=current_height,
        )
        if dialog.exec():
            width, height = dialog.values()
            window_manager.resize_window(width, height)

    def app_restart_handle(self):
        Restart().app_restart()

    def closeEvent(self, event):
        """关闭程序事件"""
        # 清理线程
        self.key_listener.stop()
        global_task.stop()

        # 清空调试预览截图
        clear_debug_screenshot_dir()

        with suppress(Exception):
            logger.info("[EXIT]")

        super().closeEvent(event)

    def show_announcement_window(self, announcements: list[dict]):
        self.open_sub_window(AnnouncementWindow(announcements))

    def show_update_record_window(self):
        self.open_sub_window(UpdateRecordWindow())

    def show_update_new_version_window(self):
        window = self.update_new_version_window
        if window is not None:
            # 同一版本直接唤起已有窗口，避免重复弹窗
            if window.isVisible() and self.update_new_version_window_version == update_manager.new_version:
                window.show()
                window.raise_()
                window.activateWindow()
                return
            window.close()

        window = UpdateNewVersionWidget()
        window.destroyed.connect(lambda *_, w=window: self._on_update_new_version_window_destroyed(w))
        self.update_new_version_window = self.open_sub_window(window)
        self.update_new_version_window_version = update_manager.new_version

    def _on_update_new_version_window_destroyed(self, window: UpdateNewVersionWidget):
        """更新窗口销毁后清理引用，避免误清后续新建的窗口"""
        if self.update_new_version_window is window:
            self.update_new_version_window = None
            self.update_new_version_window_version = None
