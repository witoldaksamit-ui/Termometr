"""Termometr LED: pokazuje temperaturę w salonie (Aqara przez Zigbee2MQTT) i na zewnątrz
(czujnik Tuya) na paskach LED i wysyła pomiary do repozytorium GitHub.

Uruchomienie (wymaga roota ze względu na paski LED):  sudo python3 main.py
"""

import logging
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

import config
import sensors
import tuya_sensors
import washer
import dryer
import trv_control
import netcheck
from display import LedDisplay
from publisher import GithubPublisher
from tuya_sensors import TuyaReader

log = logging.getLogger("termometr")


class Thermometer:
    def __init__(self, publisher: Optional[GithubPublisher], tuya: Optional[TuyaReader] = None,
                 washer_reader: Optional[washer.WasherReader] = None,
                 dryer_reader: Optional[dryer.DryerReader] = None,
                 trv_ctrl: Optional[trv_control.TrvController] = None) -> None:
        self.publisher = publisher
        self.tuya = tuya
        self.washer = washer_reader
        self.washer_tracker = washer.WasherTracker(config.WASHER_RUNNING_PUBLISH_S)
        self.dryer = dryer_reader
        self.trv_ctrl = trv_ctrl
        self.hosts = netcheck.HostChecker(config.PLUG_HOSTS, config.PLUG_HOST_INTERVAL_S) if config.PLUG_HOSTS else None
        self.last_plugs = {}   # ostatni stan kontaktów (do zapisu przy zmianie stanu sieci)
        self.dryer_tracker = washer.WasherTracker(config.WASHER_RUNNING_PUBLISH_S)
        self.display: Optional[LedDisplay] = None
        # ostatnie znane odczyty (None do czasu pierwszego odczytu)
        self.indoor: Optional[float] = None
        self.indoor_humidity: Optional[float] = None
        self.indoor_battery: Optional[int] = None
        self.outdoor: Optional[float] = None
        # nazwa czujnika Tuya -> (temperatura, wilgotność, time.monotonic() odczytu)
        self.tuya_latest: Dict[str, Tuple[float, int, float]] = {}
        self.loops = 0

    def cycle(self) -> None:
        """Jeden obieg: odczyt, rysowanie na LED, ewentualna wysyłka na GitHub."""
        self.update_indoor()
        if self.trv_ctrl is not None:
            self.trv_ctrl.poll_if_due()   # polecenia z aplikacji (przed odczytem Tuya, żeby szybko potwierdzić)
        new_tuya = self.poll_tuya()
        new_dehumidifier = self.take_dehumidifier()
        new_thermostat = self.take_from_tuya("take_thermostat")
        new_trvs = self.take_from_tuya("take_trvs") or {}
        new_plugs = self.take_from_tuya("take_plugs") or {}
        new_washer = self.poll_washer()
        new_dryer = self.poll_dryer()
        self.update_outdoor()

        self.display.transition()
        self.display.show_temps(self.led_value(self.outdoor, config.EXT_MIN_TEMP),
                                self.led_value(self.indoor, config.INT_MIN_TEMP))

        local_time = datetime.now().strftime("%H:%M:%S")
        log.info("%s | Aqara (salon): %s °C, %s %% | Tuya %s (zewnątrz): %s °C",
                 local_time, self.indoor, self.indoor_humidity, config.OUTDOOR_TUYA_SENSOR, self.outdoor)

        if self.publisher is not None:
            for name, r in new_tuya.items():
                self.publisher.publish_room(name, r.temperature, r.humidity, r.battery)
            if new_dehumidifier is not None:
                self.publisher.publish_dehumidifier(new_dehumidifier)
            if new_thermostat is not None:
                self.publisher.publish_thermostat(new_thermostat)
            for name, trv in new_trvs.items():
                self.publisher.publish_trv(name, trv)
            host_changes = self.hosts.poll_changes() if self.hosts else {}
            for name, plug in new_plugs.items():
                self.last_plugs[name] = plug
                self.publisher.publish_plug(name, plug, self.hosts.state.get(name) if self.hosts else None)
            for name, up in host_changes.items():   # drukarka pojawiła się / zniknęła z sieci – zapis od razu
                if name in self.last_plugs and name not in new_plugs:
                    self.publisher.publish_plug(name, self.last_plugs[name], up)
            if new_washer is not None:
                self.publisher.publish_washer(new_washer)
            if new_dryer is not None:
                self.publisher.publish_dryer(new_dryer)

        self.loops += 1
        if self.loops >= config.PUBLISH_EVERY_N_LOOPS:
            self.loops = 0
            if self.publisher is not None:
                if self.indoor is None or self.outdoor is None:
                    log.warning("Brak odczytu salonu lub zewnętrznego: pomijam zapis temperatures.txt")
                else:
                    self.publisher.publish_readings(self.indoor, self.outdoor, local_time)
                if self.indoor is not None:
                    self.publisher.publish_room(config.INDOOR_ROOM_NAME, self.indoor, self.indoor_humidity,
                                               self.indoor_battery)

        time.sleep(config.LOOP_PAUSE_S)

    @staticmethod
    def led_value(temp: Optional[float], scale_min: int) -> int:
        """Wartość do narysowania na diodach. Bez odczytu skala zostaje zgaszona."""
        return round(temp) if temp is not None else scale_min - 1

    def update_indoor(self) -> None:
        """Temperatura i wilgotność w salonie z Aqara. Bez nowego odczytu zostaje ostatnia wartość."""
        reading = sensors.read_aqara()
        if reading is not None:
            self.indoor = reading.temperature
            if reading.humidity is not None:
                self.indoor_humidity = reading.humidity
            if reading.battery is not None:
                self.indoor_battery = reading.battery

    def poll_tuya(self) -> Dict[str, tuya_sensors.Reading]:
        """Odczyt czujników Tuya (najczęściej co TUYA_INTERVAL_S). Zwraca tylko NOWE odczyty.
        Żaden błąd Tuya nie może przerwać pętli ani zgasić diod."""
        if self.tuya is None:
            return {}
        try:
            readings = self.tuya.read_if_due()
        except Exception:
            log.exception("Nieoczekiwany błąd odczytu czujników Tuya")
            return {}
        now = time.monotonic()
        for name, r in readings.items():
            self.tuya_latest[name] = (r.temperature, r.humidity, now)
        return readings

    def poll_washer(self) -> Optional[washer.WasherState]:
        """Stan pralki do zapisania (tylko przy zmianie albo co kilka minut w trakcie prania), inaczej None.
        Żaden błąd pralki nie może przerwać pętli."""
        if self.washer is None:
            return None
        try:
            st = self.washer.read_if_due()
        except Exception:
            log.exception("Nieoczekiwany błąd odczytu pralki")
            return None
        if st is None or not self.washer_tracker.should_publish(st):
            return None
        log.info("Pralka: %s", st)
        return st

    def poll_dryer(self) -> Optional[dryer.DryerState]:
        """Stan suszarki do zapisania (z pliku usługi suszarka_hon.py), inaczej None."""
        if self.dryer is None:
            return None
        try:
            st = self.dryer.read_if_due()
        except Exception:
            log.exception("Nieoczekiwany błąd odczytu suszarki")
            return None
        if st is None or not self.dryer_tracker.should_publish(st):
            return None
        log.info("Suszarka: %s", st)
        return st

    def take_dehumidifier(self):
        """Nowy odczyt osuszacza z ostatniego odczytu Tuya (albo None)."""
        return self.take_from_tuya("take_dehumidifier")

    def take_from_tuya(self, method: str):
        """Nowy odczyt urządzenia (osuszacz, sterownik pieca) z ostatniego odczytu Tuya albo None."""
        take = getattr(self.tuya, method, None)
        if take is None:
            return None
        try:
            return take()
        except Exception:
            log.exception("Nieoczekiwany błąd: %s", method)
            return None

    def update_outdoor(self) -> None:
        """Temperatura zewnętrzna z czujnika Tuya OUTDOOR_TUYA_SENSOR. Gdy odczyt jest starszy
        niż OUTDOOR_MAX_AGE_S, zostaje ostatnia znana wartość (z ostrzeżeniem w logu)."""
        reading = self.tuya_latest.get(config.OUTDOOR_TUYA_SENSOR)
        if reading is None:
            return
        age = time.monotonic() - reading[2]
        if age > config.OUTDOOR_MAX_AGE_S:
            log.warning("Odczyt Tuya %s ma %d min, pokazuję ostatnią znaną temperaturę zewnętrzną",
                        config.OUTDOOR_TUYA_SENSOR, age // 60)
        self.outdoor = reading[0]

    def shutdown(self) -> None:
        if self.display is not None:
            try:
                self.display.turn_off()
            except Exception as exc:
                log.warning("Nie udało się zgasić diod: %s", exc)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # systemd zatrzymuje usługę przez SIGTERM, więc też kończymy czysto (z zgaszeniem diod)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    publisher = None
    if config.GITHUB_TOKEN:
        publisher = GithubPublisher(config.GITHUB_TOKEN, config.GITHUB_REPO, config.GITHUB_BRANCH)
    else:
        log.warning("Brak GITHUB_TOKEN: wysyłka na GitHub jest wyłączona (LED działają normalnie)")

    if publisher is not None:
        for old, new in config.TUYA_FILE_MIGRATIONS:
            try:
                publisher.migrate_room_file(old, new)
            except Exception as exc:
                log.warning("Nie udało się przenieść historii %s -> %s: %s", old, new, exc)

    tuya = tuya_sensors.create_reader()
    washer_reader = washer.create_reader(config.WASHER_IP, config.WASHER_KEY, config.WASHER_INTERVAL_S)
    dryer_reader = (dryer.DryerReader(Path(__file__).resolve().parent / config.DRYER_STATE_FILE, config.WASHER_INTERVAL_S)
                    if config.DRYER_STATE_FILE else None)
    trv_ctrl = None
    if publisher is not None and tuya is not None and (config.TRVS or config.PLUGS):
        trv_ctrl = trv_control.TrvController(publisher, tuya, config.TRVS, config.TRV_COMMAND_FILE,
                                             Path(__file__).resolve().parent / config.TRV_CONTROL_STATE,
                                             config.TRV_CONTROL_INTERVAL_S, config.PLUGS, config.PLUG_COMMAND_FILE)
    thermometer = Thermometer(publisher, tuya, washer_reader, dryer_reader, trv_ctrl)
    try:
        while True:
            try:
                if thermometer.display is None:
                    thermometer.display = LedDisplay()
                thermometer.cycle()
            except Exception:
                log.exception("Błąd w pętli głównej, ponowna próba za %s s", config.RESTART_DELAY_S)
                thermometer.display = None
                time.sleep(config.RESTART_DELAY_S)
    except (KeyboardInterrupt, SystemExit):
        log.info("Zatrzymywanie...")
    finally:
        thermometer.shutdown()


if __name__ == "__main__":
    main()
