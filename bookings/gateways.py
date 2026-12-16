"""Payment gateways — the PaymentMethod interface from the class diagram.

MobileMoneyGateway is a SIMULATION so the project runs offline. To go live,
replace `charge()` with a call to the MTN MoMo Collections API / Airtel Money
API; nothing else in the project needs to change (Design for Change).
"""
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class GatewayResult:
    success: bool
    reference: str = ""
    message: str = ""


class PaymentGateway(ABC):
    @abstractmethod
    def charge(self, phone: str, amount) -> GatewayResult: ...


def _local(phone: str) -> str:
    phone = phone.strip().replace(" ", "")
    return "0" + phone[4:] if phone.startswith("+250") else phone


class MobileMoneyGateway(PaymentGateway):
    prefixes: tuple = ()
    name = ""

    def charge(self, phone, amount):
        phone = _local(phone)
        if not phone.startswith(self.prefixes):
            return GatewayResult(False, message=f"{phone} is not a {self.name} number.")
        if phone.endswith("0000"):  # handy number for demoing a failed payment
            return GatewayResult(False, message="Payment declined or timed out.")
        return GatewayResult(True, reference=f"{self.name[:3].upper()}-{uuid.uuid4().hex[:10].upper()}")


class MTNMoMoGateway(MobileMoneyGateway):
    prefixes = ("078", "079")
    name = "MTN MoMo"


class AirtelMoneyGateway(MobileMoneyGateway):
    prefixes = ("072", "073")
    name = "Airtel Money"


GATEWAYS = {"MTN_MOMO": MTNMoMoGateway, "AIRTEL_MONEY": AirtelMoneyGateway}


def get_gateway(method: str) -> PaymentGateway:
    return GATEWAYS[method]()
