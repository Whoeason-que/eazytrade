import pytest
from typing import Dict, List

from eazytrade.core import (
    MasterAccount,
    PendingOrder,
    PoolAccount,
    StrategyAccount,
)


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
                self._positions.get(order.symbol, 0) + sign * fill_qty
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

        print(f"[SEND] {side} {qty} {symbol} @ {price}")

        self.sent_orders.append(order)
        self._pending.append(order)

    def get_pending_orders(self) -> List[PendingOrder]:
        return self._pending

    def get_positions(self) -> Dict[str, int]:
        return self._positions

    def get_prices(self) -> Dict[str, float]:
        return self._prices


@pytest.fixture
def prices() -> Dict[str, float]:
    return {
        "600519": 1600.0,
        "000001": 10.0,
    }


@pytest.fixture
def master_account() -> MockMasterAccount:
    master = MockMasterAccount()
    return master


@pytest.fixture
def pool_account() -> PoolAccount:
    pool = PoolAccount(
        name="pool_alpha",
        cash=400000,
    )
    return pool


def test_strategy_rebalance(prices):
    s1 = StrategyAccount(name="strategy_smallcap")

    # 200,000 equity, 50% weight -> 100,000 target.
    # Price is 1600.0, 100000 / 1600 = 62.5 shares.
    # Floor to nearest 100 shares -> 0 shares since 62.5 < 100.
    s1.rebalance_target(
        weights={"600519": 0.5},
        equity=200000,
        prices=prices,
    )
    assert s1.target_positions.get("600519", 0) == 0

    s2 = StrategyAccount(name="strategy_reversal")
    # 200,000 equity, 50% weight -> 100,000 target.
    # Price is 10.0, 100000 / 10 = 10000 shares.
    # Floor to nearest 100 shares -> 100 lots -> 10000 shares.
    s2.rebalance_target(
        weights={"000001": 0.5},
        equity=200000,
        prices=prices,
    )
    assert s2.target_positions.get("000001", 0) == 10000


def test_reconcile_full_flow(master_account, pool_account, prices):
    master = master_account
    pool = pool_account

    s1 = StrategyAccount(name="strategy_smallcap")
    s2 = StrategyAccount(name="strategy_reversal")

    # To ensure 600519 generates an order, let's give it more weight/equity
    # 320,000 * 1.0 = 320,000. 320,000 / 1600 = 200 shares.
    s1.rebalance_target(
        weights={"600519": 1.0},
        equity=320000,
        prices=prices,
    )

    s2.rebalance_target(
        weights={"000001": 0.5},
        equity=200000,
        prices=prices,
    )

    pool.strategies.extend([s1, s2])
    master.add_pool(pool)

    master.set_market(
        positions={},
        prices=prices,
    )

    # --- First reconcile ---
    master.reconcile()

    pending = master.get_pending_orders()
    assert len(pending) == 2

    symbols = {p.symbol for p in pending}
    assert symbols == {"600519", "000001"}

    # --- Simulate 50% fill ---
    master.simulate_partial_fill(fill_ratio=0.5)

    positions = master.get_positions()
    assert positions.get("600519") == 100
    assert positions.get("000001") == 5000

    # Check pending orders after 50% fill
    pending = master.get_pending_orders()
    assert len(pending) == 2
    for p in pending:
        if p.symbol == "600519":
            assert p.qty == 100
        elif p.symbol == "000001":
            assert p.qty == 5000

    # --- Second reconcile (Automatic adjustments) ---
    master.reconcile()

    # We shouldn't send new orders because pending orders cover the gap
    assert len(master.get_pending_orders()) == 2

    # --- Fully fill the rest ---
    master.simulate_partial_fill(fill_ratio=1.0)

    positions = master.get_positions()
    assert positions.get("600519") == 200
    assert positions.get("000001") == 10000
    assert len(master.get_pending_orders()) == 0

    # --- Final reconcile ---
    master.reconcile()
    assert len(master.get_pending_orders()) == 0


def test_reconcile_sell_flow(master_account, pool_account, prices):
    master = master_account
    pool = pool_account

    s1 = StrategyAccount(name="strategy_sell")

    # Target 0
    s1.rebalance_target(
        weights={},
        equity=200000,
        prices=prices,
    )

    pool.strategies.extend([s1])
    master.add_pool(pool)

    # We currently have 500 shares of 000001
    master.set_market(
        positions={"000001": 500},
        prices=prices,
    )

    master.reconcile()

    pending = master.get_pending_orders()
    assert len(pending) == 1
    assert pending[0].symbol == "000001"
    assert pending[0].side == "SELL"
    assert pending[0].qty == 500
