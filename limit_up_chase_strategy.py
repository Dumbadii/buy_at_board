"""
打板策略（涨停追板）
逻辑：单一股票模式，一次只关注一只股票。当股票涨停且封单量占当日成交量 5%~30%，且非一字板（当日最低价 < 涨停价），立刻全仓买入。
防炸板：买入委托存续期间，每tick检查封单量，若单 tick 下降超过 20%，立即撤单并移除股票池。
每只股票只买一次，今日已买则锁定，次日自动重置。
股票池从 CSV 文件动态读取，文件变更时自动热重载（每5秒检查一次）。
单一股票模式：买入成功后，只订阅该股票用于防炸板监控，其他股票暂停订阅。
"""

from xtquant.xttrader import XtQuantTrader, XtQuantTraderCallback
from xtquant.xttype import StockAccount
from xtquant import xtdata, xtconstant
from datetime import datetime, time, timedelta
import time as time_module
import logging
import math
import csv
import os
from logging.handlers import RotatingFileHandler

# ======================== 配置 ========================
STRATEGY_NAME = "LimitUpChaseStrategy"
ACCOUNT_ID = "8886820512"
QMT_PATH = r"D:\国金证券QMT交易端\userdata_mini"

# 股票池 CSV 文件路径，格式：第一列为股票代码（含表头 code），第二列为名称（可选）
# 示例：
#   code,name
#   600001.SH,浦发银行
#   000001.SZ,平安银行
STOCK_POOL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stock_pool.csv")

# 检查 QMT 路径是否存在
if not os.path.exists(QMT_PATH):
    print(f"警告: QMT 路径不存在: {QMT_PATH}")
    print("请确认 QMT 交易端已安装并正确配置路径")
    # 不中断程序，允许用户手动创建路径

# 封单量占当日成交量的比例范围（5% = 0.05，30% = 0.30）
MIN_SEAL_VOL_RATIO = 0.05
MAX_SEAL_VOL_RATIO = 0.30

# 股票池检查间隔（秒），避免每tick都检查文件
POOL_CHECK_INTERVAL = 5

# 交易时段
TRADING_SESSION_MORNING = (time(9, 30), time(11, 30))
TRADING_SESSION_AFTERNOON = (time(13, 0), time(15, 0))

# 持仓检查间隔（秒）
POSITION_CHECK_INTERVAL = 2  # 从3秒调整为2秒，更快响应持仓变化

# 防炸板：封单量较上一 tick 下降超过此比例时撤单（20% = 0.20）
SEAL_DROP_RATIO = 0.20

# 策略运行状态
class StrategyState:
    CHECK_POSITION = 1      # 步骤1：检查持仓
    SELECT_STOCK = 2        # 步骤2：选股阶段
    MONITOR_ORDER = 3       # 步骤3：监控订单阶段
    FINISHED = 4            # 当日完成

# 持仓检查开始时间（9:25）
POSITION_CHECK_START = time(9, 25)

# 交易时段
TRADING_SESSION_MORNING = (time(9, 30), time(11, 30))
TRADING_SESSION_AFTERNOON = (time(13, 0), time(15, 0))


