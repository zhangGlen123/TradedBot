import math

import pandas as pd
from datetime import datetime, timedelta
import time
import logging
import os

class CandlestickData:
    def __init__(self, client,requests_per_second=1):
        """
        初始化数据获取器

        参数:
            requests_per_second: API每秒请求限制（默认1次/秒）
        """
        self.client = client

        pd.set_option('display.float_format',lambda x: f'{x:.8f}'.rstrip('0').rstrip('.') if '.' in f'{x:.8f}' else f'{x:.0f}')

        # 请求频率控制
        self.requests_per_second = requests_per_second
        self.last_request_time = None
        self.request_counter = 0

        # 日志设置
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        ch = logging.StreamHandler()
        ch.setFormatter(formatter)
        self.logger.addHandler(ch)

    def get_k_line_historical_data(self, params=None, batch_size=1000, cache_file=None):
        """获取K线数据，支持参数字典传入"""
        # 设置默认参数
        default_params = {
            'symbol': "",
            'interval': "",
            'start': "2024/01/01",
            'end': "2024/01/15"
        }

        # 合并默认参数和用户传入的参数
        if params:
            default_params.update(params) # 用用户参数覆盖默认参数

        # 检查缓存文件
        if cache_file and self._check_cache_valid(cache_file, default_params['start'], default_params['end']):
            self.logger.info(f"从缓存加载数据: {cache_file}")
            return pd.read_csv(cache_file, index_col='timestamp', parse_dates=True)
            # 从字典中提取参数
        symbol = default_params['symbol']
        interval = default_params['interval']
        start = default_params['start']
        end = default_params['end']

        # 转换日期字符串为datetime对象
        start_date = pd.to_datetime(start)
        end_date = pd.to_datetime(end)

        # 计算每个批次的时间跨度
        interval_delta = self._get_interval_delta(interval)
        batch_delta = interval_delta * batch_size

        all_data = []
        current_start = start_date

        self.logger.info(f"开始获取数据: {symbol}, {interval}, {start} 至 {end}")

        while current_start < end_date:
            current_end = min(current_start + batch_delta, end_date)

            # 请求当前批次数据
            batch_data = self._fetch_batch_with_rate_limit(
                symbol=symbol,
                interval=interval,
                start=current_start.strftime('%Y-%m-%d'),
                end=current_end.strftime('%Y-%m-%d')
            )

            if batch_data is not None and not batch_data.empty:
                all_data.append(batch_data)
                current_start = current_end + interval_delta

                # 进度提示
                progress = (current_start - start_date) / (end_date - start_date) * 100
                self.logger.info(f"进度: {progress:.1f}% - 获取到 {len(batch_data)} 行数据")
            else:
                self.logger.warning(f"批次请求返回空数据: {current_start} 至 {current_end}")
                break

        # 合并所有批次的数据
        if all_data:
            combined_data = pd.concat(all_data).sort_index()
            if combined_data.index.duplicated().any():
                combined_data = combined_data[~combined_data.index.duplicated(keep='last')]

            processed_data = self._process_data(combined_data, interval)

            # 保存到缓存
            if cache_file:
                processed_data.to_csv(cache_file)
                self.logger.info(f"数据已缓存至: {cache_file}")

            return processed_data
        else:
            self.logger.error("未获取到任何数据")
            return pd.DataFrame()

    def _fetch_batch_with_rate_limit(self, symbol, interval, start, end):
        """带频率控制的批次数据请求"""
        # 控制请求频率
        self._throttle_request()

        try:
            self.request_counter += 1
            self.logger.debug(f"请求 #{self.request_counter}: {symbol}, {interval}, {start} 至 {end}")

            klines = self.client.klines(
                symbol=symbol,
                interval=interval,
                start_str=start,
                end_str=end
            )

            if not klines:
                self.logger.warning(f"API返回空数据: {symbol}, {interval}, {start} 至 {end}")
                return None

            df = pd.DataFrame(klines, columns=[
                'timestamp', 'open', 'high', 'low', 'close', 'volume',
                'close_time', 'quote_asset_volume', 'number_of_trades',
                'taker_buy_base', 'taker_buy_quote', 'ignore'
            ])

            # 时间戳转换与时区处理
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df['timestamp'] = df['timestamp'].dt.tz_localize('UTC').dt.tz_convert('Asia/Shanghai')
            df.set_index('timestamp', inplace=True)

            return df
        except Exception as e:
            self.logger.error(f"数据请求出错: {e}")
            # 出错时增加额外冷却时间
            time.sleep(2)
            return None

    def _throttle_request(self):
        """控制请求频率，确保不超过设定的每秒请求数"""
        if self.last_request_time is not None:
            elapsed = time.time() - self.last_request_time
            required_delay = 1.0 / self.requests_per_second

            if elapsed < required_delay:
                wait_time = required_delay - elapsed
                self.logger.debug(f"等待 {wait_time:.2f} 秒以控制请求频率")
                time.sleep(wait_time)

        self.last_request_time = time.time()

    def _get_interval_delta(self, interval):
        """根据时间间隔计算对应的时间增量"""
        if interval.endswith('m'):
            return timedelta(minutes=int(interval[:-1]))
        elif interval.endswith('h'):
            return timedelta(hours=int(interval[:-1]))
        elif interval.endswith('d'):
            return timedelta(days=int(interval[:-1]))
        elif interval.endswith('w'):
            return timedelta(weeks=int(interval[:-1]))
        elif interval.endswith('M'):
            return timedelta(days=30)  # 近似值
        elif interval.endswith('q'):
            return timedelta(days=90)  # 近似值
        elif interval.endswith('y'):
            return timedelta(days=365)  # 近似值
        else:
            raise ValueError(f"不支持的时间间隔: {interval}")

    def _process_data(self, df, interval):
        """根据时间间隔处理数据"""
        INTERVAL_MAPPING = {
            '1m': '分钟', '3m': '分钟', '5m': '分钟',
            '15m': '分钟', '30m': '分钟',
            '1h': '小时', '2h': '小时', '4h': '小时',
            '1d': '日线', '1w': '周线', '1M': '月线',
            '1q': '季线', '1y': '年线'
        }

        if interval not in INTERVAL_MAPPING:
            raise ValueError(f"不支持的时间间隔: {interval}")

        interval_type = INTERVAL_MAPPING[interval]

        # 基础数据处理
        numeric_cols = ['open', 'high', 'low', 'close', 'volume']
        df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors='coerce')

        if interval_type == '分钟':
            df['date'] = df.index.date
            df['time'] = df.index.time
            return self._format_output(df, ['open', 'high', 'low', 'close', 'volume', 'date', 'time'])

        elif interval_type == '小时':
            df['date'] = df.index.date
            df['hour'] = df.index.hour
            return self._format_output(df, ['open', 'high', 'low', 'close', 'volume', 'date', 'hour'])

        elif interval_type == '日线':
            df['date'] = df.index.date
            df['change'] = df['close'].pct_change() * 100
            return self._format_output(df, ['open', 'high', 'low', 'close', 'volume', 'date', 'change'], pct_cols=['change'])

        elif interval_type in ['周线', '月线', '季线', '年线']:
            period_name = {
                '1w': 'week_start',
                '1M': 'month_start',
                '1q': 'quarter_start',
                '1y': 'year_start'
            }

            resampled = df[['open', 'high', 'low', 'close', 'volume']].resample(
                interval[0].upper(), origin='start_day'
            ).agg({
                'open': 'first',
                'high': 'max',
                'low': 'min',
                'close': 'last',
                'volume': 'sum'
            })

            resampled[f'{period_name[interval]}'] = resampled.index
            return self._format_output(resampled,['open', 'high', 'low', 'close', 'volume', f'{period_name[interval]}'])

        else:
            df['date'] = df.index.date
            return self._format_output(df, ['open', 'high', 'low', 'close', 'volume', 'date'])

    def _format_output(self, df, selected_cols, pct_cols=None):
        """格式化输出DataFrame，确保不使用科学计数法"""
        pct_cols = pct_cols or []

        # 对百分比列进行特殊格式化
        for col in pct_cols:
            if col in df.columns:
                df[col] = df[col].map(lambda x: f'{x:.2f}%' if pd.notna(x) else x)

        return df[selected_cols]

    def _check_cache_valid(self, cache_file, start, end):
        """检查缓存文件是否存在且有效"""
        try:
            if not os.path.exists(cache_file):
                return False

            # 简单检查缓存文件的修改时间
            modified_time = datetime.fromtimestamp(os.path.getmtime(cache_file))
            current_time = datetime.now()

            # 如果缓存文件超过1天未更新，认为无效
            if (current_time - modified_time).days > 1:
                self.logger.info(f"缓存文件已过期: {cache_file}")
                return False

            return True
        except Exception as e:
            self.logger.warning(f"检查缓存失败: {e}")
            return False