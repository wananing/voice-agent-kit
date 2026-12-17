"""Protocol bridges adapting external hardware / telephony wire formats to `va/1`."""

from vak.bridge.xiaozhi import XiaozhiBridgeSession, XiaozhiGateway

__all__ = ["XiaozhiBridgeSession", "XiaozhiGateway"]
