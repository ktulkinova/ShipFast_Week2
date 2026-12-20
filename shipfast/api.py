"""T7: client for the ShipFast partner API (mock_api/server.py)."""
from __future__ import annotations

import datetime as dt
import time

import requests  # noqa: F401

try_again_codes = [429, 500, 502, 503, 504]


class ApiError(Exception):
    """Raised for API failures. `status` is the HTTP status code, or None for a timeout/connection error."""

    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


class ApiClient:
    def __init__(self, base_url, api_key, timeout=2.0, max_retries=4, backoff=0.5, sleep=time.sleep):
        """Keep every argument. Always wait with self.sleep (never time.sleep directly): tests replace it."""
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self.saved_rates = {}

    def get_json(self, path, params=None):
        """GET base_url + path with retries. Returns the parsed JSON body."""
        address = self.base_url + path
        head = {"X-API-Key": self.api_key}

        code = None
        tries = 0
        while tries <= self.max_retries:
            pause = self.backoff * 2 ** tries
            try:
                answer = requests.get(address, params=params, headers=head, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError):
                code = None
            else:
                code = answer.status_code
                if code == 200:
                    return answer.json()
                if code not in try_again_codes:
                    raise ApiError(code, answer.text)
                server_pause = answer.headers.get("Retry-After")
                if server_pause is not None:
                    pause = float(server_pause)

            if tries < self.max_retries:
                self.sleep(pause)
            tries += 1

        raise ApiError(code, "still failing after " + str(self.max_retries) + " retries")

    def get_rates(self, day: dt.date) -> dict:
        """Rates for `day` (or the closest earlier day that has rates, at most 7 days back). Cached."""
        if day in self.saved_rates:
            return self.saved_rates[day]

        for step in range(8):
            check_day = day - dt.timedelta(days=step)
            if check_day in self.saved_rates:
                found = self.saved_rates[check_day]
            else:
                try:
                    found = self.get_json("/rates", {"date": check_day.isoformat()})["rates"]
                except ApiError as problem:
                    if problem.status == 404:
                        continue
                    raise
                self.saved_rates[check_day] = found
            self.saved_rates[day] = found
            return found

        raise ApiError(404, "no rates for " + day.isoformat() + " or the 7 days before it")

    def get_rate(self, day: dt.date, currency: str) -> float:
        """Units of `currency` per 1 USD on `day`. USD is always 1.0 (no request)."""
        if currency == "USD":
            return 1.0
        return float(self.get_rates(day)[currency])

    def get_all_customers(self) -> list:
        """Every customer, following next_page until it is null."""
        people = []
        page_no = 1
        while page_no is not None:
            body = self.get_json("/customers", {"page": page_no})
            people.extend(body["items"])
            page_no = body["next_page"]
        return people
