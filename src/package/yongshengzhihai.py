from ..utils.adapter import Mouse
from ..utils.decorator import log_function_call
from ..utils.event import event_thread
from ..utils.exception import GUIStopException
from ..utils.function import finish_random_left_right, sleep
from ..utils.image import RuleImage, check_image_once
from ..utils.log import logger
from ..utils.ocr_engine import RuleOcr
from .base_package import BasePackage


class YongShengZhiHai(BasePackage):
    """永生之海副本"""

    scene_name = "永生之海副本"
    resource_path = "yongshengzhihai"
    resource_list = (
        "title_team",  # 组队界面
        "passenger",  # 队员
        "start_team",  # 组队挑战
    )

    @log_function_call
    def __init__(self, n: int = 0) -> None:
        super().__init__(n)

    @staticmethod
    def description() -> None:
        logger.ui("已适配组队/单人永生之海，默认30次")
        logger.ui("单人模式请在挑战界面等待，自动识别挑战按钮与结算界面")

    def load_asset(self):
        self.IMAGE_TITLE = self.get_image_asset("title")
        self.IMAGE_PASSENGER = self.get_image_asset("passenger")
        self.IMAGE_START_TEAM = self.get_image_asset("start_team")

    @log_function_call
    def start(self) -> None:
        """挑战"""
        logger.ui("开始挑战")
        if isinstance(self, YongShengZhiHaiTeam):
            self.check_click(self.IMAGE_START_TEAM, timeout=3)
        else:
            self.check_click(self.global_assets.IMAGE_START_SINGLE, timeout=3)


class YongShengZhiHaiTeam(YongShengZhiHai):
    """组队永生之海副本"""

    scene_name = "组队永生之海副本"
    resource_list = (
        "title_team",  # 组队界面
        "start_team",  # 组队挑战
    )

    @log_function_call
    def __init__(
        self,
        n: int = 0,
        flag_driver: bool = False,
        flag_drop_statistics: bool = False,
    ) -> None:
        """
        组队永生之海副本

        参数:
            n (int): 次数，默认0次

            flag_driver (bool): 是否司机，默认否

            flag_drop_statistics (bool): 是否开启掉落统计，默认否
        """
        super().__init__(n)
        self.flag_driver: bool = flag_driver  # 是否为司机（默认否）
        self.flag_drop_statistics: bool = flag_drop_statistics  # 是否开启掉落统计

    @log_function_call
    def wait_passengers_on_position(self) -> bool:
        """队员就位"""
        logger.ui("等待队员")
        while True:
            if bool(event_thread):
                raise GUIStopException

            if not RuleImage(self.IMAGE_PASSENGER).match():
                logger.ui("队员就位")
                return True

            self.sleep_interval()

    @log_function_call
    def check_fighting(self):
        """判断是否在战斗中"""
        flag: bool = False
        result = RuleOcr().get_raw_result()
        for item in result:
            # 点击屏幕继续 是兜底方案
            if item.text in ["自动", "特殊机制", "点击屏幕继续"]:
                logger.info(f"keyword: {item.text}")
                flag = True
                break

        if flag:
            if self.msg_fighting:
                logger.ui("自动战斗中")
                self.msg_fighting = False

            self.wait_finish()
            self.done()
            self.msg_title = False
            sleep()

        if self.msg_title:
            self.title_error_msg()
            self.msg_title = False

    @log_function_call
    def wait_finish(self):
        """
        结束

        掉落物大体分为2种情况：

        1.正常情况，达摩蛋能被识别

        2.掉落过多情况（指神罚一排紫蛇皮），达摩蛋被遮挡，此时贪吃鬼必定（可能）出现
        """
        _flag_screenshot = True
        _flag_first = True
        self.check_result()
        sleep(0.4, 0.8)
        # 结算
        finish_random_left_right(is_multiple_drops_x=True)
        Mouse.click(wait=0.5)

        while True:
            if bool(event_thread):
                raise GUIStopException

            # 检测到任一图像
            result = check_image_once(
                [
                    self.global_assets.IMAGE_FINISH,
                    self.global_assets.IMAGE_TANCHIGUI,
                ]
            )

            # 直到第一次识别到
            if _flag_first and result is None:
                continue

            if result:
                logger.info(f"current scene: {result.name}")
                if _flag_screenshot and self.flag_drop_statistics:
                    self.screenshot()
                    _flag_screenshot = False
                Mouse.click()
                _flag_first = False
                sleep(0.6, 1)

            # 所有图像都未检测到，退出循环
            else:
                logger.ui("结束")
                return

    def run(self):
        self.msg_title: bool = True  # 标题消息
        self.msg_fighting: bool = True  # 自动战斗中消息

        self.current_asset_list = [
            self.IMAGE_TITLE,
            self.global_assets.IMAGE_ACCEPT_INVITATION,
        ]

        if self.flag_driver:
            self.current_asset_list.append(self.global_assets.IMAGE_START_TEAM)

        while self.n < self.max:
            if bool(event_thread):
                raise GUIStopException

            self.msg_fighting = True
            result = check_image_once(self.current_asset_list)
            if result is None:
                self.check_fighting()
                continue

            match result.name:
                case self.IMAGE_TITLE.name:
                    logger.ui("组队界面准备中")
                    if self.flag_driver:
                        self.wait_passengers_on_position()
                        sleep(1.5)
                        self.start()
                    sleep()
                    self.msg_title = False

                case self.global_assets.IMAGE_ACCEPT_INVITATION.name:
                    logger.ui("接受邀请")
                    Mouse.click(result.center_point())
                    sleep()

                case _:
                    if self.msg_title:
                        self.title_error_msg()
                        self.msg_title = False


