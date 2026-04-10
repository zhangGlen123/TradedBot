import asyncio
import traceback
from decimal import Decimal

import socketio
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from starlette.middleware.cors import CORSMiddleware
from fastapi.templating import Jinja2Templates

from api.api_hub import api_router
from repositories.strategy_parameter_dao import StrategyParameterDAO
from services.coin_futures.coin_futures_trigger import ProTrailingStrategy

from services.futures.futures_restart_handler import FuturesRestartHandler
from strategy.strategy_factory import StrategyFactory
from utils.logger import logger
import time,random



# -------------------- FastAPI + Socket.IO --------------------
# 创建fastapi的实例
fastapi_app = FastAPI(title="交易机器人功能模块")

# 这一行代码就注册了成百上千个接口
fastapi_app.include_router(api_router)


# 配置fastapi实例关于网络访问的参数
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 创建sio服务的实例
sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*')

# 合并 FastAPI 和 Socket.IO
app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app)

templates = Jinja2Templates(directory="templates")
@fastapi_app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    """首页 - 显示Hello World"""
    return templates.TemplateResponse(
        "services.html",
        {"request": request, "message": "Hello World!"}
    )

class TradingBotManager:
    """交易机器人管理器"""

    def __init__(self):

        self.strategies = {}  # strategy_uid -> 实例
        self.strategy_parameter_dao = StrategyParameterDAO()
        self.futures_restart_handler = FuturesRestartHandler()

    async def check_non_run_record(self,strategy_params_by_futures):
        current_strategy_record = self.strategy_parameter_dao.get_latest_active_running_strategy_uid()
        if current_strategy_record is None:
            await self.initialize_strategy(strategy_params_by_futures)
        else:
            await self.futures_restart_handler.recover_strategy(current_strategy_record)


    def generate_strategy_uid(self):
        ts = int(time.time() * 1000)
        rand = random.randint(1000, 9999)
        return f"S{ts}{rand}"  # S+毫秒时间戳+4位随机数

    async def initialize_strategy(self, strategy_params: dict):
        """运行指定策略"""
        try:
            # 策略名称
            strategy_name = strategy_params.get("strategy_name")
            # 创建策略实例
            strategy_instance = StrategyFactory.create(strategy_name)

            # 检查策略参数
            strategy_uid = await strategy_instance.check_strategy_params(strategy_params)

            # --- 关键修改：异步等待触发信号 ---
            logger.info(f"等待市场信号满足策略启动条件...")
            trigger_success = await self.wait_trigger_signal(strategy_params)

            if trigger_success:

                # 保存实例到字典
                self.strategies[strategy_uid] = strategy_instance

                logger.info(f"=== 异步启动策略 {strategy_name} [{strategy_uid}] ===")
                await strategy_instance.init_strategy(strategy_params)
                # 核心策略
                await strategy_instance.run_strategy(strategy_params)

        except Exception as e:
            logger.error(f"策略执行失败: {e}")
            logger.error(traceback.format_exc())
            raise

    async def wait_trigger_signal(self, params):
        # 1. 准备配置
        strategy_config = {
            "symbol": params.get("symbol", "solusd_perp"),
            "interval": "4h",
            "rsi_period": 14,
            "window_size": 500,
            "buy_trigger_price": 80,  # 或者是 params 传入的初始触发价
            "price_callback_rate": 0.02,
            "rsi_buy_threshold": 30.0,
            "rsi_buy_callback_rate": 0.10,
            "limit_rsi_max": True
        }

        # 2. 创建异步事件和当前事件循环
        trigger_event = asyncio.Event()
        loop = asyncio.get_running_loop()

        # 3. 启动监控
        monitor = ProTrailingStrategy(strategy_config, trigger_event, loop)
        monitor.start()

        try:
            # 4. 异步等待事件被 set()
            # 这里可以设置超时，比如等待 24 小时超时
            # await asyncio.wait_for(trigger_event.wait(), timeout=86400)
            await trigger_event.wait()
            return True
        except asyncio.TimeoutError:
            logger.warning("等待信号超时")
            return False
        finally:
            # 5. 无论成功还是失败/取消，都要关闭监控连接
            monitor.stop()


    def stop_all_strategies(self):
        """停止所有运行中的策略"""
        for uid, strategy in self.strategies.items():
            try:
                strategy.stop()
                logger.info(f"已停止策略 [{uid}]")
            except Exception as e:
                logger.error(f"停止策略 [{uid}] 出错: {e}")


# -------------------- 全局实例 --------------------
bot_manager = TradingBotManager()

