from fastapi import APIRouter

# 导入你的 api 模块（放在 fastapi_app 定义之后）
# 建议在文件顶部导入，但为了避免循环引用，api 内部不应该导入此文件的 app
from api.coin_futures_controller import router as coin_router


api_router = APIRouter()

# 在这里统一汇总，可以给不同模块加不同的前缀
# api_router.include_router(user_controller.router, prefix="/user", tags=["用户"])
# api_router.include_router(order_controller.router, prefix="/order", tags=["订单"])
api_router.include_router(coin_router, prefix="/api/test", tags=["币本位期货"])
# api_router.include_router(coin_router, prefix="/api/test/", tags=["获取交易对"])