class YongShengZhiHaiSingle(YongShengZhiHai):
    """单人永生之海副本"""

    scene_name = "单人永生之海副本"
    resource_list = ()

    @log_function_call
    def __init__(
        self,
        n: int = 0,
        flag_drop_statistics: bool = False,
        temp_pop: bool = False,
    ) -> None:
        super().__init__(n)
        self.flag_drop_statistics: bool = flag_drop_statistics
        self.has_temp_pop: bool = temp_pop
        if self.has_temp_pop:
            logger.ui("开启临时弹窗关闭功能")

    @log_function_call
    def check_fighting(self) -> None:
        """判断是否在战斗中"""
        flag: bool = False
        result = RuleOcr().get_raw_result()
        for item in result:
            if item.text in ["自动", "特殊机制", "点击屏幕继续"]:
                logger.info(f"keyword: {item.text}")
                flag = True
                break

        if flag and self.msg_fighting:
            logger.ui("自动战斗中")
            self.msg_fighting = False

        if self.msg_title:
            self.title_error_msg()
            self.msg_title = False

    @log_function_call
    def handle_finish(self, flag_soul_overflow: bool) -> bool:
        """处理结算界面，持续点击直到结算图标消失，避免重复计数"""
        _flag_screenshot = True
        if flag_soul_overflow:
            sleep(1)
        if self.check_click(self.global_assets.IMAGE_SOUL_OVERFLOW, timeout=2, duration=0.75):
            logger.ui_warn("御魂上限")
            flag_soul_overflow = True

        finish_random_left_right(is_multiple_drops_x=True)
        Mouse.click(wait=0.5)

        finish_assets = [
            self.global_assets.IMAGE_SOUL_OVERFLOW,
            self.global_assets.IMAGE_FINISH,
            self.global_assets.IMAGE_TANCHIGUI,
        ]
        if self.has_temp_pop:
            finish_assets.insert(1, self.global_assets.IMAGE_TEMP_POP)

        while True:
            if bool(event_thread):
                raise GUIStopException

            result = check_image_once(finish_assets)
            if result is None:
                logger.ui("结束")
                return flag_soul_overflow

            logger.info(f"current scene: {result.name}")
            if result.name == self.global_assets.IMAGE_TEMP_POP.name:
                logger.ui("关闭临时弹窗")
            if result.name == self.global_assets.IMAGE_SOUL_OVERFLOW.name:
                self.soul_overflow_warn_msg()
                Mouse.click(result.center_point(), duration=0.75)
                flag_soul_overflow = True
            else:
                if _flag_screenshot and self.flag_drop_statistics:
                    self.screenshot()
                    _flag_screenshot = False
                Mouse.click()
            sleep(0.6, 1)

    def run(self) -> None:
        self.msg_title: bool = True  # 标题消息
        self.msg_fighting: bool = True  # 自动战斗中消息
        flag_soul_overflow: bool = False  # 御魂上限标志

        self.current_asset_list = [
            self.global_assets.IMAGE_START_SINGLE,
            self.global_assets.IMAGE_FINISH,
            self.global_assets.IMAGE_TANCHIGUI,
        ]
        self.current_asset_list.extend(self.global_assets.ALL_VICTORY_IMAGES)
        self.current_asset_list.extend(self.global_assets.ALL_FAIL_IMAGES)
        self.current_asset_list.append(self.global_assets.IMAGE_SOUL_OVERFLOW)

        if self.has_temp_pop:
            self.current_asset_list.append(self.global_assets.IMAGE_TEMP_POP)

        while self.n < self.max:
            if bool(event_thread):
                raise GUIStopException

            result = check_image_once(self.current_asset_list)
            if result is None:
                self.check_fighting()
                continue

            match result.name:
                case self.global_assets.IMAGE_START_SINGLE.name:
                    logger.ui("开始挑战")
                    Mouse.click(result.center_point())
                    self.msg_title = False
                    self.msg_fighting = True
                    sleep(2)

                case name if name in self.global_assets.ALL_FAIL_NAMES:
                    logger.ui_warn(
                        f"失败{('（' + result.description + '）') if result.description else ''}，需要手动处理"
                    )
                    break

                case self.global_assets.IMAGE_TEMP_POP.name:
                    logger.ui("关闭临时弹窗")
                    finish_random_left_right()
                    sleep()

                case name if name in self.global_assets.ALL_VICTORY_NAMES:
                    logger.ui(f"胜利{('（' + result.description + '）') if result.description else ''}")
                    sleep()  # 等待结算

                case self.global_assets.IMAGE_FINISH.name | self.global_assets.IMAGE_TANCHIGUI.name:
                    flag_soul_overflow = self.handle_finish(flag_soul_overflow)
                    self.done()
                    self.msg_fighting = True
                    sleep(2)  # 等待返回挑战界面

                case self.global_assets.IMAGE_SOUL_OVERFLOW.name:  # 正常情况下会在结束界面点击，这是备用方案
                    logger.ui_warn("御魂上限")
                    Mouse.click(result.center_point(), duration=0.75)
                    flag_soul_overflow = True

                case _:
                    if self.msg_title:
                        self.title_error_msg()
                        self.msg_title = False
