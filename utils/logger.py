from loguru import logger
import os
import datetime

# 初始化日志配置（按天保存，保留30天）
def setup_logger():

    # 创建日志文件夹
    log_dir = "logs"
    os.makedirs(log_dir, exist_ok=True)
    # 控制台输出（默认已开启，这里可自定义级别）
    logger.remove()  # 移除默认控制台输出（可选）
    logger.add(
        sink=print,  # 输出到控制台
        level="INFO",  # 控制台只显示INFO及以上级别
        format="{time:YYYY-MM-DD HH:mm:ss} - {level} - {message}" , # 简化控制台格式
        enqueue = True
    )


    log_file = f"{log_dir}/{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    # 单次启动文件
    logger.add(
        # sink=f"{log_dir}/{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.log",
        sink=log_file,
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} - {level} - {module}:{line} - {message}",
        encoding="utf-8",
        enqueue=True
    )

    # 添加文件输出（按天轮转）
    logger.add(
        sink=f"{log_dir}/{{time:YYYYMMDD}}.log",  # 文件名格式：20250730.log
        level="DEBUG",  # 日志级别
        format="{time:YYYY-MM-DD HH:mm:ss} - {level} - {module}:{line} - {message}",  # 日志格式
        rotation="00:00",  # 每天0点创建新文件
        retention="30 days",  # 保留30天日志
        encoding="utf-8",  # 支持中文
        enqueue=True # 关键参数：0表示无缓冲，每条日志实时写入磁盘**
    )




# 初始化日志
setup_logger()

# 导出全局logger，供其他模块使用
__all__ = ["logger"]