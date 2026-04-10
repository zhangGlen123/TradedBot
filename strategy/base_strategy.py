
from abc import ABC, abstractmethod



class TradingStrategy(ABC):
    """交易策略抽象基类"""

    async def check_strategy_params(self,strategy_params):
        pass

    @abstractmethod
    async def init_strategy(self, strategy_params):
        """初始化策略"""
        pass

    @abstractmethod
    async def run_strategy(self,strategy_params):
        """运行策略"""
        pass

    # @abstractmethod
    # def stop(self):
    #     """停止策略"""
    #     pass
    #
    # @abstractmethod
    # def get_status(self) -> Dict:
    #     """获取策略状态"""
    #     pass