# ======================== 日志 ========================
def setup_logger(name):
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    for h in logger.handlers[:]:
        logger.removeHandler(h)

    fmt = logging.Formatter(
        '%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG)  # 改为DEBUG级别，确保所有日志都输出
    ch.setFormatter(fmt)

    os.makedirs("qmt_strategy_logs", exist_ok=True)
    fh = RotatingFileHandler(
        f"qmt_strategy_logs/{name}.log",
        maxBytes=100 * 1024 * 1024,
        backupCount=10,
        encoding='utf-8'
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    logger.addHandler(ch)
    logger.addHandler(fh)
    return logger


# ======================== 工具函数 ========================

def is_position_check_time() -> bool:
    """判断是否处于持仓检查时间（9:25起）"""
    now = datetime.now().time()
    return now >= POSITION_CHECK_START

def is_trading_session() -> bool:
    """判断是否处于交易时段"""
    now = datetime.now().time()
    morning_start, morning_end = TRADING_SESSION_MORNING
    afternoon_start, afternoon_end = TRADING_SESSION_AFTERNOON

    return (morning_start <= now <= morning_end) or (afternoon_start <= now <= afternoon_end)

def is_after_market() -> bool:
    """判断是否收盘后（15:00后）"""
    now = datetime.now().time()
    return now > TRADING_SESSION_AFTERNOON[1]
    try:
        positions = self.xt_trader.query_stock_positions(self.account)
        if positions and len(positions) > 0:
            # 返回第一只持仓股票
            return positions[0].stock_code
        return None
    except Exception as e:
        self.logger.error(f"获取持仓失败: {e}")
        return None
def get_limit_up_price(stock_code: str, last_close: float) -> float:
    """
    根据股票代码计算涨停价。
    修改为四舍五入到分：涨停价 = round(昨收 × (1 + 涨幅) × 100) / 100
    """
    code = stock_code.split('.')[0]
    if code.startswith(('83', '92')):
        rate = 0.30
    elif code.startswith(('688', '300', '301')):
        rate = 0.20
    else:
        rate = 0.10
    return round(last_close * (1 + rate) * 100) / 100


def is_trading_time() -> bool:
    """判断当前是否处于交易时段"""
    now = datetime.now().time()
    return time(9, 30) <= now <= time(11, 30) or time(13, 0) <= now <= time(15, 0)


def normalize_stock_code(code: str) -> str:
    """
    将股票代码转换为标准格式（6位数字 + .SZ/.SH）。
    输入可以是：
    - 6位数字（如 000001）
    - 6位数字 + .SZ/.SH（如 000001.SZ）
    - 其他格式会尝试自动识别
    """
    code = code.strip()

    # 如果已经带有后缀，直接返回
    if code.endswith('.SZ') or code.endswith('.SH'):
        return code

    # 如果是6位数字，根据规则添加后缀
    if len(code) == 6 and code.isdigit():
        # 60、68、90开头的是沪市
        if code.startswith(('60', '68', '90')):
            return f"{code}.SH"
        # 00、30开头的是深市
        elif code.startswith(('00', '30')):
            return f"{code}.SZ"
        # 83、87开头的是北交所
        elif code.startswith(('83', '87')):
            return f"{code}.BJ"
        # 其他默认深市
        else:
            return f"{code}.SZ"

    # 如果不是标准格式，尝试提取6位数字
    import re
    match = re.search(r'\d{6}', code)
    if match:
        return normalize_stock_code(match.group())

    # 无法识别，返回原值
    return code

def convert_to_full_code(code: str) -> str:
    """将股票代码转换为带交易所后缀的完整格式"""
    return normalize_stock_code(code)

def get_code_prefix(code: str) -> str:
    """获取股票代码的前6位数字部分"""
    # 移除后缀，返回前6位
    code = code.split('.')[0]
    return code.zfill(6)

def load_stock_pool(filepath: str) -> set:
    """
    从 CSV 文件读取股票池，返回股票代码集合。
    文件须包含表头，第一列列名为 'code'。
    支持6位数字或带后缀的格式，统一转换为带后缀的标准格式。
    忽略空行和以 '#' 开头的注释行。
    """
    stocks = set()
    if not os.path.exists(filepath):
        return stocks
    with open(filepath, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row.get('code', '').strip()
            if code and not code.startswith('#'):
                # 转换为标准格式
                normalized_code = normalize_stock_code(code)
                stocks.add(normalized_code)
    return stocks


# ======================== 策略主类 ========================
class LimitUpChaseStrategy(XtQuantTraderCallback):
    """
    打板策略：
    - 从 CSV 文件动态加载股票池，文件变更时自动热重载
    - 订阅股票池的实时行情推送
    - 每次收到 tick 时判断：涨停 + 封单充足 → 全仓买入
    - 当天已下单的股票不重复操作
    """

    def __init__(self):
        self.logger = setup_logger(STRATEGY_NAME)
        self.account = StockAccount(ACCOUNT_ID)

        # 策略状态
        self.strategy_state = StrategyState.CHECK_POSITION
        self.current_focus_stock = None  # 当前关注的股票
        self.position_check_start_time = None  # 开始检查持仓的时间

        self.xt_trader = XtQuantTrader(QMT_PATH, 456)
        self.xt_trader.register_callback(self)
        self.xt_trader.start()

        # 连接重试机制
        max_retries = 3
        retry_delay = 5
        connected = False

        for i in range(max_retries):
            self.logger.info(f"[连接] 尝试连接交易服务器... (第 {i+1}/{max_retries} 次)")
            self.logger.info(f"[连接] 使用路径: {QMT_PATH}")
            result = self.xt_trader.connect()

            if result == 0:
                connected = True
                self.logger.info("[连接] 连接成功！")
                break
            else:
                self.logger.warning(f"[连接] 连接失败，错误码: {result}")
                if i < max_retries - 1:
                    self.logger.info(f"[连接] {retry_delay} 秒后重试...")
                    time_module.sleep(retry_delay)

        if not connected:
            self.logger.critical(f"[连接] 连接交易服务器失败，已重试 {max_retries} 次")
            self.logger.error("[连接] 请检查：")
            self.logger.error("1. QMT 交易端是否已启动并登录")
            self.logger.error("2. 路径是否正确：{}".format(QMT_PATH))
            self.logger.error("3. 网络连接是否正常")
            self.logger.error("4. 是否有其他程序占用了端口")
            raise ConnectionError(f"连接失败，错误码: {result}")

        self.xt_trader.subscribe(self.account)
        self.logger.info(f"策略初始化完成，账户: {ACCOUNT_ID}")

        # 今日已下单的股票，避免重复打板
        self.ordered_stocks: set = set()

        # 当前关注的单一股票（防炸板专用）
        self._focus_stock: str = None
        self._focus_stock_subscribed: bool = False

        # 防炸板：记录每只股票上一个 tick 的买一封单量（手）
        self._last_bid_vol: dict = {}

        # 动态股票池：当前已订阅的股票代码集合，以及文件最后修改时间
        self._stock_pool: set = set()
        self._pool_file_mtime: float = 0.0
        self._last_pool_check_time: float = 0.0  # 上次检查股票池的时间
        self._last_reset_date: str = datetime.now().strftime('%Y-%m-%d')  # 上次重置日期

        # 订阅序号管理
        self._subscription_seqs: dict = {}  # stock_code -> seq

        # 持仓检查模式标志
        self._position_check_subscribed: bool = False

        # 初始加载并订阅
        self._reload_pool_if_changed()
        # 输出初始股票池状态
        if self._stock_pool:
            self.logger.info(f"[初始化] 当前股票池: {len(self._stock_pool)} 只股票 - {sorted(self._stock_pool)}")
        else:
            self.logger.warning("[初始化] 股票池为空，请添加股票")

        self.logger.info("[系统] 策略已启动，等待9:25开始检查持仓...")

    def _get_pending_order_stock(self) -> str:
        """获取已委托买入但未成交的股票代码
        只检测状态：未报(48)、已报(0)、部成(3)
        """
        try:
            # 查询当日委托
            orders = self.xt_trader.query_stock_orders(self.account, cancelable_only=False)  # False表示查询所有订单
            if orders:
                self.logger.debug(f"[步骤1] 查询到 {len(orders)} 个订单")

                # 订单状态说明：
                # 48: 未报 - 委托已提交但尚未报到交易所
                # 0: 已报 - 委托已报到交易所
                # 3: 部成 - 部分成交

                for order in orders:
                    # 调试：记录所有订单状态
                    self.logger.debug(f"[步骤1] 订单: {order.stock_code} status={order.order_status} type={order.order_type}")

                    # 只检测未报、已报、部成三种状态的买入委托
                    if (order.order_type == xtconstant.STOCK_BUY and
                        order.order_status in (48, 0, 3)):  # 未报、已报、部成
                        self.logger.info(f"[步骤1] 找到未成交买入委托: {order.stock_code} status={order.order_status}")
                        return order.stock_code

                self.logger.debug("[步骤1] 未找到未成交买入委托")
            else:
                self.logger.debug("[步骤1] 没有查询到任何订单")
            return None
        except Exception as e:
            self.logger.error(f"获取未成交委托失败: {e}")
            return None

    def _get_position_stock(self) -> str:
        """获取当前持仓的股票代码（只返回有实际持仓的股票）"""
        try:
            positions = self.xt_trader.query_stock_positions(self.account)
            if positions and len(positions) > 0:
                # 查找有实际持仓的股票（持仓数量 > 0）
                for position in positions:
                    if hasattr(position, 'volume') and position.volume > 0:
                        return position.stock_code
                    elif hasattr(position, 'total_volume') and position.total_volume > 0:
                        return position.stock_code
                    elif hasattr(position, 'market_value') and position.market_value > 0:
                        return position.stock_code
                # 所有持仓数量都为0，视为空仓
                return None
            return None
        except Exception as e:
            self.logger.error(f"获取持仓失败: {e}")
            return None

    def _check_position_change(self) -> bool:
        """检查持仓是否发生变化"""
        try:
            # 获取当前持仓
            positions = self.xt_trader.query_stock_positions(self.account)
            current_position_count = sum(1 for pos in positions if
                                       (hasattr(pos, 'volume') and pos.volume > 0) or
                                       (hasattr(pos, 'total_volume') and pos.total_volume > 0) or
                                       (hasattr(pos, 'market_value') and pos.market_value > 0))

            # 如果没有记录，初始化
            if not hasattr(self, '_last_position_count'):
                self._last_position_count = current_position_count
                return False

            # 检查是否变化
            if current_position_count != self._last_position_count:
                self._last_position_count = current_position_count
                return True
            return False
        except Exception as e:
            self.logger.error(f"检查持仓变化失败: {e}")
            return True  # 出错时认为可能变化了
        """获取当前持仓的股票代码（只返回有实际持仓的股票）"""
        try:
            positions = self.xt_trader.query_stock_positions(self.account)
            if positions and len(positions) > 0:
                # 查找有实际持仓的股票（持仓数量 > 0）
                for position in positions:
                    if hasattr(position, 'volume') and position.volume > 0:
                        return position.stock_code
                    elif hasattr(position, 'total_volume') and position.total_volume > 0:
                        return position.stock_code
                    elif hasattr(position, 'market_value') and position.market_value > 0:
                        return position.stock_code
                # 所有持仓数量都为0，视为空仓
                return None
            return None
        except Exception as e:
            self.logger.error(f"获取持仓失败: {e}")
            return None

    # ---------- 动态股票池 ----------

    def _reload_pool_if_changed(self):
        """检查文件修改时间，有变化则重新加载"""
        # 如果已有关注的股票，暂时不处理股票池更新
        if self._focus_stock:
            return

        try:
            mtime = os.path.getmtime(STOCK_POOL_FILE)
        except FileNotFoundError:
            self.logger.warning(f"股票池文件不存在: {STOCK_POOL_FILE}")
            return

        # 始终记录检查日志（便于调试）
        self.logger.debug(f"[热重载] 检查文件修改时间: {STOCK_POOL_FILE}")

        if mtime == self._pool_file_mtime:
            return  # 文件未变化，跳过

        self.logger.info(f"[热重载] 检测到股票池文件更新，重新加载...")

        # 记录旧股票池
        old_pool = self._stock_pool.copy()

        new_pool = load_stock_pool(STOCK_POOL_FILE)
        added = new_pool - old_pool
        removed = old_pool - new_pool

        self.logger.info(f"[热重载] 旧股票池: {len(old_pool)} 只 - {sorted(old_pool)}")
        self.logger.info(f"[热重载] 新股票池: {len(new_pool)} 只 - {sorted(new_pool)}")

        if added:
            self.logger.info(f"[热重载] 新增股票: {len(added)} 只 - {sorted(added)}")
            for stock_code in added:
                # 只在无关注股票时订阅
                if not self._focus_stock:
                    seq = xtdata.subscribe_quote(stock_code, period='tick', callback=self._on_tick)
                    self._subscription_seqs[stock_code] = seq
                    self.logger.info(f"[热重载] 已订阅: {stock_code} (seq: {seq})")

        if removed:
            self.logger.info(f"[热重载] 移除股票: {len(removed)} 只 - {sorted(removed)}")
            for stock_code in removed:
                # 只在无关注股票时取消订阅
                if not self._focus_stock:
                    seq = self._subscription_seqs.pop(stock_code, None)
                    if seq:
                        xtdata.unsubscribe_quote(seq)
                        # 清理相关缓存
                        self._last_bid_vol.pop(stock_code, None)
                        self.logger.info(f"[热重载] 已取消订阅: {stock_code} (seq: {seq})")

        self._stock_pool = new_pool
        self._pool_file_mtime = mtime

        if added or removed:
            self.logger.info(f"[热重载] 股票池更新完成！当前监控 {len(self._stock_pool)} 只股票: {sorted(self._stock_pool)}")
        else:
            self.logger.info(f"[热重载] 股票池无变化")

    # ---------- 主循环逻辑 ----------

    def run(self):
        """策略主循环"""
        logger = self.logger
        logger.info("========== 策略开始运行 ==========")

        try:
            while True:
                now = datetime.now()
                current_time = now.time()

                # 步骤1：检查持仓（9:25开始）
                if is_position_check_time() and self.strategy_state == StrategyState.CHECK_POSITION:
                    self._step1_check_position()

                # 步骤2：选股阶段（交易时段内）
                elif is_trading_session() and self.strategy_state == StrategyState.SELECT_STOCK:
                    self._step2_select_stock()

                # 步骤3：监控订单阶段
                elif is_trading_session() and self.strategy_state == StrategyState.MONITOR_ORDER:
                    self._step3_monitor_order()

                # 步骤4：收盘后休眠
                elif is_after_market():
                    self._step4_after_market()

                # 非工作时间短暂休眠
                else:
                    time_module.sleep(60)

        except KeyboardInterrupt:
            logger.info("用户手动停止")
        except Exception as e:
            logger.critical(f"策略崩溃: {e}", exc_info=True)
        finally:
            logger.info("========== 策略停止 ==========")

    def _step1_check_position(self):
        """步骤1：检查持仓
        优化：使用更智能的持仓检查机制"""
        if not self.position_check_start_time:
            self.position_check_start_time = datetime.now()
            self.logger.info("[步骤1] 开始检查持仓（9:25起）")

        # 检查持仓是否发生变化
        position_changed = self._check_position_change()
        if position_changed:
            self.logger.info("[步骤1] 检测到持仓可能发生变化，立即检查")

        # 获取持仓
        position_stock = self._get_position_stock()

        # 记录当前状态
        self.logger.info(f"[步骤1] 当前状态: focus_stock={self._focus_stock}, "
                         f"position检查模式: {getattr(self, '_position_check_subscribed', False)}")

        if position_stock:
            self.logger.info(f"[步骤1] 检测到持仓: {position_stock}")
            # 有持仓时取消所有订阅，专注检查持仓
            if hasattr(self, '_position_check_subscribed') and self._position_check_subscribed:
                # 已经在专注检查模式，但检测到变化时立即再次检查
                if position_changed:
                    self.logger.info("[步骤1] 持仓状态变化，立即重新检查")
                else:
                    self.logger.info(f"[步骤1] 持仓检查中，等待 {POSITION_CHECK_INTERVAL} 秒后再次检查...")
                    time_module.sleep(POSITION_CHECK_INTERVAL)
            else:
                # 首次发现持仓，取消所有订阅
                self.logger.info("[步骤1] 首次发现持仓，准备取消所有订阅")
                self.logger.info(f"[步骤1] 当前订阅数量: {len(self._subscription_seqs)}")
                self._unsubscribe_all()
                self._position_check_subscribed = True
                time_module.sleep(POSITION_CHECK_INTERVAL)
        else:
            self.logger.info("[步骤1] 检测为空仓")
            # 持仓为空，检查是否有未成交的买入委托
            self.logger.debug("[步骤1] 开始查询未成交买入委托...")
            pending_stock = self._get_pending_order_stock()
            if pending_stock:
                self.logger.info(f"[步骤1] 持仓为空，但有未成交买入委托: {pending_stock}")
                # 进入步骤3监控订单
                self.strategy_state = StrategyState.MONITOR_ORDER
                self.current_focus_stock = pending_stock
                self._focus_stock = pending_stock
                self.position_check_start_time = None
                self._position_check_subscribed = False
                # 订阅该股票进行监控
                seq = xtdata.subscribe_quote(pending_stock, period='tick', callback=self._on_tick_monitor)
                self._subscription_seqs[pending_stock] = seq
                self.logger.info(f"[步骤1→3] 订阅 {pending_stock} 进行订单监控 (seq: {seq})")
            else:
                self.logger.info("[步骤1] 持仓为空且无未成交委托，进入选股阶段")
                self.strategy_state = StrategyState.SELECT_STOCK
                self.position_check_start_time = None
                self._position_check_subscribed = False

    def _step2_select_stock(self):
        """步骤2：选股阶段"""
        self.logger.info("[步骤2] 进入选股阶段，开始订阅股票池行情")

        # 加载股票池
        self._reload_pool_if_changed()

        # 订阅股票池
        for stock_code in self._stock_pool:
            seq = xtdata.subscribe_quote(stock_code, period='tick', callback=self._on_tick_select)
            self._subscription_seqs[stock_code] = seq

        self.logger.info(f"[步骤2] 已订阅 {len(self._stock_pool)} 只股票")

        # 等待交易时段或持仓变化
        while self.strategy_state == StrategyState.SELECT_STOCK:
            time_module.sleep(1)

    # ---------- 步骤2：选股阶段行情回调 ----------

    def _on_tick_select(self, data):
        """选股阶段的tick回调"""
        if self.strategy_state != StrategyState.SELECT_STOCK:
            return

        # 处理行情数据
        if isinstance(data, dict):
            for stock_code, tick in data.items():
                # 确保tick是字典格式
                if isinstance(tick, list) and len(tick) == 1 and isinstance(tick[0], dict):
                    tick = tick[0]
                elif not isinstance(tick, dict):
                    self.logger.warning(f"[选股回调] {stock_code} tick数据格式异常: {type(tick)}")
                    continue

                if self._check_and_buy(stock_code, tick):
                    # 买入成功，进入监控订单阶段
                    self.strategy_state = StrategyState.MONITOR_ORDER
                    self.current_focus_stock = stock_code
                    self.logger.info(f"[步骤2→3] {stock_code} 买入成功，进入监控订单阶段")
                    # 取消所有订阅
                    self._unsubscribe_all()
                    # 只订阅当前股票
                    seq = xtdata.subscribe_quote(stock_code, period='tick', callback=self._on_tick_monitor)
                    self._subscription_seqs[stock_code] = seq
                    return  # 只买入第一只符合条件的股票

    # ---------- 步骤3：监控订单阶段行情回调 ----------

    def _on_tick_monitor(self, data):
        """监控订单阶段的tick回调"""
        if self.strategy_state != StrategyState.MONITOR_ORDER:
            return

        if isinstance(data, dict) and self.current_focus_stock in data:
            tick = data[self.current_focus_stock]
            # 每tick检查封单变化（防炸板）
            self._check_cancel_on_seal_drop(self.current_focus_stock, tick)
            # 检查是否全部成交
            self._check_order_filled()

    def _step3_monitor_order(self):
        """步骤3：监控订单阶段"""
        self.logger.info(f"[步骤3] 开始监控订单: {self.current_focus_stock}")

        # 监控逻辑在回调函数中处理
        # 这里只需要保持状态即可
        while self.strategy_state == StrategyState.MONITOR_ORDER:
            time_module.sleep(1)

    def _check_order_filled(self):
        """检查订单是否全部成交"""
        if not self.current_focus_stock:
            return

        try:
            # 查询该股票的所有订单
            orders = self.xt_trader.query_stock_orders(self.account, cancelable_only=False)
            if not orders:
                return

            # 检查是否有未成交的买入订单
            has_unfilled_buy = False
            for order in orders:
                if (order.stock_code == self.current_focus_stock
                        and order.order_type == xtconstant.STOCK_BUY
                        and order.order_status in (0, 3)):  # 已报或部成
                    has_unfilled_buy = True
                    break

            if not has_unfilled_buy:
                # 所有买入订单都已成交
                self.logger.info(f"[步骤3] {self.current_focus_stock} 所有买入订单已成交")
                self.strategy_state = StrategyState.FINISHED
                self.ordered_stocks.add(self.current_focus_stock)
                self.logger.info(f"【锁定】{self.current_focus_stock} 已买入，当日不再操作")

        except Exception as e:
            self.logger.error(f"检查订单状态时出错: {e}")

    def _step4_after_market(self):
        """步骤4：收盘后休眠"""
        self.logger.info("[步骤4] 已收盘，进入休眠状态，等待下一交易日9:25")
        self.strategy_state = StrategyState.CHECK_POSITION
        self.current_focus_stock = None

        # 休眠到次日9:25
        now = datetime.now()
        tomorrow = now + timedelta(days=1)
        wake_time = datetime(tomorrow.year, tomorrow.month, tomorrow.day, 9, 25)

        sleep_seconds = (wake_time - now).total_seconds()
        self.logger.info(f"[步骤4] 休眠至 {wake_time.strftime('%Y-%m-%d %H:%M:%S')}")
        time_module.sleep(max(sleep_seconds, 60))  # 至少休眠1分钟

    def _convert_list_to_dict(self, stock_code: str, tick_list: list) -> dict:
        """将列表格式的tick数据转换为字典格式"""
        try:
            # 根据实际观察到的格式转换
            # 从错误信息看，可能是 [lastPrice, lastClose, open, high, low, volume, ...] 格式
            tick_dict = {
                'lastPrice': tick_list[0] if len(tick_list) > 0 else 0,
                'lastClose': tick_list[1] if len(tick_list) > 1 else 0,
                'open': tick_list[2] if len(tick_list) > 2 else 0,
                'high': tick_list[3] if len(tick_list) > 3 else 0,
                'low': tick_list[4] if len(tick_list) > 4 else 0,
                'volume': tick_list[5] if len(tick_list) > 5 else 0,
                'amount': tick_list[6] if len(tick_list) > 6 else 0,
                'bidVol': [tick[7]] if len(tick_list) > 7 else [0],  # 买一量
                'askVol': [tick[8]] if len(tick_list) > 8 else [0],  # 卖一量
            }
            return tick_dict
        except Exception as e:
            self.logger.error(f"[错误] 转换 {stock_code} 的tick列表格式失败: {e}")
            return None

    def _process_tick(self, stock_code: str, tick):
        """处理单个股票的tick数据，兼容不同格式"""
        try:
            # 处理不同格式的tick数据
            if isinstance(tick, list):
                # tick是列表格式，可能是 [{...}] 格式
                if len(tick) == 1 and isinstance(tick[0], dict):
                    # 标准格式：[{time: xxx, lastPrice: xxx, ...}]
                    tick = tick[0]
                else:
                    self.logger.warning(f"[警告] {stock_code} tick列表格式异常: {len(tick)} 个元素")
                    return
            elif not isinstance(tick, dict):
                self.logger.warning(f"[警告] {stock_code} 的tick数据不是字典格式: {type(tick)}")
                return

            # 已下单的股票：检查撤单条件
            if stock_code in self.ordered_stocks:
                self._check_cancel_on_seal_drop(stock_code, tick)
                return

            # 未下单的股票：检查买入条件
            if self._check_and_buy(stock_code, tick):
                # 如果买入成功，不再处理其他股票（单一股票模式）
                # 注意：这里不能break，因为不在循环中
                # 买入成功的逻辑在 _check_and_buy 内部处理
                pass
        except Exception as e:
            self.logger.error(f"[错误] 处理 {stock_code} 的tick数据时出错: {e}")
            self.logger.error(f"[错误] tick数据: {tick}")

    def _check_daily_reset(self):
        """检查是否需要每日重置"""
        current_date = datetime.now().strftime('%Y-%m-%d')
        if current_date != self._last_reset_date:
            self.logger.info(f"【每日重置】新的一天开始: {current_date}")
            # 清空已下单记录
            self.ordered_stocks.clear()
            # 重置关注股票
            if self._focus_stock:
                self.logger.info(f"【每日重置】重置关注股票: {self._focus_stock}")
                self._focus_stock = None
                # 重新订阅股票池
                self._resubscribe_all()
            # 清空封单缓存
            self._last_bid_vol.clear()
            # 更新重置日期
            self._last_reset_date = current_date
            self.logger.info("【每日重置】重置完成")

    def _on_tick(self, data):
        """行情推送回调，支持单一股票模式"""
        # 检查每日重置
        self._check_daily_reset()

        # 非交易时间直接返回（避免不必要的处理）
        if not is_trading_time():
            return

        # 定时检查股票池更新（避免每tick都检查文件）
        current_time = time_module.time()
        if current_time - self._last_pool_check_time >= POOL_CHECK_INTERVAL:
            self._reload_pool_if_changed()
            self._last_pool_check_time = current_time

        # 单一股票模式：只处理关注的股票
        if self._focus_stock:
            # 只处理关注股票的tick数据
            if isinstance(data, dict) and self._focus_stock in data:
                tick = data[self._focus_stock]
                # tick数据可能是列表格式 [{'time': xxx, ...}]
                if isinstance(tick, list) and len(tick) == 1 and isinstance(tick[0], dict):
                    tick = tick[0]
                self._process_tick(self._focus_stock, tick)
            elif isinstance(data, list):
                # 在列表中查找关注股票
                for item in data:
                    if isinstance(item, dict) and item.get('code') == self._focus_stock:
                        self._process_tick(self._focus_stock, item)
                        break
            return

        # 正常模式：处理股票池中所有股票
        # 处理行情数据
        if isinstance(data, dict):
            # 标准格式：{stock_code: tick_data}
            for stock_code, tick in data.items():
                # 只在重要情况下记录日志
                if stock_code in self._stock_pool:
                    # tick数据可能是列表格式 [{'time': xxx, ...}]
                    if isinstance(tick, list) and len(tick) == 1 and isinstance(tick[0], dict):
                        tick = tick[0]
                    elif not isinstance(tick, dict):
                        self.logger.warning(f"[数据格式] {stock_code} 非字典格式: {type(tick)}")
                        continue

                    self._process_tick(stock_code, tick)
        elif isinstance(data, list):
            # 列表格式：每个元素是 {code: xxx, data: {...}}
            for item in data:
                if isinstance(item, dict) and 'code' in item:
                    stock_code = item['code']
                    if stock_code in self._stock_pool:
                        # 检查tick格式
                        tick = item
                        if not isinstance(tick, dict):
                            self.logger.info(f"[数据格式] {stock_code} 元素非字典: {type(tick)} = {str(tick)[:100]}")
                        self._process_tick(stock_code, tick)

        # 调试：打印数据结构（首次运行时）
        if not hasattr(self, '_tick_format_logged'):
            try:
                self.logger.info(f"[调试] tick数据格式: {type(data)}")
                if isinstance(data, list) and len(data) > 0:
                    # 记录列表格式的详细信息
                    self.logger.info(f"[调试] 列表长度: {len(data)}")
                    self.logger.info(f"[调试] 第一个元素类型: {type(data[0])}")
                    # 只记录前几个元素的结构，避免日志过大
                    for i, item in enumerate(data[:3]):
                        self.logger.info(f"[调试] 元素{i}: {type(item)} = {item}")
                elif isinstance(data, dict) and len(data) > 0:
                    first_key = list(data.keys())[0]
                    self.logger.info(f"[调试] 第一个键值对: {first_key} = {data[first_key]}")
            except Exception as e:
                self.logger.error(f"[调试] 打印tick格式时出错: {e}")
            self._tick_format_logged = True

    def _unsubscribe_all(self):
        """取消所有股票订阅"""
        try:
            self.logger.info(f"[订阅] 开始取消订阅，当前订阅数量: {len(self._subscription_seqs)}")
            if len(self._subscription_seqs) == 0:
                self.logger.info("[订阅] 没有需要取消的订阅")
                return

            # 逐个取消订阅
            cancelled_count = 0
            for stock_code, seq in list(self._subscription_seqs.items()):
                try:
                    xtdata.unsubscribe_quote(seq)
                    self.logger.info(f"[订阅] 成功取消 {stock_code} 订阅 (seq: {seq})")
                    cancelled_count += 1
                except Exception as e:
                    self.logger.warning(f"[订阅] 取消 {stock_code} 订阅失败: {e}")

            # 清空订阅记录
            self._subscription_seqs.clear()
            self.logger.info(f"[订阅] 已取消所有股票订阅，共取消 {cancelled_count} 个")
        except Exception as e:
            self.logger.error(f"[订阅] 取消订阅失败: {e}")

    def _resubscribe_all(self):
        """重新订阅所有股票池中的股票"""
        self.logger.info("[单一股票模式] 重新订阅股票池")
        for stock_code in self._stock_pool:
            if stock_code not in self._subscription_seqs:
                seq = xtdata.subscribe_quote(stock_code, period='tick', callback=self._on_tick)
                self._subscription_seqs[stock_code] = seq
                self.logger.info(f"[单一股票模式] 重新订阅: {stock_code} (seq: {seq})")

    def _unsubscribe_all_except_focus(self):
        """取消订阅除关注股票外的所有股票"""
        if not self._focus_stock:
            return

        # 使用记录的序列号取消订阅
        for stock_code in list(self._subscription_seqs.keys()):
            if stock_code != self._focus_stock:
                seq = self._subscription_seqs.pop(stock_code, None)
                if seq:
                    try:
                        xtdata.unsubscribe_quote(seq)
                        self.logger.info(f"【单一股票模式】取消订阅: {stock_code} (seq: {seq})")
                    except Exception as e:
                        self.logger.warning(f"【单一股票模式】取消 {stock_code} 订阅失败: {e}")

    # ---------- 防炸板撤单 ----------

    def _check_cancel_on_seal_drop(self, stock_code: str, tick: dict):
        """
        对已下单股票，定期检查封单量变化。
        一旦满足撤单条件，执行撤单操作，然后持续监控直到订单状态变为已成或已撤。
        """
        current_bid_vol = tick.get('bidVol', [0])[0]

        # 只在封单量显著变化时记录日志（避免频繁日志）
        last_bid_vol = self._last_bid_vol.get(stock_code)
        if last_bid_vol is not None and last_bid_vol > 0:
            drop = (last_bid_vol - current_bid_vol) / last_bid_vol
            if drop >= SEAL_DROP_RATIO:
                # 检查是否已经触发过撤单
                if not hasattr(self, '_cancel_triggered'):
                    self._cancel_triggered = {}

                if stock_code not in self._cancel_triggered:
                    # 首次满足撤单条件，执行撤单
                    self.logger.warning(
                        f"【防炸板】{stock_code} 封单量骤降 {drop:.1%}"
                        f"（{last_bid_vol} → {current_bid_vol} 手），触发撤单"
                    )
                    self._cancel_triggered[stock_code] = True
                    self._cancel_active_buy_orders(stock_code)
                else:
                    # 已经触发过撤单，现在只是监控订单状态
                    self._monitor_order_until_final(stock_code)

        self._last_bid_vol[stock_code] = current_bid_vol

    def _monitor_order_until_final(self, stock_code: str):
        """监控订单状态，直到变为已成或已撤"""
        try:
            orders = self.xt_trader.query_stock_orders(self.account, cancelable_only=False)
            if not orders:
                return

            # 检查该股票的所有买入订单
            for order in orders:
                if (order.stock_code == stock_code
                        and order.order_type == xtconstant.STOCK_BUY):

                    if order.order_status == 1:  # 已成
                        self.logger.info(f"【监控】{stock_code} 订单已成，停止监控")
                        # 重置状态
                        if stock_code == self._focus_stock:
                            self.logger.info(f"【单一股票模式】{stock_code} 订单已成，重置关注状态")
                            self._focus_stock = None
                            self._resubscribe_all()
                        # 从股票池移除
                        self._remove_from_pool(stock_code)
                        # 清除撤单触发标记
                        if hasattr(self, '_cancel_triggered') and stock_code in self._cancel_triggered:
                            del self._cancel_triggered[stock_code]
                        return

                    elif order.order_status == 2:  # 已撤
                        self.logger.info(f"【监控】{stock_code} 订单已撤，停止监控")
                        # 重置状态
                        if stock_code == self._focus_stock:
                            self.logger.info(f"【单一股票模式】{stock_code} 订单已撤，重置关注状态")
                            self._focus_stock = None
                            self._resubscribe_all()
                        # 从股票池移除
                        self._remove_from_pool(stock_code)
                        # 清除撤单触发标记
                        if hasattr(self, '_cancel_triggered') and stock_code in self._cancel_triggered:
                            del self._cancel_triggered[stock_code]
                        return

                    else:  # 其他状态（已报、部成等）
                        self.logger.debug(f"【监控】{stock_code} 订单状态为{order.order_status}，继续监控")

        except Exception as e:
            self.logger.error(f"【监控】{stock_code} 监控订单状态时出错: {e}")

    def _cancel_active_buy_orders(self, stock_code: str):
        """执行撤单操作，尝试撤销所有未成交的买入委托
        注意：此方法只负责执行撤单，不处理后续状态变化"""
        try:
            self.logger.info(f"【撤单】开始撤销 {stock_code} 的买入委托")

            orders = self.xt_trader.query_stock_orders(self.account, cancelable_only=False)
            if not orders:
                self.logger.info(f"【撤单】{stock_code} 没有查询到任何订单")
                return

            self.logger.debug(f"【撤单】{stock_code} 查询到 {len(orders)} 个订单")
            cancel_count = 0
            found_orders = 0

            for order in orders:
                self.logger.debug(f"【撤单】检查订单: {order.stock_code} status={order.order_status} type={order.order_type}")

                if (order.stock_code == stock_code
                        and order.order_type == xtconstant.STOCK_BUY):

                    # 记录所有找到的买入订单，无论状态
                    if order.order_status in (1, 2):  # 1=已成, 2=已撤
                        self.logger.info(f"【撤单】{stock_code} 订单状态为 {'已成' if order.order_status == 1 else '已撤'}，order_id={order.order_id}")
                        continue  # 跳过已成交或已撤的订单

                    if order.order_status in (0, 3):  # 0=已报, 3=部成
                        found_orders += 1
                        self.logger.info(f"【撤单】找到可撤销订单: {stock_code} order_id={order.order_id} status={order.order_status}")

                        # 尝试撤单
                        result = self.xt_trader.cancel_order_stock(self.account, order.order_id)
                        if result == 0:  # 0表示撤单成功
                            self.logger.info(
                                f"【撤单成功】{stock_code} order_id={order.order_id} "
                                f"{order.order_volume}股@{order.price:.2f}"
                            )
                            cancel_count += 1
                        else:
                            self.logger.warning(
                                f"【撤单失败】{stock_code} order_id={order.order_id} "
                                f"可能已成交或状态不允许撤单，错误码: {result}"
                            )
                    else:
                        # 其他状态（如待撤56）
                        self.logger.info(f"【撤单】{stock_code} 订单状态为{order.order_status}，不处理")

            self.logger.info(f"【撤单】{stock_code} 找到 {found_orders} 个可撤销订单，成功撤销 {cancel_count} 个")

            # 检查是否真的有订单被撤销
            if cancel_count == 0:
                self.logger.warning(f"【撤单】{stock_code} 没有可以撤销的订单，可能所有订单已成交或已撤")
                # 即使撤单失败，也重置状态，因为触发撤单条件说明封单有问题
                if stock_code == self._focus_stock:
                    self.logger.info(f"【单一股票模式】{stock_code} 封单异常，重置关注状态")
                    self._focus_stock = None
                    # 重新订阅股票池
                    self._resubscribe_all()
            else:
                # 有订单被撤销，正常重置状态
                if stock_code == self._focus_stock:
                    self.logger.info(f"【单一股票模式】{stock_code} 撤单成功，重置关注状态")
                    self._focus_stock = None
                    # 重新订阅股票池
                    self._resubscribe_all()

            # 从股票池移除
            self._remove_from_pool(stock_code)

        except Exception as e:
            self.logger.error(f"{stock_code} 撤单异常: {e}", exc_info=True)

    def _remove_from_pool(self, stock_code: str):
        """从股票池和CSV文件中移除指定股票"""
        try:
            # 从内存集合移除
            self._stock_pool.discard(stock_code)

            # 从CSV文件移除
            if os.path.exists(STOCK_POOL_FILE):
                rows = []
                with open(STOCK_POOL_FILE, 'r', newline='', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    fieldnames = reader.fieldnames
                    for row in reader:
                        if row.get('code', '').strip() != stock_code:
                            rows.append(row)

                # 写回文件
                with open(STOCK_POOL_FILE, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(rows)

                # 更新文件修改时间缓存
                self._pool_file_mtime = os.path.getmtime(STOCK_POOL_FILE)

            self.logger.info(f"【移除股票池】{stock_code} 已从股票池和CSV文件中移除")

        except Exception as e:
            self.logger.error(f"移除股票池异常: {e}", exc_info=True)

    # ---------- 核心检查 ----------

    def _check_and_buy(self, stock_code: str, tick: dict):
        # 安全获取必要数据
        last_close = tick.get('lastClose', 0)
        last_price = tick.get('lastPrice', 0)

        if last_close <= 0 or last_price <= 0:
            return

        # 快速检查：是否涨停
        if not self._is_limit_up(tick, stock_code):
            return

        # 获取缓存的涨停价（避免重复计算）
        if not hasattr(self, '_limit_price_cache'):
            self._limit_price_cache = {}

        if stock_code not in self._limit_price_cache:
            self._limit_price_cache[stock_code] = get_limit_up_price(stock_code, last_close)

        limit_price = self._limit_price_cache[stock_code]

        # 一字板过滤：当日最低价必须低于涨停价（允许炸板回封）
        day_low = tick.get('low', limit_price)
        if day_low >= limit_price:
            return

        # 封单量检查
        seal_ratio = self._get_seal_ratio(tick, stock_code)
        if seal_ratio < MIN_SEAL_VOL_RATIO or seal_ratio > MAX_SEAL_VOL_RATIO:
            return

        # 快速下单模式
        self.logger.info(f"【快速打板】{stock_code} 涨停 + 封单/成交量={seal_ratio:.2%}，立即下单")
        if self._buy_all_in(stock_code, tick):
            # 买入成功，设置为关注股票
            self._focus_stock = stock_code
            self.logger.info(f"【单一股票模式】已设置关注股票: {stock_code}")
            # 取消订阅其他股票
            self._unsubscribe_all_except_focus()
            return True
        return False

    def _is_limit_up(self, tick: dict, stock_code: str) -> bool:
        """当前价格 >= 涨停价"""
        # 安全获取数据，提供默认值
        last_close = tick.get('lastClose', 0)
        last_price = tick.get('lastPrice', 0)

        if last_close <= 0 or last_price <= 0:
            return False

        limit_price = get_limit_up_price(stock_code, last_close)
        return last_price >= limit_price

    def _get_seal_ratio(self, tick: dict, stock_code: str) -> float:
        """
        封单量占当日成交量的比例。
        封单量 = 买一挂单量（手）
        当日成交量 = tick['volume']（手）
        返回 -1 表示数据不可用。
        """
        try:
            bid_vol = tick.get('bidVol', [0])[0]  # 买一挂单量（手）
            if bid_vol <= 0:
                return -1.0

            volume = tick.get('volume', 0)  # 当日累计成交量（手）
            if volume <= 0:
                return -1.0

            return bid_vol / volume

        except Exception as e:
            self.logger.error(f"{stock_code} 封单比计算异常: {e}")
            return -1.0

    # ---------- 下单 ----------

    def _buy_all_in(self, stock_code: str, tick: dict) -> bool:
        """全仓买入：用全部可用资金买入，价格用涨停价（确保成交）
        优化：打板场景下，跳过部分前置检查以提高速度"""
        try:
            # 快速检查：是否已有持仓（关键检查，不能跳过）
            positions = self.xt_trader.query_stock_positions(self.account)
            if positions:
                for pos in positions:
                    if pos.volume > 0:
                        self.logger.warning(
                            f"{stock_code} 已有持仓（{pos.stock_code} {pos.volume}股），全仓策略不重复买入"
                        )
                        return False

            # 获取资产信息（使用缓存避免重复查询）
            if not hasattr(self, '_asset_cache'):
                self._asset_cache = None
                self._asset_cache_time = 0

            current_time = time_module.time()
            # 缓存1秒，避免每tick都查询
            if not self._asset_cache or current_time - self._asset_cache_time > 1:
                self._asset_cache = self.xt_trader.query_stock_asset(self.account)
                self._asset_cache_time = current_time

            asset = self._asset_cache
            if not asset or asset.cash <= 0:
                self.logger.warning(f"{stock_code} 无可用资金，取消下单")
                return False

            # 计算可买入数量
            limit_price = get_limit_up_price(stock_code, tick['lastClose'])
            buy_volume = int(asset.cash // (limit_price * 100)) * 100
            if buy_volume <= 0:
                self.logger.warning(f"{stock_code} 资金不足以买入100股")
                return False

            # 快速下单 - 异步执行，不等待结果
            try:
                order_id = self.xt_trader.order_stock(
                    self.account,
                    stock_code,
                    xtconstant.STOCK_BUY,
                    buy_volume,
                    xtconstant.FIX_PRICE,
                    limit_price,
                    STRATEGY_NAME
                )
                # 立即返回，不等待订单确认
                if order_id:
                    self.logger.info(f"【快速下单】{stock_code} {buy_volume}股 @ {limit_price:.2f} order_id={order_id}")
                    self.ordered_stocks.add(stock_code)
                    return True
                else:
                    # 下单失败，但可能因为网络延迟，先记录为已下单
                    self.logger.warning(f"【快速下单】{stock_code} 下单返回空，但仍记录为已下单")
                    self.ordered_stocks.add(stock_code)
                    return True
            except Exception as e:
                # 网络异常等情况，仍记录为已下单，后续通过订单查询确认
                self.logger.warning(f"【快速下单】{stock_code} 下单异常，但仍记录为已下单: {e}")
                self.ordered_stocks.add(stock_code)
                return True

            if order_id:
                self.logger.info(f"【快速下单】{stock_code} {buy_volume}股 @ {limit_price:.2f} order_id={order_id}")
                self.ordered_stocks.add(stock_code)
                return True
            else:
                self.logger.error(f"{stock_code} 下单失败，order_id 为空")
                return False

        except Exception as e:
            self.logger.critical(f"{stock_code} 快速下单异常: {e}", exc_info=True)
            return False
        try:
            # 检查1：是否已有持仓
            positions = self.xt_trader.query_stock_positions(self.account)
            if positions:
                for pos in positions:
                    if pos.volume > 0:
                        self.logger.warning(
                            f"{stock_code} 已有持仓（{pos.stock_code} {pos.volume}股），全仓策略不重复买入"
                        )
                        return False

            # 检查2：是否已有未完结的买入委托
            orders = self.xt_trader.query_stock_orders(self.account, cancelable_only=False)
            if orders:
                for order in orders:
                    # order_status: 0=已报 3=部成，均属于活跃买入委托
                    if order.order_type == xtconstant.STOCK_BUY and order.order_status in (0, 3):
                        self.logger.warning(
                            f"{stock_code} 已有未完结买入委托（{order.stock_code} "
                            f"{order.order_volume}股@{order.price:.2f}），取消下单"
                        )
                        return False

            # 检查3：可用资金
            asset = self.xt_trader.query_stock_asset(self.account)
            if not asset:
                self.logger.warning(f"{stock_code} 无法获取账户资产，取消下单")
                return False
            if asset.cash <= 0:
                self.logger.warning(f"{stock_code} 可用资金为0（cash={asset.cash:.2f}），取消下单")
                return False

            limit_price = get_limit_up_price(stock_code, tick['lastClose'])
            buy_volume = int(asset.cash // (limit_price * 100)) * 100
            if buy_volume <= 0:
                self.logger.warning(f"{stock_code} 资金不足以买入100股，现金={asset.cash:.2f}，价格={limit_price}")
                return False

            order_id = self.xt_trader.order_stock(
                self.account,
                stock_code,
                xtconstant.STOCK_BUY,
                buy_volume,
                xtconstant.FIX_PRICE,
                limit_price,
                STRATEGY_NAME
            )

            if order_id:
                self.logger.info(
                    f"【打板下单】{stock_code} {buy_volume}股 @ {limit_price:.2f} "
                    f"现金={asset.cash:.2f} order_id={order_id}"
                )
                self.ordered_stocks.add(stock_code)
                return True
            else:
                self.logger.error(f"{stock_code} 下单失败，order_id 为空")
                return False

        except Exception as e:
            self.logger.critical(f"{stock_code} 下单异常: {e}", exc_info=True)
            return False

    # ---------- 交易回调 ----------

    def on_stock_order(self, order):
        # 订单状态映射（根据实际观察更新）
        status_map = {
            0: "已报",
            1: "已成",
            2: "已撤",
            3: "部成",
            4: "部撤",
            5: "废单",
            48: "未报",      # 新增：委托已提交但尚未报到交易所
            56: "待撤",      # 新增：等待撤销
            50: "已报",      # 可能是已报的另一种状态码
        }
        self.logger.info(
            f"委托回调: {order.stock_code} {status_map.get(order.order_status, f'未知({order.order_status})')} "
            f"{order.order_volume}股@{order.price:.2f}"
        )

        # 单一股票模式：委托成功时记录
        if order.order_status == 0 and order.stock_code == self._focus_stock:
            self.logger.info(f"【单一股票模式】{order.stock_code} 委托已报，持续监控中...")

        # 委托终结（已撤/废单/部撤）时清理封单量缓存
        if order.order_status in (2, 4, 5):
            self._last_bid_vol.pop(order.stock_code, None)

    def on_stock_trade(self, trade):
        self.logger.info(
            f"成交回报: {trade.stock_code} "
            f"{'买入' if trade.side == 1 else '卖出'} "
            f"{trade.traded_volume}股@{trade.traded_price:.2f}"
        )

        # 如果是买入成交，重置关注状态
        if trade.side == 1 and trade.stock_code == self._focus_stock:
            self.logger.info(f"【单一股票模式】{trade.stock_code} 买入成交，重置关注状态")
            self._focus_stock = None
            # 不再关注该股票（当日锁定）
            self.ordered_stocks.add(trade.stock_code)
            self.logger.info(f"【锁定】{trade.stock_code} 已买入，当日不再操作")

    def on_order_error(self, order_error):
        self.logger.error(f"委托失败: {order_error.stock_code} {order_error.error_msg}")


# ======================== 启动入口 ========================
if __name__ == "__main__":
    strategy = LimitUpChaseStrategy()
    logger = strategy.logger
    logger.info("========== 打板策略启动 ==========")
    logger.info(f"股票池文件: {STOCK_POOL_FILE}")
    logger.info(f"封单阈值: 当日成交量 × {MIN_SEAL_VOL_RATIO:.0%}")

    try:
        strategy.run()  # 使用新的主循环逻辑
    except KeyboardInterrupt:
        logger.info("用户手动停止")
    except Exception as e:
        logger.critical(f"策略崩溃: {e}", exc_info=True)
    finally:
        logger.info("========== 策略停止 ==========")
