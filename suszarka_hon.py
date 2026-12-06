# /// script
# requires-python = ">=3.10"
# dependencies = ["pyhOn-2==0.17.5"]
# ///
"""Suszarka (aplikacja hOn): odczyt stanu z chmury hOn i zapis do lokalnego pliku JSON.

Osobna usługa, bo biblioteka pyhOn wymaga Pythona >= 3.10, a Termometr działa na
systemowym Pythonie 3.9. Uruchamiana przez uv (sam ściąga Pythona i bibliotekę):

    ~/.local/bin/uv run --python 3.12 suszarka_hon.py

Dane logowania hOn: plik hon.json obok skryptu (nie trafia na GitHuba):
    {"email": "adres@example.com", "password": "hasło"}

Co SUSZARKA_INTERVAL_S sekund zapisuje stan do suszarka_stan.json (atomowo),
a Termometr (dryer.py) czyta ten plik i wysyła suszarka.txt na GitHuba.
Biblioteka pyhOn jest nieoficjalna – przy błędach logowania usługa czeka i próbuje ponownie.
"""

import asyncio
import json
import logging
import os
import time
from pathlib import Path

from pyhon import Hon

HERE = Path(__file__).resolve().parent
CREDENTIALS = HERE / "hon.json"
STATE_FILE = HERE / "suszarka_stan.json"
INTERVAL_S = 60
RETRY_S = 300          # po błędzie logowania / połączenia
RELOGIN_S = 6 * 3600   # co jakiś czas logujemy się od nowa (świeża sesja)

log = logging.getLogger("suszarka")


def write_state(state: dict) -> None:
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False))
    os.replace(tmp, STATE_FILE)


def read_dryer(appliance) -> dict:
    def num(name: str) -> int:
        try:
            return int(float(appliance.get(name, 0) or 0))
        except (TypeError, ValueError):
            return 0
    conn = (appliance.attributes.get("lastConnEvent") or {}).get("category", "")
    return {
        "time": time.time(),
        "connection": conn,                     # CONNECTED / DISCONNECTED
        "machMode": num("machMode"),            # 1 gotowa, 2 suszy, 3 pauza, 4/5 opóźniony start, 6 błąd, 7 koniec
        "prPhase": num("prPhase"),
        "prCode": num("prCode"),
        "dryLevel": num("dryLevel"),
        "remainingTimeMM": num("remainingTimeMM"),
        "delayTime": num("delayTime"),
        "errors": str(appliance.get("errors", "") or ""),
        "doorStatus": num("doorStatus"),
        "remoteCtrValid": num("remoteCtrValid"),
        "programName": str(appliance.get("programName", "") or ""),
    }


async def run_session(email: str, password: str) -> None:
    async with Hon(email, password) as hon:
        dryers = [a for a in hon.appliances if a.appliance_type == "TD"]
        if not dryers:
            raise RuntimeError("Na koncie hOn nie ma suszarki (typ TD)")
        dryer = dryers[0]
        log.info("Zalogowano do hOn, suszarka: %s", dryer.model_name)
        started = time.monotonic()
        last = None
        while time.monotonic() - started < RELOGIN_S:
            await dryer.update(force=True)
            state = read_dryer(dryer)
            write_state(state)
            key = (state["connection"], state["machMode"], state["prPhase"], state["errors"])
            if key != last:
                log.info("Suszarka: %s", state)
                last = key
            await asyncio.sleep(INTERVAL_S)


async def main() -> None:
    creds = json.loads(CREDENTIALS.read_text())
    while True:
        try:
            await run_session(creds["email"], creds["password"])
        except Exception:  # noqa: BLE001 – nieoficjalne API, każdy błąd = spróbuj później
            log.exception("Błąd odczytu suszarki z hOn, ponowna próba za %d s", RETRY_S)
            await asyncio.sleep(RETRY_S)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("pyhon").setLevel(logging.WARNING)
    asyncio.run(main())
