"""Sterowanie głowicami termostatycznymi z aplikacji (przez plik na GitHubie).

Aplikacja zapisuje polecenie do sterowanie/glowica_<pokój>.json w repozytorium z danymi, np.:
    {"seq": 1765060000000, "target": 21.0}          nastawa 21,0 °C
    {"seq": 1765060000000, "on": false}             wyłącz głowicę
    {"seq": 1765060000000, "schedule": true}        praca według harmonogramu
"seq" to czas wysłania w milisekundach (unikalny numer polecenia). Termometr co
CONTROL_INTERVAL_S sprawdza pliki, wykonuje każde nowe polecenie jeden raz (numer ostatnio
wykonanego trzyma w pliku lokalnym) i od razu odczytuje głowicę, żeby aplikacja zobaczyła zmianę.
Polecenia starsze niż MAX_AGE_S są pomijane (np. wysłane, gdy Pi było wyłączone).

Klucze Tuya zostają na Pi – aplikacja zna tylko token do zapisu repozytorium z danymi.
"""

import json
import logging
import time
from pathlib import Path
from typing import Dict, Optional

log = logging.getLogger(__name__)

MAX_AGE_S = 30 * 60
TARGET_MIN, TARGET_MAX = 5.0, 30.0


def command_to_properties(cmd: dict) -> Dict[str, object]:
    """Polecenie z aplikacji -> wartości DP głowicy (Tuya). Nieprawidłowe pola są pomijane."""
    props: Dict[str, object] = {}
    if "target" in cmd:
        try:
            t = round(float(cmd["target"]) * 2) / 2   # krok 0,5 °C
        except (TypeError, ValueError):
            t = None
        if t is not None and TARGET_MIN <= t <= TARGET_MAX:
            props["set_temp"] = int(round(t * 10))
    if isinstance(cmd.get("on"), bool):
        props["switch"] = cmd["on"]
    if isinstance(cmd.get("schedule"), bool):
        props["prog_switch"] = cmd["schedule"]
    return props


class TrvController:
    def __init__(self, publisher, tuya, trvs: Dict[str, str], command_path: str, state_file: Path,
                 interval_s: int = 30) -> None:
        self.publisher = publisher
        self.tuya = tuya
        self.trvs = trvs
        self.command_path = command_path      # np. "sterowanie/glowica_{}.json"
        self.state_file = state_file
        self.interval_s = interval_s
        self._last_poll: Optional[float] = None
        self._applied = self._load_state()   # pokój -> seq ostatnio wykonanego polecenia

    def _load_state(self) -> Dict[str, int]:
        try:
            return {k: int(v) for k, v in json.loads(self.state_file.read_text()).items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def _save_state(self) -> None:
        try:
            self.state_file.write_text(json.dumps(self._applied))
        except OSError as exc:
            log.warning("Sterowanie: nie można zapisać %s: %s", self.state_file, exc)

    def poll_if_due(self) -> None:
        now = time.monotonic()
        if self._last_poll is not None and now - self._last_poll < self.interval_s:
            return
        self._last_poll = now
        for room, device_id in self.trvs.items():
            try:
                self._check(room, device_id)
            except Exception:
                log.exception("Sterowanie głowicą %s: błąd", room)

    def _check(self, room: str, device_id: str) -> None:
        text = self.publisher.read_file(self.command_path.format(room))
        if not text:
            return
        try:
            cmd = json.loads(text)
            seq = int(cmd["seq"])
        except (ValueError, KeyError, TypeError):
            log.warning("Sterowanie głowicą %s: nieprawidłowe polecenie: %.200s", room, text)
            return
        if seq <= self._applied.get(room, 0):
            return
        self._applied[room] = seq   # każde polecenie co najwyżej raz, nawet gdy się nie uda
        self._save_state()
        age = time.time() - seq / 1000
        if age > MAX_AGE_S:
            log.info("Sterowanie głowicą %s: pomijam stare polecenie (%d min): %s", room, age // 60, cmd)
            return
        props = command_to_properties(cmd)
        if not props:
            log.warning("Sterowanie głowicą %s: nic do wykonania w %s", room, cmd)
            return
        log.info("Sterowanie głowicą %s: %s -> %s", room, cmd, props)
        if self.tuya.issue(device_id, props):
            self.tuya.refresh_trvs_after(20, 90)
