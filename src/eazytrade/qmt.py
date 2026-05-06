from datetime import datetime

from loguru import logger
from xtquant import xtconstant
from xtquant.xttrader import XtQuantTrader, XtQuantTraderCallback
from xtquant.xttype import StockAccount

from eazytrade.core import MasterAccount, PendingOrder


class SimpleCallback(XtQuantTraderCallback):
    def on_disconnected(self):
        logger.error("QMT Trader disconnected")

    def on_order_error(self, order_error):
        logger.error(f"QMT Order Error: {order_error.error_msg}")


class QMTMasterAccount(MasterAccount):
    def __init__(
        self,
        userdata_path: str,
        account_id: str,
        account_type: str = "STOCK",
        threshold: int = 100,
    ):
        super().__init__(threshold)
        self.userdata_path = userdata_path
        self.account_id = account_id
        self.account_type = account_type

        session_id = int(datetime.now().timestamp())
        self.trader = XtQuantTrader(self.userdata_path, session_id, SimpleCallback())
        self.account = StockAccount(self.account_id, self.account_type)

        self.trader.start()
        res = self.trader.connect()
        if res != 0:
            raise RuntimeError(f"Failed to connect to QMT broker. Code: {res}")

        res = self.trader.subscribe(self.account)
        if res != 0:
            raise RuntimeError(
                f"Failed to subscribe to account {self.account_id}. Code: {res}"
            )

        logger.info(
            f"QMTMasterAccount successfully connected. Account: {self.account_id}"
        )

    def send_order(
        self,
        symbol: str,
        qty: int,
        price: float,
        side: str,
    ) -> None:
        xt_side = (
            xtconstant.STOCK_BUY if side.upper() == "BUY" else xtconstant.STOCK_SELL
        )
        price_type = xtconstant.FIX_PRICE if price > 0 else xtconstant.LATEST_PRICE

        seq = self.trader.order_stock(
            self.account, symbol, xt_side, qty, price_type, price, "eazytrade", ""
        )
        logger.info(
            f"Send order to QMT: {side} {qty} {symbol} @ {price}. Sequence: {seq}"
        )

    def get_pending_orders(self) -> list[PendingOrder]:
        orders = self.trader.query_stock_orders(self.account)
        if not orders:
            return []

        pending = []
        active_statuses = [
            xtconstant.ORDER_UNREPORTED,
            xtconstant.ORDER_WAIT_REPORTING,
            xtconstant.ORDER_REPORTED,
            xtconstant.ORDER_PART_SUCC,
        ]

        for o in orders:
            if o.order_status in active_statuses:
                side = "BUY" if o.order_type == xtconstant.STOCK_BUY else "SELL"
                pending_qty = o.order_volume - o.traded_volume
                pending.append(
                    PendingOrder(
                        symbol=o.stock_code,
                        qty=pending_qty,
                        side=side,
                        price=o.price,
                    )
                )
        return pending

    def get_positions(self) -> dict[str, int]:
        positions = self.trader.query_stock_positions(self.account)
        if not positions:
            return {}
        return {pos.stock_code: pos.volume for pos in positions if pos.volume > 0}

    def get_prices(self) -> dict[str, float]:
        positions = self.trader.query_stock_positions(self.account)
        if not positions:
            return {}

        prices = {}
        for pos in positions:
            if pos.volume > 0:
                market_value = getattr(pos, "market_value", 0.0)
                prices[pos.stock_code] = (
                    market_value / pos.volume if market_value > 0 else 0.0
                )
        return prices
