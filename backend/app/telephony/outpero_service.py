import os
from pathlib import Path

import requests
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

OUTPERO_BASE_URL = "https://api.outpero.com/v1"


def create_outpero_call(
    phone: str,
    queue_id: int,
    attempt_id: int,
    name: str | None = None,
    variables: dict | None = None
):
    """
    Safely preview an Outpero call.
    dry_run is intentionally hard-coded to True.
    No real call will be placed.
    """

    api_key = os.getenv("OUTPERO_API_KEY")
    employee_id = os.getenv("OUTPERO_EMPLOYEE_ID")

    if not api_key or not employee_id:
        return {
            "success": False,
            "provider": "outpero",
            "message": "Outpero API configuration is missing"
        }

    payload = {
        "employee_id": employee_id,
        "phone": phone,
        "name": name,
        "variables": variables or {},
        "external_id": f"queue-{queue_id}-attempt-{attempt_id}",
        "dry_run": True
    }

    try:
        response = requests.post(
            f"{OUTPERO_BASE_URL}/calls",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30
        )

        response.raise_for_status()
        result = response.json()

        return {
            "success": True,
            "provider": "outpero",
            "mode": "dry_run",
            "call_id": None,
            "preview": result
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "provider": "outpero",
            "mode": "dry_run",
            "message": str(exc)
        }
