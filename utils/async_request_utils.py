import asyncio
import time
import traceback
from typing import Any, Callable
import random

from binance.error import ClientError

from utils.OrderTimeout import OrderTimeout
from utils.logger import logger
from utils.client_utils import ClientUtils


# 全局中断标志
STOP_FLAG = False

def set_stop_flag():
    """触发全局中断"""
    global STOP_FLAG
    STOP_FLAG = True

class AsyncSafeRequest:
    @staticmethod
    async def wait_for_response_simple_version(func: Callable, *args, delay: float = 2, **kwargs) -> Any:
        """
        无限重试关键请求，直到成功或全局中断
        :param func: 同步函数或可调用对象
        :param args: 位置参数
        :param delay: 重试间隔秒数
        :param kwargs: 关键字参数
        :return: func返回值
        """
        while not STOP_FLAG:
            try:
                return await asyncio.to_thread(func, *args, **kwargs)
            except Exception as e:
                logger.warning(f"请求失败，{delay}s后重试: {e}")
                await asyncio.sleep(delay)
        raise RuntimeError("全局中断信号触发，停止请求")

    @staticmethod
    async def wait_for_response_factory(
            func_creator: Callable,  # ✅ 一个无参函数或lambda，每次执行时会创建新的client并发起请求
            timeout=10,
            delay: float = 2,  # 初始延迟
            max_delay: float = 30,  # 最大延迟
            factor: float = 2,  # 指数退避倍数
            jitter: bool = True,  # 是否启用随机抖动
    ) -> Any:
        """
        ✅ 专为 lambda / 工厂函数设计的重试机制
        每次重试都会重新创建 client 并发起请求
        """
        current_delay = delay
        while not STOP_FLAG:
            try:
                # 执行工厂函数：它自己内部会创建client并执行API请求
                return await asyncio.wait_for(asyncio.to_thread(func_creator), timeout=timeout)

            except Exception as e:
                # 自动计算退避时间
                wait = min(current_delay * factor, max_delay)
                if jitter:
                    wait = wait * (0.5 + random.random() / 2)

                logger.warning(f"请求失败，{wait:.2f}s 后重试: {e}")
                await asyncio.sleep(wait)

                # 更新退避延迟
                current_delay = min(current_delay * factor, max_delay)

        raise RuntimeError("全局中断信号触发，停止请求")


    @staticmethod
    async def wait_for_response(
            func,
            *args,
            delay: float = 2,
            max_delay: float = 30,
            factor: float = 2,
            jitter: bool = True,
            timeout: float = 10,
            **kwargs
    ):
        """带退避+时间同步的自动重试请求"""
        current_delay = delay

        while not STOP_FLAG:
            try:
                # return await asyncio.to_thread(func, *args, **kwargs)
                # ✅ 使用 asyncio.wait_for 设置单次请求超时
                return await asyncio.wait_for(
                    asyncio.to_thread(func, *args, **kwargs),
                    timeout=timeout
                )
            except (asyncio.TimeoutError, TimeoutError) as e:
                # 请求超时，进入退避重试逻辑
                wait = min(current_delay * factor, max_delay)
                if jitter:
                    wait *= (0.5 + random.random() / 2)
                logger.warning(f"⚠️ 请求超时({timeout}s)，{wait:.1f}s 后重试...")
                await asyncio.sleep(wait)
                current_delay = wait
                continue
            except ClientError as e:
                # ✅ 币安API错误
                if e.error_code == -1021:
                    # 时间戳错误
                    logger.warning("⚠️ Binance时间戳错误(-1021)，尝试同步服务器时间...")
                    try:
                        client = ClientUtils.create_client()
                        server_time = client.time()["serverTime"]
                        # server_time = client.get_server_time()["serverTime"]
                        local_time = int(time.time() * 1000)
                        offset = server_time - local_time
                        client.time_offset = offset
                        logger.info(f"✅ 时间同步完成，偏差 {offset} ms，重试请求...")
                    except Exception as sync_err:
                        logger.error(f"时间同步失败: {sync_err}")
                    await asyncio.sleep(10)
                    continue
                elif e.error_code == -1007:
                    logger.warning("⚠️ 下单超时 -1007，进入状态确认流程")
                    await asyncio.sleep(0.5)
                    # return self._handle_order_timeout(symbol, side)
                    # ❗ 关键：立即中断 retry 循环
                    raise OrderTimeout(str(e))
                elif e.status_code in (429, 418):  # 限流
                    wait = min(current_delay * factor, max_delay)
                    logger.warning(f"⚠️ API限流({e.status_code})，{wait:.1f}s 后重试...")
                    await asyncio.sleep(wait)
                    current_delay = wait
                    continue

                elif e.status_code in (500, 503):  # 服务端错误
                    wait = min(current_delay * factor, max_delay)
                    logger.warning(f"⚠️ Binance 服务异常({e.status_code})，{wait:.1f}s 后重试...")
                    await asyncio.sleep(wait)
                    current_delay = wait
                    continue

                else:
                    # 其他错误直接抛出
                    logger.error(f"❌ 非可重试错误: {e}")
                    raise

            except Exception as e:
                # ✅ 兜底异常处理
                # 👉 这些情况必须重建 client
                if isinstance(e, (
                        OSError,
                        ConnectionError,
                        TimeoutError,
                )):
                    logger.error("🌐 网络异常，重建 Binance client")
                    try:
                        ClientUtils.create_client()
                    except Exception as reset_err:
                        logger.error(f"❌ client 重建失败: {reset_err}")

                wait = min(current_delay * factor, max_delay)
                if jitter:
                    wait *= (0.5 + random.random() / 2)

                logger.error(f"请求失败，{wait:.1f}s 后重试: {e}\n{traceback.format_exc()}")
                await asyncio.sleep(wait)
                current_delay = wait

        raise RuntimeError("全局中断信号触发，停止请求")

    @staticmethod
    async def safe_request_simple_version(func: Callable, *args, retries: int = 3, delay: float = 2, **kwargs) -> Any:
        """
        有限重试非关键请求
        :param func: 同步函数或可调用对象
        :param args: 位置参数
        :param retries: 最大重试次数
        :param delay: 重试间隔秒数
        :param kwargs: 关键字参数
        :return: func返回值
        """
        for attempt in range(1, retries + 1):
            try:
                return await asyncio.to_thread(func, *args, **kwargs)
            except Exception as e:
                logger.warning(f"请求失败 {attempt}/{retries}: {e}")
                await asyncio.sleep(delay)
        raise RuntimeError(f"请求多次失败（{retries}次）")

    @staticmethod
    async def safe_request(
            func: Callable,
            *args,
            retries: int = 5,  # 最大重试次数
            delay: float = 2,  # 初始延迟
            max_delay: float = 20,  # 最大延迟
            factor: float = 2,  # 退避倍数
            jitter: bool = True,  # 是否加随机抖动
            **kwargs
    ) -> Any:
        """
        有限重试非关键请求（带指数退避）
        """
        current_delay = delay

        for attempt in range(1, retries + 1):
            try:
                return await asyncio.to_thread(func, *args, **kwargs)

            except Exception as e:
                if attempt == retries:
                    logger.error(f"请求最终失败（{retries}次）: {e}")
                    raise RuntimeError(f"请求多次失败（{retries}次）") from e

                # 指数退避
                wait = min(current_delay * factor, max_delay)

                # 抖动
                if jitter:
                    wait = wait * (0.5 + random.random() / 2)

                logger.warning(
                    f"请求失败 {attempt}/{retries}，{wait:.2f}s 后重试: {e}"
                )

                await asyncio.sleep(wait)

                # 更新延迟
                current_delay = wait