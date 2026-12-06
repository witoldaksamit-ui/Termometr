"""Suszarka: odczyt stanu zapisanego przez usługę suszarka_hon.py (plik suszarka_stan.json).

Termometr działa na Pythonie 3.9, a biblioteka hOn wymaga >= 3.10, dlatego chmurę hOn czyta
osobna usługa, a tutaj tylko czytamy jej plik. Plik starszy niż STALE_S oznacza, że usługa
nie działa – wtedy nic nie wysyłamy (na stronie zostaje ostatni znany stan).

machMode (jak w pralce): 1 gotowa, 2 suszy, 3 pauza, 4/5 opóźniony start, 6 błąd, 7 koniec;
0 lub brak łączności z chmurą = wyłączona.
"""

import json
import logging
import time
from pathlib import Path
from typing import NamedTuple, Optional

log = logging.getLogger(__name__)

RUNNING_STATES = {2, 3, 4, 5}
STALE_S = 600


class DryerState(NamedTuple):
    online: bool
    state: int = 0       # machMode
    phase: int = 0       # prPhase
    program: int = 0     # prCode
    level: int = 0       # dryLevel (stopień wysuszenia)
    remaining: int = 0   # minuty do końca
    error: int = 0       # 0 = brak błędu
    remote: bool = False # zdalne sterowanie aktywne
    door: int = 0        # doorStatus


OFFLINE = DryerState(online=False)


def state_from_json(d: dict) -> DryerState:
    mode = int(d.get("machMode", 0) or 0)
    running = mode in RUNNING_STATES
    # gdy suszy, ufamy stanowi nawet przy nieaktualnym "lastConnEvent" z chmury
    online = running or (d.get("connection") != "DISCONNECTED" and mode != 0)
    if not online:
        return OFFLINE
    try:
        err = int(str(d.get("errors", "0") or "0"), 16)
    except ValueError:
        err = 0
    return DryerState(
        online=True,
        state=mode,
        phase=int(d.get("prPhase", 0) or 0),
        program=int(d.get("prCode", 0) or 0),
        level=int(d.get("dryLevel", 0) or 0),
        remaining=int(d.get("remainingTimeMM", 0) or 0),
        error=err,
        remote=int(d.get("remoteCtrValid", 0) or 0) == 1,
        door=int(d.get("doorStatus", 0) or 0),
    )


class DryerReader:
    """Czyta plik stanu najczęściej co `interval_s`; None = brak świeżych danych."""

    def __init__(self, path: Path, interval_s: int = 60) -> None:
        self.path = path
        self.interval_s = interval_s
        self._last_poll: Optional[float] = None
        self._warned = False

    def read(self) -> Optional[DryerState]:
        try:
            d = json.loads(self.path.read_text())
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            log.warning("Suszarka: nie da się odczytać %s (%s)", self.path, exc)
            return None
        if time.time() - float(d.get("time", 0)) > STALE_S:
            if not self._warned:
                log.warning("Suszarka: plik %s jest nieaktualny – czy działa usługa suszarka?", self.path)
                self._warned = True
            return None
        self._warned = False
        return state_from_json(d)

    def read_if_due(self) -> Optional[DryerState]:
        now = time.monotonic()
        if self._last_poll is not None and now - self._last_poll < self.interval_s:
            return None
        self._last_poll = now
        return self.read()
