"""Pralka Candy RapidÓ (simply-Fi): odczyt stanu przez lokalne API modułu Wi-Fi.

Moduł Wi-Fi pralki odpowiada w sieci domowej na http://<IP>/http-read.json?encrypted=1
tekstem szesnastkowym: JSON zaszyfrowany prostym XOR-em ze stałym kluczem (WASHER_KEY).
Wyłączona pralka (pokrętło na OFF) zwykle w ogóle nie odpowiada – to nie jest błąd,
tylko stan "wyłączona".

Znaczenie pól (statusLavatrice) za integracją Home Assistant ofalvai/home-assistant-candy:
  MachMd  – stan: 1 bezczynna, 2 pierze, 3 pauza, 4 wybór opóźnienia, 5 opóźniony start,
            6 błąd, 7/8 koniec
  PrPh    – faza: 0 stop, 1 pranie wstępne, 2 pranie, 3 płukanie, 4 ostatnie płukanie,
            5 koniec, 6 suszenie, 7 błąd, 8 para, 9 wirowanie nocne, 10 wirowanie
  Pr      – numer programu, Temp – °C, SpinSp – obroty / 100, RemTime – sekundy do końca,
  Err     – kod błędu (0 = brak), WiFiStatus – 1 gdy pokrętło na Wi-Fi (zdalne sterowanie)
"""

import json
import logging
import time
import urllib.request
from typing import NamedTuple, Optional

log = logging.getLogger(__name__)

RUNNING_STATES = {2, 3, 5}   # pierze, pauza, opóźniony start – wtedy zapisujemy częściej


class WasherState(NamedTuple):
    online: bool       # czy pralka odpowiada (False = wyłączona / poza siecią)
    state: int = 0     # MachMd
    phase: int = 0     # PrPh
    program: int = 0   # Pr
    temp: int = 0      # °C
    spin: int = 0      # obr/min
    remaining: int = 0 # minuty do końca
    error: int = 0     # Err
    remote: bool = False


OFFLINE = WasherState(online=False)


def decrypt(hex_text: str, key: bytes) -> dict:
    raw = bytes.fromhex(hex_text.strip())
    return json.loads(bytes(b ^ key[i % len(key)] for i, b in enumerate(raw)).decode("utf-8"))


def state_from_json(data: dict) -> WasherState:
    s = data.get("statusLavatrice", data)
    num = lambda k: int(float(s.get(k, 0) or 0))  # noqa: E731
    return WasherState(
        online=True,
        state=num("MachMd"),
        phase=num("PrPh"),
        program=num("Pr") if "Pr" in s else num("PrNm"),
        temp=num("Temp"),
        spin=num("SpinSp") * 100,
        remaining=round(num("RemTime") / 60),
        error=num("Err"),
        remote=s.get("WiFiStatus") == "1",
    )


class WasherReader:
    """Pyta pralkę najczęściej co `interval_s`. Brak odpowiedzi = stan OFFLINE."""

    def __init__(self, ip: str, key: str, interval_s: int = 60, timeout_s: float = 3.0) -> None:
        self.url = f"http://{ip}/http-read.json?encrypted=1"
        self.key = key.encode()
        self.interval_s = interval_s
        self.timeout_s = timeout_s
        self._last_poll = None

    def read(self) -> WasherState:
        try:
            with urllib.request.urlopen(self.url, timeout=self.timeout_s) as resp:
                text = resp.read().decode("ascii", "replace")
        except OSError:
            return OFFLINE  # wyłączona albo poza siecią
        try:
            return state_from_json(decrypt(text, self.key))
        except (ValueError, KeyError) as exc:
            log.warning("Pralka: nie udało się odczytać odpowiedzi (%s): %.80s", exc, text)
            return OFFLINE

    def read_if_due(self) -> Optional[WasherState]:
        now = time.monotonic()
        if self._last_poll is not None and now - self._last_poll < self.interval_s:
            return None
        self._last_poll = now
        return self.read()


class WasherTracker:
    """Decyduje, kiedy zapisać stan na GitHub: od razu przy zmianie stanu/fazy/błędu/łączności,
    a w trakcie prania także co `running_every_s` (aktualny czas do końca)."""

    def __init__(self, running_every_s: int = 300, offline_after: int = 3) -> None:
        self.running_every_s = running_every_s
        self.offline_after = offline_after   # tyle kolejnych braków odpowiedzi = naprawdę wyłączona
        self._last_key = None
        self._last_write = 0.0
        self._offline_count = 0

    def should_publish(self, st) -> bool:
        # moduł Wi-Fi pralki potrafi na minutę zniknąć z sieci w trakcie prania – pojedynczy
        # brak odpowiedzi nie jest "wyłączeniem", dopiero offline_after kolejnych
        if not st.online:
            self._offline_count += 1
            if self._last_key is not None and self._last_key[0] and self._offline_count < self.offline_after:
                return False
        else:
            self._offline_count = 0
        key = (st.online, st.state, st.phase, st.error, st.remote)
        now = time.monotonic()
        changed = key != self._last_key
        periodic = st.online and st.state in RUNNING_STATES and now - self._last_write >= self.running_every_s
        if changed or periodic:
            self._last_key = key
            self._last_write = now
            return True
        return False


def create_reader(ip: Optional[str], key: Optional[str], interval_s: int) -> Optional[WasherReader]:
    if not ip or not key:
        return None
    return WasherReader(ip, key, interval_s)
