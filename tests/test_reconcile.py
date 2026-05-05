from dataclasses import dataclass
from typing import Dict, List


from eazytrade.core.models import *


class MockMasterAccount(MasterAccount):
    def __init__(self, threshold: int = 100):
        super().__init__(threshold)
        self._positions: Dict[str, int] = {}
        self._prices: Dict[str, float] = {}
        self._pending: List[PendingOrder] = []
        self.sent_orders: List[PendingOrder] = []

    def set_market(
        self,
        positions: Dict[str, int],
        prices: Dict[str, float],
    ):
        self._positions = positions.copy()
        self._prices = prices.copy()

    def simulate_partial_fill(self, fill_ratio: float = 0.5):
        """
        模拟部分成交：
        pending订单按 fill_ratio 成交
        """
        new_pending = []

        for order in self._pending:
            fill_qty = int(order.qty * fill_ratio / 100) * 100
            remain_qty = order.qty - fill_qty

            sign = 1 if order.side == "BUY" else -1

            self._positions[order.symbol] = (
                self._positions.get(order.symbol, 0)
                + sign * fill_qty
            )

            if remain_qty >= 100:
                new_pending.append(
                    PendingOrder(
                        symbol=order.symbol,
                        qty=remain_qty,
                        side=order.side,
                        price=order.price,
                    )
                )

        self._pending = new_pending

    def send_order(
        self,
        symbol: str,
        qty: int,
        price: float,
        side: str,
    ) -> None:
        order = PendingOrder(
            symbol=symbol,
            qty=qty,
            side=side,
            price=price,
        )

        print(
            f"[SEND] {side} {qty} {symbol} @ {price}"
        )

        self.sent_orders.append(order)
        self._pending.append(order)

    def get_pending_orders(self) -> List[PendingOrder]:
        return self._pending

    def get_positions(self) -> Dict[str, int]:
        return self._positions

    def get_prices(self) -> Dict[str, float]:
        return self._prices


def run_test():
    print("=" * 60)
    print("开始模拟测试")
    print("=" * 60)

    master = MockMasterAccount()

    # 创建pool
    pool = PoolAccount(
        name="pool_alpha",
        cash=400000,
    )

    # 创建两个策略
    s1 = StrategyAccount(name="strategy_smallcap")
    s2 = StrategyAccount(name="strategy_reversal")

    prices = {
        "600519": 1600.0,
        "000001": 10.0,
    }

    # 策略1：50%茅台
    s1.rebalance_target(
        weights={"600519": 0.5},
        equity=200000,
        prices=prices,
    )

    # 策略2：50%平安银行
    s2.rebalance_target(
        weights={"000001": 0.5},
        equity=200000,
        prices=prices,
    )

    pool.strategies.extend([s1, s2])
    master.add_pool(pool)

    # 初始市场
    master.set_market(
        positions={},
        prices=prices,
    )

    print("\n--- 第一次对账 ---")
    master.reconcile()

    print("\n当前挂单:")
    print(master.get_pending_orders())

    print("\n--- 模拟50%部分成交 ---")
    master.simulate_partial_fill(fill_ratio=0.5)

    print("当前持仓:")
    print(master.get_positions())

    print("\n--- 第二次对账（自动补单） ---")
    master.reconcile()

    print("\n当前挂单:")
    print(master.get_pending_orders())

    print("\n--- 再次全部成交 ---")
    master.simulate_partial_fill(fill_ratio=1.0)

    print("最终持仓:")
    print(master.get_positions())

    print("\n--- 最终对账 ---")
    master.reconcile()

    print("\n最终挂单:")
    print(master.get_pending_orders())

    print("=" * 60)
    print("测试结束")
    print("=" * 60)


if __name__ == "__main__":
    run_test()