"""Payment Gateway integration with the Adapter pattern (report 4.2.4, NFR-12, NFR-22).

FinePaymentService depends only on the PaymentGateway interface. MockPaymentGateway is the
sandbox used for the course demonstration and the tests; GatewayAdapter is the template for a
real vendor (HTTPS, HMAC-SHA256 signed requests). Card data never reaches the library system:
the reader enters it on the gateway's own page.
"""
import hashlib
import hmac
import json
import secrets
import threading
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

SUCCESS, DECLINED, CANCELLED, PENDING = "SUCCESS", "DECLINED", "CANCELLED", "PENDING"


def sign(key: str, reference: str, amount: int, status: str) -> str:
    message = f"{reference}|{int(amount)}|{status}".encode("utf-8")
    return hmac.new(key.encode("utf-8"), message, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class GatewayResult:
    reference: str
    amount: int
    status: str            # SUCCESS, DECLINED, CANCELLED or PENDING
    signature: str = ""


class PaymentGateway(ABC):
    @abstractmethod
    def create_payment(self, reference: str, amount: int, description: str, return_url: str) -> str:
        """Registers the payment and returns the URL of the gateway's payment page."""

    @abstractmethod
    def verify_result(self, result: GatewayResult) -> bool:
        """Checks the signature of a result before any fine is marked Paid (NFR-12)."""

    @abstractmethod
    def query_status(self, reference: str) -> Optional[GatewayResult]:
        """Asks the gateway for the final status of a Pending payment (UC014 E4)."""


class MockPaymentGateway(PaymentGateway):
    """In-process sandbox gateway. Its payment page is served at /mock-gateway/pay."""

    def __init__(self, signing_key: str):
        self.key = signing_key
        self._lock = threading.Lock()
        self._payments = {}        # reference -> {"amount", "description", "return_url", "final"}

    # --- PaymentGateway ------------------------------------------------------
    def create_payment(self, reference, amount, description, return_url):
        with self._lock:
            self._payments[reference] = {"amount": int(amount), "description": description,
                                         "return_url": return_url, "final": None}
        q = urllib.parse.urlencode({"ref": reference})
        return f"/mock-gateway/pay?{q}"

    def verify_result(self, result):
        expected = sign(self.key, result.reference, result.amount, result.status)
        return hmac.compare_digest(expected, result.signature or "")

    def query_status(self, reference):
        with self._lock:
            p = self._payments.get(reference)
        if p is None:
            return None
        status = p["final"] or PENDING
        return self.result(reference, status)

    # --- used by the mock payment page and by tests ----------------------------
    def info(self, reference):
        with self._lock:
            return dict(self._payments[reference]) if reference in self._payments else None

    def complete(self, reference, status):
        """The (simulated) bank decided. The result is kept for query_status."""
        with self._lock:
            if reference in self._payments:
                self._payments[reference]["final"] = status

    def result(self, reference, status, amount=None, signature=None):
        with self._lock:
            p = self._payments.get(reference)
        amount = p["amount"] if amount is None and p else (amount or 0)
        sig = signature if signature is not None else sign(self.key, reference, amount, status)
        return GatewayResult(reference, amount, status, sig)


class GatewayAdapter(PaymentGateway):
    """Template adapter for a real vendor sandbox (not used in the course demonstration).

    Converts the three calls into the vendor's HTTPS API. Replacing the vendor changes this
    class only. The real vendor's field names and error codes must be checked (report B.3.4).
    """

    def __init__(self, base_url: str, signing_key: str, timeout_seconds: int = 10):
        self.base_url = base_url.rstrip("/")
        self.key = signing_key
        self.timeout = timeout_seconds

    def create_payment(self, reference, amount, description, return_url):
        params = {"ref": reference, "amount": int(amount), "desc": description,
                  "return_url": return_url, "nonce": secrets.token_hex(8)}
        params["sig"] = sign(self.key, reference, amount, "CREATE")
        return f"{self.base_url}/pay?{urllib.parse.urlencode(params)}"

    def verify_result(self, result):
        expected = sign(self.key, result.reference, result.amount, result.status)
        return hmac.compare_digest(expected, result.signature or "")

    def query_status(self, reference):
        url = f"{self.base_url}/status?" + urllib.parse.urlencode(
            {"ref": reference, "sig": sign(self.key, reference, 0, "QUERY")})
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None   # still unknown: the payment stays Pending
        return GatewayResult(data["ref"], int(data["amount"]), data["status"], data.get("sig", ""))
