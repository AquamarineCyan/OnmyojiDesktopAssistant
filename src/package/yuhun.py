from ..utils.adapter import Mouse
from ..utils.config import GameLanguage, config
from ..utils.decorator import log_function_call
from ..utils.event import event_thread
from ..utils.exception import GUIStopException
from ..utils.function import finish_random_left_right, sleep
from ..utils.image import check_image_once
from ..utils.log import logger
from ..utils.ocr_engine import RuleOcr
from .base_package import BasePackage


class YuHun(BasePackage):
    """御魂副本"""

    scene_name = "御魂副本"
    resource_path = "yuhun"
    resource_list = (
        "title_10",  # 魂十
        "title_11",  # 魂土
        "title_12",  # 神罚
        # "xiezhanduiwu",  # 组队界面
        # "passenger_2",  # 队员2
        # "passenger_3",  # 队员3
        # "start_team",  # 组队挑战
        # "start_single",  # 单人挑战
        "finish_2000",  # 结束达摩蛋-鎏金圣域
        "finish_damage",  # 结束特征图像
        "finish_damage_2000",  # 结束特征图像-鎏金圣域
    )

    @log_function_call
    def __init__(self, n: int = 0) -> None:
        super().__init__(n)
        if config.user.game_language == GameLanguage.CN:
            self.ocr_auto = "自动"
        elif config.user.game_language == GameLanguage.JA:
            self.ocr_auto = "自動"
        logger.info(f"当前游戏语言: {config.user.game_language}")
        logger.info(f"当前OCR自动战斗关键字: {self.ocr_auto}")

    @staticmethod
    def description() -> None:
        logger.ui("已适配组队/单人 魂十、魂土、神罚副本")
        logger.ui("司机请在组队界面等待")
        logger.ui_warn("第一次战斗结束会有邀请队友弹窗，需手动勾选“默认邀请队友”")
        logger.ui("取消勾选游戏内设置-交互-战斗结算个性化")

    def load_asset(self):
        self.IMAGE_FINISH_2000 = self.get_image_asset("finish_2000")
        self.IMAGE_FINISH_DAMAGE = self.get_image_asset("finish_damage")
        self.IMAGE_FINISH_DAMAGE_2000 = self.get_image_asset("finish_damage_2000")
        self.IMAGE_TITLE_10 = self.get_image_asset("title_10")
        self.IMAGE_TITLE_11 = self.get_image_asset("title_11")
        self.IMAGE_TITLE_12 = self.get_image_asset("title_12")

    @log_function_call
    def start(self) -> None:
        """挑战"""
        logger.ui("开始挑战")
        if isinstance(self, YuHunTeam):
            self.check_click(self.global_assets.IMAGE_START_TEAM, timeout=3)
        elif isinstance(self, YuHunSingle):
            self.check_click(self.global_assets.IMAGE_START_SINGLE, timeout=3)


