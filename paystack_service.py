import requests
from flask import current_app


PAYSTACK_BASE_URL = "https://api.paystack.co"


def _headers():
    secret = current_app.config.get("PAYSTACK_SECRET_KEY", "")
    return {
        "Authorization": f"Bearer {secret}",
        "Content-Type": "application/json",
    }


def fetch_nigerian_banks():
    try:
        resp = requests.get(
            f"{PAYSTACK_BASE_URL}/bank?country=nigeria",
            headers=_headers(),
            timeout=10,
        )
        data = resp.json()
        if data.get("status"):
            return data.get("data", [])
    except Exception:
        pass

    return [
        {"name": "Access Bank", "code": "044"},
        {"name": "First Bank of Nigeria", "code": "011"},
        {"name": "Guaranty Trust Bank (GTBank)", "code": "058"},
        {"name": "United Bank for Africa (UBA)", "code": "033"},
        {"name": "Zenith Bank", "code": "057"},
        {"name": "Fidelity Bank", "code": "070"},
        {"name": "First City Monument Bank (FCMB)", "code": "214"},
        {"name": "Union Bank of Nigeria", "code": "032"},
        {"name": "Sterling Bank", "code": "232"},
        {"name": "Wema Bank", "code": "035"},
        {"name": "Stanbic IBTC Bank", "code": "221"},
        {"name": "Polaris Bank", "code": "076"},
        {"name": "Kuda Bank", "code": "50211"},
        {"name": "OPay Digital Services", "code": "999992"},
        {"name": "Moniepoint MFB", "code": "50515"},
        {"name": "PalmPay", "code": "999991"},
    ]


def resolve_account_number(account_number: str, bank_code: str):
    try:
        resp = requests.get(
            f"{PAYSTACK_BASE_URL}/bank/resolve",
            params={"account_number": account_number, "bank_code": bank_code},
            headers=_headers(),
            timeout=12,
        )
        data = resp.json()
        if data.get("status"):
            return True, data["data"].get("account_name", ""), None
        return False, None, data.get("message", "Could not resolve account number.")
    except Exception as exc:
        return False, None, f"Paystack connection error: {str(exc)}"


def create_or_update_subaccount(
    business_name: str,
    bank_code: str,
    account_number: str,
    existing_subaccount_code: str = None,
):
    """
    Registers/updates the platform owner's bank account as a Paystack subaccount.
    Percentage charge is set to 0 on the subaccount so split rules are controlled
    explicitly per transaction: 100% of program_worth_ngn goes to the platform owner
    (subaccount) and NGN 100 service charge goes to the developer's main Paystack account.
    """
    payload = {
        "business_name": business_name,
        "settlement_bank": bank_code,
        "account_number": account_number,
        "percentage_charge": 0,
    }
    try:
        if existing_subaccount_code:
            resp = requests.put(
                f"{PAYSTACK_BASE_URL}/subaccount/{existing_subaccount_code}",
                json=payload,
                headers=_headers(),
                timeout=12,
            )
        else:
            resp = requests.post(
                f"{PAYSTACK_BASE_URL}/subaccount",
                json=payload,
                headers=_headers(),
                timeout=12,
            )
        data = resp.json()
        if data.get("status"):
            return True, data["data"].get("subaccount_code"), None
        return False, None, data.get("message", "Failed to configure Paystack subaccount.")
    except Exception as exc:
        return False, None, f"Paystack subaccount API error: {str(exc)}"


def initialize_split_transaction(
    email: str,
    program_worth_ngn: float,
    service_fee_ngn: float,
    reference: str,
    callback_url: str,
    subaccount_code: str = None,
    metadata: dict = None,
):
    """
    Initializes Paystack checkout where:
    - Customer sees and pays exact `program_worth_ngn + service_fee_ngn` (e.g. 20,000 + 100 = 20,100 NGN).
    - If a `subaccount_code` (platform owner's account) is configured, a dynamic flat split
      is used so `program_worth_ngn` (in kobo) settles to the platform owner's subaccount
      and `service_fee_ngn` (100 NGN = 10,000 kobo) stays on the developer's main Paystack balance.
    """
    program_kobo = int(round(program_worth_ngn * 100))
    service_fee_kobo = int(round(service_fee_ngn * 100))
    total_kobo = program_kobo + service_fee_kobo

    payload = {
        "email": email,
        "amount": total_kobo,
        "reference": reference,
        "callback_url": callback_url,
        "currency": "NGN",
        "metadata": metadata or {},
    }

    if subaccount_code:
        payload["split"] = {
            "type": "flat",
            "bearer_type": "account",
            "subaccounts": [
                {
                    "subaccount": subaccount_code,
                    "share": program_kobo,
                }
            ],
        }

    try:
        resp = requests.post(
            f"{PAYSTACK_BASE_URL}/transaction/initialize",
            json=payload,
            headers=_headers(),
            timeout=15,
        )
        data = resp.json()
        if data.get("status"):
            return True, data["data"]["authorization_url"], None
        return False, None, data.get("message", "Unable to initialize Paystack payment.")
    except Exception as exc:
        return False, None, f"Paystack initialization error: {str(exc)}"


def verify_transaction(reference: str):
    try:
        resp = requests.get(
            f"{PAYSTACK_BASE_URL}/transaction/verify/{reference}",
            headers=_headers(),
            timeout=15,
        )
        data = resp.json()
        if data.get("status") and data["data"].get("status") == "success":
            return True, data["data"], None
        return False, data.get("data", {}), data.get("message", "Payment verification failed.")
    except Exception as exc:
        return False, {}, f"Paystack verification error: {str(exc)}"
 