# 1. 定义 startup 事件函数(web服务启动时执行的方法)
async def startup_event():
    logger.info("服务启动：初始化资源（如数据库连接、策略注册）")
    # 自动发现并注册所有策略
    StrategyFactory.auto_discover()
    logger.info("已发现策略:", StrategyFactory.list_strategies())

    # 自动建表（只建不存在的，不会覆盖已有表，已存在的表即使表结构不一致也不会去修改表结构）
    # Base.metadata.create_all(bind=engine)

    try:
        # TODO 也许应该加一个选择策略的交互

        # 单独抽出网格参数
        grid_parameters = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),  # 添加时间戳
            "grid_min_price": Decimal("65"),
            "grid_max_price": Decimal("132.65"),
            "grid_count": 119,
            "grid_prices": [],  # 初始空数组，后续生成网格价格填入
            "grid_prices_ratio": Decimal("0"),  # 初始为0
            "grid_move_direction": None, # 用于记录网格调整的方向 "up"：网格整体上移（价格区间上调） "down"：网格整体下移（价格区间下调） "none" 或 None：无移动
            "grid_move_count": 0 # 记录网格整体移动的次数（整数）。
        }
        strategy_params = {
            "strategy_name": "grid_trading",
            "account_name": "Acct_Zhang",
            "base_coin":"USDT",
            "trade_coin": "CRV",
            "symbol": "CRVUSDT",
            "trigger_price":Decimal("0"),
            "each_buy_amount": Decimal("6") ,
            "base_coin_investment": Decimal("32") ,
            "trade_coin_investment" : Decimal("40"),
            "grid_parameters":grid_parameters,
            "is_enable_dynamic":True
        }

        strategy_params_by_futures = {
            "strategy_name": "futures_grid_trading",
            "account_name": "Acct_Zhang",
            "base_coin": "USDT",
            "trade_coin": "SOL",
            "symbol": "SOLUSDT",
            "grid_mode": "Arithmetic", # geometric 等差， arithmetic 等比
            "trigger_price": Decimal("0"),
            "each_trade_quantity": Decimal("0.05"), # TODO 修改策略为每格分配固定购买数量,这里也许应该用一个列表,或者用一个策略信号，可以在检查参数时调用策略生成不同的数量
            "base_coin_investment": Decimal("50"),
            "grid_parameters": grid_parameters,
            "margin_type": "ISOLATED",  # 保证金类型  全仓:"CROSS" ,逐仓: "ISOLATED"
            "leverage": 2 , # 杠杆倍数
            "position_mode": "SINGLE",# 当前仓位模式（SINGLE / HEDGE）
            "position_side":"LONG",  # 只有当仓位模式是single时需要提前指定,
            "callback_rate": Decimal("0.5"), # 回调幅度，创建跟踪委托止盈止损单时需要用到
            "long_position_trailing_up": True,
            "long_position_trailing_down": False,
            "short_position_trailing_up": False,
            "short_position_trailing_down": True,
        }
        # 期货网格，初始持有仓位数量必须要大于卖单总和，不然当发生价格上涨在没触发上移前就会平仓了，仓位直接消失，消失后程序是会崩溃的

        strategy_params_by_coin_futures = {
            "strategy_name": "coin_futures_grid_trading",
            "account_name": "bot_run", #bot_run
            "base_coin": "SOL",
            "trade_coin": "SOLUSD_PERP",
            "symbol": "SOLUSD_PERP",
            "grid_mode": "Arithmetic",  # geometric 等差， arithmetic 等比
            "trigger_price": Decimal("0"),
            "each_trade_quantity": Decimal("3"),
            "base_coin_investment": Decimal("5.88"),
            "trade_coin_investment": Decimal("0"),# 此处当成合约数量才对
            "grid_parameters": grid_parameters,
            "margin_type": "ISOLATED",  # 保证金类型  全仓:"CROSS" ,逐仓: "ISOLATED"
            "leverage": 12,  # 杠杆倍数
            "position_mode": "SINGLE",  # 当前仓位模式（SINGLE / HEDGE）
            "position_side": "LONG",  # 只有当仓位模式是single时需要提前指定,
            "long_position_trailing_up": True,
            "long_position_trailing_down": False,
            "short_position_trailing_up": False,
            "short_position_trailing_down": True,
        }


        # 初始化策略并启动监控
        # await bot_manager.initialize_strategy(strategy_params)
        # await bot_manager.initialize_strategy(strategy_params_by_futures)
        await bot_manager.initialize_strategy(strategy_params_by_coin_futures)
        # TODO 这个重启逻辑剩余补单和补仓逻辑，先不加
        # await bot_manager.check_non_run_record(strategy_params_by_futures)

    except Exception as e:
        logger.error(f"策略执行失败: {e}")
        logger.error(traceback.format_exc())
        # todo 加一个重启的方法


# 2. 定义 shutdown 事件函数(web服务关闭时执行的方法)
async def shutdown_event():
    logger.info("服务关闭：清理资源（如关闭数据库连接、停止策略）")
    strategy_parameter_dao = StrategyParameterDAO()
    strategy_parameter_dao.update_running_status_to_stopped()
    bot_manager.stop_all_strategies()


# 3. 注册事件处理器（核心替换步骤）
fastapi_app.add_event_handler("startup", startup_event)
fastapi_app.add_event_handler("shutdown", shutdown_event)


# -------------------- 启动 --------------------
if __name__ == "__main__":
    # 启动web服务 reload=True 表示开启热重载，就是在程序运行中，修改代码会自动重启程序
    uvicorn.run("TradeBotWeb:app", host="127.0.0.1", port=5000, reload=False)
