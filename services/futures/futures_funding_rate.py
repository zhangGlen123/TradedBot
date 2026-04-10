import asyncio
from decimal import Decimal

from binance.um_futures import UMFutures
from datetime import datetime, timezone, timedelta
from config import futures_globals
from repositories.futures_funding_history_dao import FuturesFundingHistoryDAO
from repositories.futures_positions_dao import FuturesPositionsDAO
from utils.async_request_utils import AsyncSafeRequest
from utils.client_utils import ClientUtils
from utils.logger import logger


class FundingRate:

    async def loop_short(self):
        while True:
            await self.get_funding_fee_sql_new(futures_globals.current_strategy_uid,futures_globals.symbol)
            # await asyncio.sleep(3600)
            await asyncio.sleep(60)

    def get_funding_fee(self):

        API_KEY = "X1KtZjrMr8n30XHjzaKeNYp39Hgc2vfHnjmVE9IXoH2673SLTY9Kxf0iqOP8FH4H"
        API_SECRET = "cpGIpgJT0WcF2sEBzDO3NyRwsgWdR8Rnmxoh7rrOhnnsfXaLeSoafAeMHgf6tHEr"

        client = UMFutures(key=API_KEY, secret=API_SECRET)
        # client = ClientUtils.create_client()
        dt = datetime(2025, 12, 25, 0, 0, 0, tzinfo=timezone.utc)
        start_time = int(dt.timestamp() * 1000)
        result = client.get_income_history(symbol = "SOLUSDT",startTime = start_time,limit=1000)

        return result



    async def get_funding_fee_sql_new(self,strategy_uid,symbol):

        # strategy_uid = "F17675201508837499"
        # symbol = symbol


        logger.info(f"开始轮询资金费率")
        futures_position_dao = FuturesPositionsDAO()
        futures_position_records = futures_position_dao.get_by_strategy_uid(strategy_uid)

        futures_funding_history_dao = FuturesFundingHistoryDAO()

        # ========= 0. 数据库级去重（不改 DAO，只在本方法处理对象集合） =========
        existing_trans = futures_funding_history_dao.get_existing_tran_ids(
            strategy_uid=strategy_uid,
            symbol=symbol
        )
        # === 新增：从 ORM 对象中提取 tran_id ===
        existing_tran_ids = {
            r.tran_id for r in existing_trans if r.tran_id
        }


        BEIJING_TZ = timezone(timedelta(hours=8))
        TIME_TOLERANCE_MS = 10 * 60 * 1000  # 10分钟

        # ========= 1. 按方向缓存仓位 =========
        long_positions = []
        short_positions = []

        for pos in futures_position_records:
            if pos.position_side == "LONG":
                long_positions.append(pos)
            elif pos.position_side == "SHORT":
                short_positions.append(pos)

        if not long_positions and not short_positions:
            return

        # ========= 2. 计算最早开仓时间（用于查资金费） =========
        earliest_open_time = min(p.created_at for p in futures_position_records)

        if earliest_open_time.tzinfo is None:
            earliest_open_time = earliest_open_time.replace(tzinfo=BEIJING_TZ)

        earliest_open_time_utc = earliest_open_time.astimezone(timezone.utc)
        start_time = int(earliest_open_time_utc.timestamp() * 1000) - 60 * 60 * 1000

        # ========= 3. 查询资金费 & 费率 =========


        # funding_record_history = await AsyncSafeRequest.wait_for_response(
        #     client.get_income_history,
        #     symbol=symbol,
        #     startTime=start_time,
        #     limit=1000
        # )
        #
        # funding_rate_history = await AsyncSafeRequest.wait_for_response(
        #     client.funding_rate,
        #     symbol=symbol,
        #     startTime=start_time,
        #     limit=1000
        # )
        funding_record_history,funding_rate_history =await AsyncSafeRequest.wait_for_response(
            self.get_data,
            symbol=symbol,
            start_time=start_time,
        )


        # ========= 4. 已处理 tranId（防重复） =========
        processed_tran_ids = set()
        logger.info(f"for循环前")
        # ========= 5. 核心结算逻辑 =========
        for fr in funding_rate_history:
            funding_rate = Decimal(fr["fundingRate"])
            funding_time = fr["fundingTime"]

            for inc in funding_record_history:


                if inc.get("incomeType") != "FUNDING_FEE":
                    continue

                tran_id = inc.get("tranId")
                if not tran_id:
                    continue

                # ======== 数据库级去重 ========
                if tran_id in existing_tran_ids:
                    continue

                # ======== 本次循环内去重 ========
                if tran_id in processed_tran_ids:
                    continue

                income_time = inc["time"]


                if abs(income_time - funding_time) > TIME_TOLERANCE_MS:
                    continue

                income = Decimal(inc["income"])

                # ======== 关键规则：income 归属方向 ========
                if funding_rate > 0:
                    target_side = "LONG" if income < 0 else "SHORT"
                else:
                    target_side = "SHORT" if income < 0 else "LONG"
                pos = None

                # ======== 更新对应仓位 ========
                if target_side == "LONG" and long_positions:
                    futures_globals.long_base_coin_investment += income

                    # 这里假设你一个方向只统计一条仓位
                    pos = long_positions[0]
                    futures_position_dao.update_by_uid(
                        strategy_uid,
                        pos.position_uid,
                        long_base_coin_investment=futures_globals.long_base_coin_investment,
                    )

                    # fee_direction = "PAY" if income > 0 else "RECEIVE"

                elif target_side == "SHORT" and short_positions:
                    futures_globals.short_base_coin_investment += income

                    pos = short_positions[0]
                    futures_position_dao.update_by_uid(
                        strategy_uid,
                        pos.position_uid,
                        short_base_coin_investment=futures_globals.short_base_coin_investment,
                    )

                # ★ FIX 1：没有对应仓位，直接跳过（防炸）
                if pos is None:
                    continue
                # ★ FIX 2：资金费方向语义修正
                fee_direction = "RECEIVE" if income > 0 else "PAY"
                funding_timestamp = funding_time
                funding_time = datetime.fromtimestamp(funding_time / 1000)
                income_timestamp = income_time
                income_time = datetime.fromtimestamp(income_time / 1000)

                futures_funding_history_dao.add(
                    strategy_uid=strategy_uid,
                    position_uid=pos.position_uid,
                    symbol=symbol,
                    position_side=target_side,
                    funding_rate=funding_rate,
                    funding_timestamp=funding_timestamp,
                    funding_time=funding_time,
                    tran_id=tran_id,
                    income=income,
                    income_time=income_time,
                    income_timestamp=income_timestamp,
                    fee_direction=fee_direction,
                )

                processed_tran_ids.add(tran_id)
                existing_tran_ids.add(tran_id)  # ★ FIX 3：动态防重

    def get_data(self,symbol,start_time):
        client = ClientUtils.create_client()

        funding_record_history = client.get_income_history(
            symbol=symbol,
            startTime=start_time,
            limit=1000
        )

        funding_rate_history = client.funding_rate(
            symbol=symbol,
            startTime=start_time,
            limit=1000
        )
        return funding_record_history, funding_rate_history





# if __name__ =="__main__":
#
#     funding_rate = FundingRate()
#     funding_rate.get_funding_fee()

