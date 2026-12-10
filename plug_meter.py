"""Pomiar energii przez gniazdko Tuya Wi-Fi z pomiarem mocy (lokalnie, bez chmury).

Gniazdko jest odpytywane w sieci domowej (tinytuya, protokół 3.5) co `interval_s` sekund.
Moc (DP 19, w dziesiątych częściach W) jest całkowana w czasie do licznika energii w Wh,
który rośnie bez końca i jest zapisywany do pliku (przetrwa restart Pi). Zużycie w danym
cyklu (np. suszenia) to różnica licznika między końcem a początkiem cyklu.

Klucz lokalny gniazdka pobieramy raz z chmury Tuya (cloud.getdevices()), nie trzymamy go w repozytorium.
"""

import json
import logging
import time
from pathlib import Path
from typing import Callable, Optional

log = logging.getLogger(__name__)

DP_POWER = "19"      # moc, W * 10
MAX_GAP_S = 120      # dłuższa przerwa w odczytach nie jest liczona (gniazdko niedostępne)


class PlugMeter:
    def __init__(self, device_id: str, ip: str, version: float, key_provider: Callable[[str], Optional[str]],
                 state_file: Path, interval_s: int = 20) -> None:
        self.device_id = device_id
        self.ip = ip
        self.version = version
        self.key_provider = key_provider    # funkcja: ID urządzenia -> lokalny klucz (z chmury Tuya)
        self.state_file = state_file
        self.interval_s = interval_s
        self.power_w: Optional[float] = None   # ostatnia zmierzona moc
        self.energy_wh = self._load()          # licznik energii (rośnie bez końca)
        self._device = None
        self._last_poll: Optional[float] = None
        self._last_sample: Optional[float] = None   # time.monotonic() ostatniego udanego odczytu
        self._last_save = 0.0

    def _load(self) -> float:
        try:
            return float(json.loads(self.state_file.read_text())["energy_wh"])
        except (OSError, ValueError, KeyError, TypeError):
            return 0.0

    def _save(self) -> None:
        try:
            self.state_file.write_text(json.dumps({"energy_wh": round(self.energy_wh, 2)}))
        except OSError as exc:
            log.warning("Gniazdko: nie można zapisać %s: %s", self.state_file, exc)

    def _get_device(self):
        if self._device is None:
            key = self.key_provider(self.device_id)
            if not key:
                return None
            import tinytuya
            dev = tinytuya.OutletDevice(self.device_id, self.ip, key, version=self.version)
            dev.set_socketTimeout(3)
            dev.set_socketRetryLimit(1)
            self._device = dev
        return self._device

    def poll_if_due(self) -> None:
        now = time.monotonic()
        if self._last_poll is not None and now - self._last_poll < self.interval_s:
            return
        self._last_poll = now
        try:
            dev = self._get_device()
            status = dev.status() if dev is not None else None
        except Exception as exc:  # noqa: BLE001 – gniazdko niedostępne nie może zatrzymać pętli
            log.warning("Gniazdko: błąd odczytu: %s", exc)
            status = None
        dps = (status or {}).get("dps") or {}
        if DP_POWER not in dps:
            if status and status.get("Err") == "914":   # zły klucz – pobierz ponownie przy następnej próbie
                self._device = None
            self.power_w = None
            self._last_sample = None
            return
        power = int(dps[DP_POWER]) / 10
        if self._last_sample is not None and self.power_w is not None:
            dt = now - self._last_sample
            if dt <= MAX_GAP_S:
                self.energy_wh += (self.power_w + power) / 2 * dt / 3600   # metoda trapezów
        self.power_w = power
        self._last_sample = now
        if now - self._last_save >= 60:
            self._save()
            self._last_save = now
