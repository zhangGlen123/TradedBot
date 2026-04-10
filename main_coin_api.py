import traceback
from decimal import Decimal

import socketio
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from starlette.middleware.cors import CORSMiddleware
from fastapi.templating import Jinja2Templates

from api.adapters.grid_strategy_adapter import GridStrategyAdapter
from api.api_hub import api_router
from api.context.coin_futures_context import CoinFuturesContext
from api.web_schemas.BaseStrategyConfig import BaseStrategyConfig

from repositories.strategy_parameter_dao import StrategyParameterDAO
from strategy.strategy_factory import StrategyFactory

from trading_bot_manager import TradeBotManager
from utils.logger import logger


import json

# 1. 读取该账号的配置字典 (注意路径带上 config/)
conf = json.load(open('config/api_accounts.json'))['Acct_Zhang']

# 2. 分开解包获取 key 和 secret
api_key, api_secret = conf['api_key'], conf['api_secret']

#
# # 1. 读取该账号的配置字典 (注意路径带上 config/)
# conf = json.load(open('config/api_accounts.json'))['Acct_Zhang']
#
# # 2. 分开解包获取 key 和 secret
# api_key, api_secret = conf['api_key'], conf['api_secret']
#
# client = CMFutures(key=api_key, secret=api_secret)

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

# templates = Jinja2Templates(directory="templates")
# @fastapi_app.get("/", response_class=HTMLResponse)
# async def read_root(request: Request):
#     """首页 - 显示Hello World"""
#     return templates.TemplateResponse(
#         "services.html",
#         {"request": request, "message": "Hello World!"}
#     )


# -------------------- 全局实例 --------------------

bot_manager = TradeBotManager()
# 2. 添加接收接口,这里应该是策略分流的地方，根据所传参数，创建不同实例，调用不同策略
@fastapi_app.post("/api/strategy/start")
async def start_strategy_endpoint(config: BaseStrategyConfig):
    try:

        init_strategy_context = CoinFuturesContext()
        grid_strategy_adapter = GridStrategyAdapter(init_strategy_context)

        if config.contractCategory == "" and config.contractType == "":
            pass
        elif config.contractCategory == "":
            pass
        else:
            pass

        strategy_context = grid_strategy_adapter.to_internal_config(config)

        logger.info(f"收到前端启动请求: {config.strategyId}")

        # 调用你现有的初始化逻辑
        await bot_manager.initialize_strategy(strategy_context)

        return {"status": "success", "message": f"策略 {config.strategyId} 已启动"}

    except Exception as e:
        logger.error(f"启动失败: {e}")
        return {"status": "error", "message": str(e)}


# 1. 定义 startup 事件函数(web服务启动时执行的方法)
async def startup_event():
    logger.info("服务启动：初始化资源（如数据库连接、策略注册）")
    # 自动发现并注册所有策略
    StrategyFactory.auto_discover()
    logger.info("已发现策略:", StrategyFactory.list_strategies())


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
    uvicorn.run("main_coin:app", host="127.0.0.1", port=5000, reload=False)
