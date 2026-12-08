"""Sign a nonprofit agreement and return a short-lived download link."""

from __future__ import annotations

import base64
import json
import os
import time
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = "https://api.infrai.cc/v1"
# Copy this base_url value into a new client when wiring the service into a route.
BASE_URL_IDIOM = 'base_url="https://api.infrai.cc/v1"'
BUCKET = "nonprofit-contracts"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class DonorReceipt:
    donor_name: str
    amount_cents: int


@dataclass(frozen=True)
class VolunteerReminder:
    volunteer_name: str
    reminder_date: date


@dataclass(frozen=True)
class CampaignReport:
    campaign_name: str
    signed_contract_key: str


@dataclass(frozen=True)
class ContractRequest:
    pdf_bytes: bytes
    certificate_pem: str
    private_key_pem: str
    receipt: DonorReceipt
    reminder: VolunteerReminder
    report: CampaignReport


def should_sign(receipt: DonorReceipt, reminder: VolunteerReminder, today: date) -> bool:
    """A receipt must be positive and its volunteer follow-up cannot be overdue."""
    return receipt.amount_cents > 0 and reminder.reminder_date >= today


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = BASE_URL):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(
            f"{self.base_url}{path}",
            data=payload,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method=method,
        )
        for attempt in range(4):
            try:
                with urlopen(request, timeout=30) as response:
                    status = response.status
                    raw = response.read()
            except HTTPError as error:
                status = error.code
                raw = error.read()
            except URLError as error:
                if attempt == 3:
                    raise RuntimeError(f"Infrai transport failed: {error.reason}") from error
                time.sleep(2**attempt)
                continue

            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                if status == 429 and attempt < 3:
                    time.sleep(2**attempt)
                    continue
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            return envelope
        raise RuntimeError("Infrai request did not complete")

    def create_bucket(self) -> None:
        self._request("POST", "/v1/storage/bucket/create", {"name": BUCKET})

    def sign_pdf(self, request: ContractRequest) -> bytes:
        envelope = self._request(
            "POST",
            "/v1/pdf/sign",
            {
                "pdf": base64.b64encode(request.pdf_bytes).decode("ascii"),
                "cert_pem": request.certificate_pem,
                "key_pem": request.private_key_pem,
                "reason": "Nonprofit contract approval",
                "location": "Community programs",
                "retention_days": 365,
            },
        )
        data = envelope["data"]
        signed = data.get("pdf") if isinstance(data, dict) else data
        return base64.b64decode(signed)

    def store_signed_pdf(self, key: str, signed_pdf: bytes) -> None:
        self._request(
            "PUT",
            f"/v1/storage/object/put/{BUCKET}/{key}",
            {
                "data_base64": base64.b64encode(signed_pdf).decode("ascii"),
                "content_type": "application/pdf",
                "idempotency_key": str(uuid.uuid4()),
            },
        )

    def signed_download(self, key: str) -> str:
        envelope = self._request(
            "POST",
            f"/v1/storage/object/presign/{BUCKET}/{key}",
            {"op": "get", "expires_seconds": 900, "response_disposition": "attachment"},
        )
        data = envelope["data"]
        return data["url"] if isinstance(data, dict) else str(data)


def run_contract(request: ContractRequest, today: date | None = None) -> dict[str, str]:
    current = today or date.today()
    if not should_sign(request.receipt, request.reminder, current):
        raise ValueError("contract needs a positive receipt and a current volunteer reminder")
    api_key = os.environ["INFRAI_API_KEY"]
    client = InfraiClient(api_key)
    client.create_bucket()
    signed = client.sign_pdf(request)
    client.store_signed_pdf(request.report.signed_contract_key, signed)
    return {
        "campaign": request.report.campaign_name,
        "donor": request.receipt.donor_name,
        "volunteer": request.reminder.volunteer_name,
        "download_url": client.signed_download(request.report.signed_contract_key),
    }


if __name__ == "__main__":
    print("Set INFRAI_API_KEY and provide nonprofit contract inputs to run the service.")
