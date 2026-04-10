import importlib
import pkgutil
from typing import Dict, Type, Optional, List

import strategy.grid as grid
from strategy.base_strategy import TradingStrategy


class StrategyFactory:
    """策略工厂（结合注册表模式）"""

    _strategy_registry: Dict[str, Type[TradingStrategy]] = {}

    @classmethod
    def register(cls, strategy_name: str) -> callable:
        """注册策略的装饰器"""

        def decorator(strategy_class: Type[TradingStrategy]) -> Type[TradingStrategy]:
            if not issubclass(strategy_class, TradingStrategy):
                raise TypeError(f"{strategy_class.__name__} must be a subclass of TradingStrategy")

            if strategy_name in cls._strategy_registry:
                raise ValueError(f"Strategy '{strategy_name}' is already registered")

            cls._strategy_registry[strategy_name] = strategy_class
            return strategy_class

        return decorator

    @classmethod
    def create(cls, strategy_name: str, *args, **kwargs) -> TradingStrategy:
        """创建策略实例"""
        if strategy_name not in cls._strategy_registry:
            available_strategies = list(cls._strategy_registry.keys())
            raise ValueError(
                f"Strategy '{strategy_name}' not found. "
                f"Available strategies: {available_strategies}"
            )

        strategy_class = cls._strategy_registry[strategy_name]
        return strategy_class(*args, **kwargs)

    @classmethod
    def list_strategies(cls) -> List[str]:
        """列出所有注册的策略"""
        return list(cls._strategy_registry.keys())

    @classmethod
    def get_strategy_class(cls, strategy_name: str) -> Optional[Type[TradingStrategy]]:
        """获取策略类"""
        return cls._strategy_registry.get(strategy_name)

    @classmethod
    def unregister(cls, strategy_name: str) -> bool:
        """取消注册策略"""
        if strategy_name in cls._strategy_registry:
            del cls._strategy_registry[strategy_name]
            return True
        return False

    @classmethod
    def auto_discover(cls, package=grid):
        """自动发现并导入 strategy_core 下的所有策略模块"""
        for _, module_name, is_pkg in pkgutil.iter_modules(package.__path__, package.__name__ + "."):
            if not is_pkg:  # 跳过子包
                importlib.import_module(module_name)