class YuHunTeam(YuHun):
    """组队御魂副本"""

    scene_name = "组队御魂副本"
    resource_list = (  # 资源列表
        # "xiezhanduiwu",  # 组队界面
        # "passenger_2",  # 队员2
        # "passenger_3",  # 队员3
        # "start_team",  # 组队挑战
        "finish_damage",  # 结束特征图像
        "finish_damage_2000",  # 结束特征图像-鎏金圣域
        "accept_invitation",  # 接受邀请
    )

    @log_function_call
    def __init__(
        self,
        n: int = 0,
        flag_driver: bool = False,
        flag_passengers: int = 2,
        flag_drop_statistics: bool = False,
        temp_pop: bool = False,
    ) -> None:
        super().__init__(n)
        """组队御魂副本

        参数:
            n (int): 次数，默认0次
            flag_driver (bool): 是否司机，默认否
            flag_passengers (int): 组队人数，默认2人
            flag_drop_statistics (bool): 是否开启掉落统计，默认否
        """
        self.flag_driver: bool = flag_driver  # 是否为司机（默认否）
        self.flag_passengers: int = flag_passengers  # 组队人数
        self.flag_drop_statistics: bool = flag_drop_statistics  # 是否开启掉落统计
        self.has_temp_pop: bool = temp_pop  # 是否有临时弹窗
        if self.has_temp_pop:
            logger.ui("开启临时弹窗关闭功能")

    @log_function_call
    def check_fighting(self):
        """判断是否在战斗中"""
        flag: bool = False
        result = RuleOcr().get_raw_result()
        for item in result:
            # 点击屏幕继续 是兜底方案
            if item.text == self.ocr_auto or "上限" in item.text or item.text == "点击屏幕继续":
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
            sleep(0.4, 0.8)

        if self.msg_title:
            self.title_error_msg()
            self.msg_title = False

    @log_function_call
    def wait_finish(self):
        """等待结束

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
            assest_list = [
                self.global_assets.IMAGE_SOUL_OVERFLOW,  # 必须优先级最高
                self.global_assets.IMAGE_TANCHIGUI,
                self.global_assets.IMAGE_FINISH,
                self.IMAGE_FINISH_2000,
                self.IMAGE_FINISH_DAMAGE_2000,
            ]
            if self.has_temp_pop:
                assest_list.insert(1, self.global_assets.IMAGE_TEMP_POP)
            result = check_image_once(assest_list)

            # 直到第一次识别到
            if _flag_first and result is None:
                continue

            if result:
                logger.info(f"current scene: {result.name}")

                if result.name == self.global_assets.IMAGE_TEMP_POP.name:
                    logger.ui("关闭临时弹窗")

                if result.name == self.global_assets.IMAGE_SOUL_OVERFLOW.name:
                    self.soul_overflow_warn_msg()
                    Mouse.click(result.center_point())

                if _flag_screenshot and self.flag_drop_statistics:
                    self.screenshot()
                    _flag_screenshot = False
                Mouse.click()
                _flag_first = False
                sleep(0.35, 0.65)

            # 所有图像都未检测到，退出循环
            else:
                logger.ui("结束")
                return

    def run(self):
        self.msg_title: bool = True  # 标题消息
        self.msg_fighting: bool = True  # 自动战斗中消息

        self.current_asset_list = [
            self.global_assets.IMAGE_XIEZHANDUIWU,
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
                case self.global_assets.IMAGE_XIEZHANDUIWU.name:
                    logger.ui_hint("组队界面准备中")
                    if self.flag_driver:
                        self.wait_passengers_on_position(self.flag_passengers)
                        sleep(0.6, 1.0)
                        self.start()
                    sleep(0.4, 0.8)
                    self.msg_title = False

                case self.global_assets.IMAGE_ACCEPT_INVITATION.name:
                    logger.ui("接受邀请")
                    Mouse.click(result.center_point())

                case _:
                    if self.msg_title:
                        self.title_error_msg()
                        self.msg_title = False


class YuHunSingle(YuHun):
    """单人御魂副本"""

    scene_name = "单人御魂副本"
    resource_list = (
        "title_10",  # 魂十
        "title_11",  # 魂土
        "title_12",  # 神罚
        "finish_2000",  # 结束达摩蛋-鎏金圣域
    )

    @log_function_call
    def __init__(self, n: int = 0, flag_drop_statistics: bool = False, temp_pop: bool = False):
        super().__init__(n)
        """单人御魂副本

        参数:
            n (int): 次数，默认0次
            flag_drop_statistics (bool): 是否开启掉落统计，默认否
        """
        self.flag_drop_statistics: bool = flag_drop_statistics  # 是否开启掉落统计
        self.has_temp_pop = temp_pop  # 是否开启临时弹窗关闭功能

    @log_function_call
    def check_fighting(self):
        """判断是否在战斗中"""
        flag: bool = False
        result = RuleOcr().get_raw_result()
        for item in result:
            # 点击屏幕继续 是兜底方案
            if item.text == self.ocr_auto or "上限" in item.text or item.text == "点击屏幕继续":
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
        if flag_soul_overflow:
            sleep(0.5, 0.9)
        if self.check_click(self.global_assets.IMAGE_SOUL_OVERFLOW, timeout=0.4, duration=0.75):
            logger.ui_warn("御魂上限")
            flag_soul_overflow = True

        finish_random_left_right()
        sleep(0.4, 0.7)

        finish_assets = [
            self.global_assets.IMAGE_SOUL_OVERFLOW,
            self.global_assets.IMAGE_FINISH,
            self.IMAGE_FINISH_2000,
        ]
        if self.has_temp_pop:
            finish_assets.insert(1, self.global_assets.IMAGE_TEMP_POP)

        while True:
            if bool(event_thread):
                raise GUIStopException

            result = check_image_once(finish_assets)
            if result is None:
                return flag_soul_overflow

            logger.info(f"current scene: {result.name}")
            if result.name == self.global_assets.IMAGE_TEMP_POP.name:
                logger.ui("关闭临时弹窗")
                finish_random_left_right()
            elif result.name == self.global_assets.IMAGE_SOUL_OVERFLOW.name:
                logger.ui_warn("御魂上限")
                Mouse.click(result.center_point(), duration=0.75)
                flag_soul_overflow = True
            else:
                finish_random_left_right()
            sleep(0.4, 0.7)

    def run(self):
        self.msg_title: bool = True  # 标题消息
        self.msg_fighting: bool = True  # 自动战斗中消息
        flag_soul_overflow: bool = False  # 御魂上限标志

        self.current_asset_list = [
            self.IMAGE_TITLE_10,
            self.IMAGE_TITLE_11,
            self.IMAGE_TITLE_12,
            self.IMAGE_FINISH_2000,
            self.global_assets.IMAGE_START_SINGLE,
            self.global_assets.IMAGE_FINISH,
        ]
        self.current_asset_list.extend(self.global_assets.ALL_VICTORY_IMAGES)
        self.current_asset_list.extend(self.global_assets.ALL_FAIL_IMAGES)
        self.current_asset_list.append(self.global_assets.IMAGE_SOUL_OVERFLOW)

        if self.has_temp_pop:
            self.current_asset_list.append(self.global_assets.IMAGE_TEMP_POP)

        while self.n < self.max:
            if bool(event_thread):
                raise GUIStopException

            self.msg_fighting = True
            result = check_image_once(self.current_asset_list)
            if result is None:
                self.check_fighting()
                continue

            match result.name:
                case self.IMAGE_TITLE_10.name | self.IMAGE_TITLE_11.name | self.IMAGE_TITLE_12.name:
                    match result.name:
                        case self.IMAGE_TITLE_10.name:
                            logger.ui_hint("御魂拾层")
                        case self.IMAGE_TITLE_11.name:
                            logger.ui_hint("御魂悲鸣")
                        case self.IMAGE_TITLE_12.name:
                            logger.ui_hint("御魂神罚")
                    self.start()
                    self.msg_title = False
                    sleep(2)

                case self.global_assets.IMAGE_START_SINGLE.name:  # 一般在上一级case中已经处理
                    logger.ui("开始挑战")
                    Mouse.click(result.center_point())
                    self.msg_title = False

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

                case self.global_assets.IMAGE_FINISH.name | self.IMAGE_FINISH_2000.name:
                    if result.name == self.IMAGE_FINISH_2000.name:
                        logger.ui("结束-鎏金圣域")
                    else:
                        logger.ui("结束")

                    flag_soul_overflow = self.handle_finish(flag_soul_overflow)
                    self.done()
                    self.msg_fighting = False
                    sleep(0.4, 0.8)  # 等待过场图

                case self.global_assets.IMAGE_SOUL_OVERFLOW.name:  # 正常情况下会在结束界面点击，这是备用方案
                    logger.ui_warn("御魂上限")
                    Mouse.click(result.center_point(), duration=0.75)
                    flag_soul_overflow = True

                case _:
                    if self.msg_title:
                        self.title_error_msg()
                        self.msg_title = False
