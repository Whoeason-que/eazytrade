from abc import ABC, abstractmethod
from typing import Dict, List
from dataclasses import dataclass, field
import math


@dataclass
class PendingOrder:
    symbol: str
    qty: int
    side: str  # "BUY" | "SELL"
    price: float


# Independent capital account that can be used for both pool and master accounts.
@dataclass
class IndepCapAccount:
    name: str
    cash: float
    target_positions: Dict[str, int] = field(default_factory=dict)
    virtual_positions: Dict[str, int] = field(default_factory=dict)
    prices: Dict[str, float] = field(default_factory=dict)

    def market_value(self) -> float:
        return sum(
            qty * self.prices.get(symbol, 0.0)
            for symbol, qty in self.virtual_positions.items()
        )

    def equity(self) -> float:
        return self.cash + self.market_value()

    def set_target(self, target: Dict[str, int]):
        self.target_positions = target

    def update_prices(self, prices: Dict[str, float]):
        self.prices.update(prices)

    def sync_real_positions(self, positions: Dict[str, int]):
        self.virtual_positions = positions.copy()

    def position_error(self) -> Dict[str, int]:
        errors = {}
        all_symbols = (
            set(self.target_positions)
            | set(self.virtual_positions)
        )

        for symbol in all_symbols:
            target = self.target_positions.get(symbol, 0)
            current = self.virtual_positions.get(symbol, 0)
            delta = target - current

            if delta != 0:
                errors[symbol] = delta

        return errors


# Strategy is NOT a capital account.
# It only generates target positions.
@dataclass
class StrategyAccount:
    name: str
    strategy_weight: float = 1.0
    target_positions: Dict[str, int] = field(default_factory=dict)

    def rebalance_target(
        self,
        weights: Dict[str, float],
        equity: float,
        prices: Dict[str, float],
    ):
        target = {}

        for symbol, weight in weights.items():
            price = prices[symbol]

            lots = math.floor(
                equity * weight / price / 100
            )

            shares = lots * 100

            if shares != 0:
                target[symbol] = shares

        self.target_positions = target


@dataclass
class PoolAccount(IndepCapAccount):
    strategies: List[StrategyAccount] = field(
        default_factory=list
    )

    def aggregate_targets(self):
        merged = {}

        for strategy in self.strategies:
            for symbol, qty in strategy.target_positions.items():
                merged[symbol] = (
                    merged.get(symbol, 0) + qty
                )

        self.target_positions = merged

    def aggregate_equity(self):
        return self.cash + sum(
            self.equity() * s.strategy_weight
            for s in self.strategies
        )


class MasterAccount(ABC):
    def __init__(self, threshold: int = 100):
        self.pools: List[PoolAccount] = []
        self.threshold = threshold
        self.target_positions: Dict[str, int] = {}

    def add_pool(self, pool: PoolAccount):
        self.pools.append(pool)

    def aggregate_from_pools(self):
        merged = {}

        for pool in self.pools:
            pool.aggregate_targets()

            for symbol, qty in pool.target_positions.items():
                merged[symbol] = (
                    merged.get(symbol, 0) + qty
                )

        self.target_positions = merged

    @abstractmethod
    def send_order(
        self,
        symbol: str,
        qty: int,
        price: float,
        side: str,
    ) -> None:
        pass

    @abstractmethod
    def get_pending_orders(self) -> List[PendingOrder]:
        pass

    @abstractmethod
    def get_positions(self) -> Dict[str, int]:
        pass

    @abstractmethod
    def get_prices(self) -> Dict[str, float]:
        pass

    def pending_exposure(self) -> Dict[str, int]:
        exposure = {}

        for order in self.get_pending_orders():
            sign = 1 if order.side == "BUY" else -1

            exposure[order.symbol] = (
                exposure.get(order.symbol, 0)
                + sign * order.qty
            )

        return exposure

    def reconcile(self):
        self.aggregate_from_pools()

        real_positions = self.get_positions()
        prices = self.get_prices()
        pending = self.pending_exposure()

        all_symbols = (
            set(self.target_positions)
            | set(real_positions)
        )

        for symbol in all_symbols:
            target = self.target_positions.get(symbol, 0)
            current = real_positions.get(symbol, 0)

            delta = target - current

            effective = delta - pending.get(symbol, 0)

            if abs(effective) < self.threshold:
                continue

            price = prices.get(symbol)

            if price is None:
                continue

            if effective > 0:
                self.send_order(
                    symbol=symbol,
                    qty=effective,
                    price=price,
                    side="BUY",
                )
            else:
                self.send_order(
                    symbol=symbol,
                    qty=abs(effective),
                    price=price,
                    side="SELL",
                )


class QMTMasterAccount(MasterAccount):
    def send_order(
        self,
        symbol: str,
        qty: int,
        price: float,
        side: str,
    ) -> None:
        print(
            f"Send order: {side} {qty} {symbol} @ {price}"
        )

    def get_pending_orders(self) -> List[PendingOrder]:
        return []

    def get_positions(self) -> Dict[str, int]:
        return {}

    def get_prices(self) -> Dict[str, float]:
        return {}

