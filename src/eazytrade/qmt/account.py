from typing import Dict, List
from eazytrade.core.models import MasterAccount, PendingOrder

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
