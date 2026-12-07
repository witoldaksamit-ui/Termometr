"""Sprawdzanie, czy urządzenie jest w sieci domowej (ping), np. drukarka po włączeniu kontaktu."""

import logging
import subprocess
import time
from typing import Dict, Optional

log = logging.getLogger(__name__)


def ping(ip: str, timeout_s: int = 2, tries: int = 1) -> bool:
    """True, gdy urządzenie odpowiada na ping (`tries` prób po `timeout_s` sekund)."""
    for _ in range(tries):
        try:
            res = subprocess.run(["ping", "-c", "1", "-W", str(timeout_s), ip],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout_s + 2)
            if res.returncode == 0:
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
    return False


class HostChecker:
    """Pinguje urządzenia najczęściej co `interval_s`; zwraca tylko zmiany stanu (nazwa -> online)."""

    def __init__(self, hosts: Dict[str, str], interval_s: int = 60) -> None:
        self.hosts = hosts
        self.interval_s = interval_s
        self.state: Dict[str, bool] = {}
        self._last: Optional[float] = None

    def poll_changes(self) -> Dict[str, bool]:
        now = time.monotonic()
        if self._last is not None and now - self._last < self.interval_s:
            return {}
        self._last = now
        changes = {}
        for name, ip in self.hosts.items():
            # gdy było online, przed uznaniem za offline próbujemy dwa razy (pojedyncza zgubiona odpowiedź)
            up = ping(ip, tries=2 if self.state.get(name) else 1)
            if self.state.get(name) != up:
                log.info("Sieć: %s (%s) %s", name, ip, "online" if up else "offline")
                changes[name] = up
            self.state[name] = up
        return changes
