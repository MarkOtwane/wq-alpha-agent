from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from .models import AlphaIdea


MAX_POLL_SECONDS = 1800
RETRY_STATUS = {429, 500, 502, 503, 504}


class BrainError(RuntimeError):
    """Raised when BRAIN rejects a request or a simulation ends in error."""


@dataclass(slots=True)
class BrainConfig:
    email: str
    password: str
    platform_url: str
    api_url: str
    login_path: str
    simulation_path: str
    alpha_path: str
    timeout_seconds: int
    poll_seconds: int
    mock_result_path: str = ""


class BrainClient:
    """Thin BRAIN API client.

    Auth is HTTP Basic against the authentication endpoint; BRAIN replies with a
    session cookie that the requests.Session carries on every later call. Endpoint
    paths stay configurable because account tiers differ.
    """

    def __init__(self, config: BrainConfig) -> None:
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json", "Content-Type": "application/json"})
        self._authenticated = False

    # ------------------------------------------------------------------ auth

    @property
    def is_mock(self) -> bool:
        return bool(self.config.mock_result_path)

    def auth_check(self) -> dict[str, Any]:
        if self.is_mock:
            return {"mode": "mock", "authenticated": True, "source": self.config.mock_result_path}
        detail = self.login(force=True)
        return {"mode": "remote", "authenticated": True, "user": detail.get("user", {})}

    def login(self, force: bool = False) -> dict[str, Any]:
        if self._authenticated and not force:
            return {}
        if not self.config.email or not self.config.password:
            raise BrainError("Missing BRAIN credentials — set WQ_BRAIN_EMAIL and WQ_BRAIN_PASSWORD in .env")

        url = f"{self.config.api_url.rstrip('/')}{self.config.login_path}"
        response = self.session.post(
            url,
            auth=(self.config.email, self.config.password),
            timeout=self.config.timeout_seconds,
        )
        if response.status_code == 401:
            detail = response.headers.get("WWW-Authenticate", "")
            if "persona" in detail.lower():
                raise BrainError(
                    "BRAIN requires biometric/persona verification. Complete it once in the browser "
                    "at https://platform.worldquantbrain.com then re-run."
                )
            raise BrainError("BRAIN rejected the credentials (401). Check WQ_BRAIN_EMAIL / WQ_BRAIN_PASSWORD.")
        response.raise_for_status()
        self._authenticated = True
        try:
            return response.json()
        except requests.JSONDecodeError:
            return {}

    # ------------------------------------------------------------ simulation

    def simulate(self, idea: AlphaIdea) -> dict[str, Any]:
        """Run one simulation end to end and return the completed alpha payload."""
        if self.is_mock:
            return self._load_mock_result()

        location = self.create_simulation(idea)
        simulation = self.poll_until_complete(location)

        status = str(simulation.get("status", "")).upper()
        if status in {"ERROR", "FAILED"}:
            message = simulation.get("message") or simulation.get("error") or "Simulation failed."
            raise BrainError(f"Simulation ended in {status}: {message}")

        alpha_id = simulation.get("alpha")
        if not alpha_id:
            raise BrainError(f"Completed simulation carried no alpha id. Payload: {json.dumps(simulation)[:400]}")

        return self.fetch_alpha(str(alpha_id))

    def create_simulation(self, idea: AlphaIdea) -> str:
        """POST the simulation and return the pollable Location URL."""
        self.login()
        payload = {
            "type": "REGULAR",
            "settings": idea.settings,
            "regular": idea.expression,  # plain string, never a nested object
        }
        response = self._request_with_retry(
            "POST",
            f"{self.config.api_url.rstrip('/')}{self.config.simulation_path}",
            json=payload,
        )
        location = response.headers.get("Location")
        if not location:
            try:
                data = response.json()
            except requests.JSONDecodeError as exc:
                raise BrainError("Simulation response carried no Location header and no JSON body.") from exc
            location = data.get("location") or data.get("url") or data.get("id")
        if not location:
            raise BrainError("Simulation response did not include a pollable location.")
        return str(location)

    def poll_until_complete(self, location: str) -> dict[str, Any]:
        url = location if location.startswith("http") else f"{self.config.api_url.rstrip('/')}/{location.lstrip('/')}"
        deadline = time.monotonic() + MAX_POLL_SECONDS
        while True:
            response = self._request_with_retry("GET", url)
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                # BRAIN signals "still running" with Retry-After and an empty body.
                time.sleep(self._parse_retry_after(retry_after))
                if time.monotonic() > deadline:
                    raise BrainError(f"Simulation still running after {MAX_POLL_SECONDS}s — giving up.")
                continue

            data = response.json()
            status = str(data.get("status", "")).upper()
            if status in {"COMPLETE", "COMPLETED", "DONE", "ERROR", "FAILED", "WARNING"}:
                return data
            if time.monotonic() > deadline:
                raise BrainError(f"Simulation still {status or 'PENDING'} after {MAX_POLL_SECONDS}s — giving up.")
            time.sleep(self.config.poll_seconds)

    # ----------------------------------------------------------------- alpha

    def fetch_alpha(self, alpha_id: str) -> dict[str, Any]:
        self.login()
        response = self._request_with_retry(
            "GET",
            f"{self.config.api_url.rstrip('/')}{self.config.alpha_path}/{alpha_id}",
        )
        return response.json()

    def fetch_self_correlation(self, alpha_id: str) -> dict[str, Any]:
        """Gate 8. BRAIN computes this asynchronously, so it may reply Retry-After first."""
        self.login()
        url = f"{self.config.api_url.rstrip('/')}{self.config.alpha_path}/{alpha_id}/correlations/self"
        deadline = time.monotonic() + MAX_POLL_SECONDS
        while True:
            response = self._request_with_retry("GET", url)
            retry_after = response.headers.get("Retry-After")
            if not retry_after:
                return response.json()
            if time.monotonic() > deadline:
                raise BrainError(f"Self-correlation for {alpha_id} never finished computing.")
            time.sleep(self._parse_retry_after(retry_after))

    def submit_alpha(self, alpha_id: str) -> dict[str, Any]:
        """Irreversible. Only ever reached through the confirmed CLI path."""
        self.login()
        url = f"{self.config.api_url.rstrip('/')}{self.config.alpha_path}/{alpha_id}/submit"
        # A submission POST is not safely retryable: a timeout/503 can mean
        # BRAIN accepted it but the reply was lost. Send exactly one POST.
        try:
            response = self.session.post(url, timeout=self.config.timeout_seconds)
        except requests.RequestException as exc:
            raise BrainError(
                f"Submission outcome is uncertain after one POST: {exc}. "
                "Do not retry until the alpha's BRAIN status is checked."
            ) from exc
        if response.status_code == 503:
            # BRAIN can use 503 to signal that the submission was queued.
            # Poll the submit resource with GET; the irreversible POST is not repeated.
            return self.poll_submission_until_complete(url)
        if response.status_code >= 400:
            raise BrainError(
                f"Submission outcome requires reconciliation (HTTP {response.status_code}): "
                f"{response.text[:300]}. The POST was not repeated."
            )
        location = response.headers.get("Location")
        if location:
            return self.poll_submission_until_complete(location)
        try:
            return response.json()
        except requests.JSONDecodeError:
            return {"status_code": response.status_code, "text": response.text}

    def poll_submission_until_complete(self, location: str) -> dict[str, Any]:
        """Poll the submission resource with GET only; never repeat its POST."""
        url = location if location.startswith("http") else f"{self.config.api_url.rstrip('/')}/{location.lstrip('/')}"
        deadline = time.monotonic() + MAX_POLL_SECONDS
        while True:
            response = self._request_with_retry("GET", url)
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                time.sleep(self._parse_retry_after(retry_after))
            else:
                data = response.json()
                status = str(data.get("status", "")).upper()
                if status in {"SUBMITTED", "ACTIVE", "COMPLETE", "COMPLETED", "DONE", "ERROR", "FAILED"}:
                    return data
                time.sleep(self.config.poll_seconds)
            if time.monotonic() > deadline:
                raise BrainError("Submission status remained unresolved; the POST was not repeated.")

    def fetch_alpha_checks(self, alpha_id: str) -> dict[str, Any]:
        """Fetch BRAIN's official readiness checks for this exact alpha."""
        self.login()
        url = f"{self.config.api_url.rstrip('/')}{self.config.alpha_path}/{alpha_id}/check"
        response = self._request_with_retry("GET", url)
        return response.json()

    # --------------------------------------------------------------- helpers

    def _request_with_retry(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        attempts = 4
        for attempt in range(attempts):
            # BRAIN drops long-poll connections occasionally. Left unhandled this
            # escapes as requests.ConnectionError, which callers do not catch, and
            # a transient blip kills an entire multi-simulation run.
            try:
                response = self.session.request(method, url, timeout=self.config.timeout_seconds, **kwargs)
            except requests.RequestException as exc:
                if attempt < attempts - 1:
                    time.sleep(float(2**attempt))
                    continue
                raise BrainError(f"{method} {url} failed after {attempts} attempts: {exc}") from exc
            if response.status_code == 401 and attempt < attempts - 1:
                self._authenticated = False
                self.login(force=True)
                continue
            if response.status_code in RETRY_STATUS and attempt < attempts - 1:
                wait = self._parse_retry_after(response.headers.get("Retry-After")) or float(2**attempt)
                time.sleep(wait)
                continue
            if response.status_code >= 400:
                raise BrainError(f"{method} {url} failed with {response.status_code}: {response.text[:300]}")
            return response
        raise BrainError(f"{method} {url} failed after {attempts} attempts.")

    @staticmethod
    def _parse_retry_after(value: str | None) -> float:
        if not value:
            return 0.0
        try:
            return max(float(value), 0.5)
        except ValueError:
            return 5.0

    def _load_mock_result(self) -> dict[str, Any]:
        path = Path(self.config.mock_result_path)
        if not path.exists():
            raise BrainError(f"Mock result path does not exist: {path}")
        return json.loads(path.read_text(encoding="utf-8"))
