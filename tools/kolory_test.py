"""Test kolorów: zapala jednocześnie wszystkie diody obu skal w kolorach z colors.py.

Uruchom z katalogu projektu:
    sudo python3 tools/kolory_test.py                  # jasność jak w config.py
    sudo python3 tools/kolory_test.py --jasnosc 80     # jaśniej (0-255)

Na czas testu skrypt zatrzymuje usługę termometr (żeby nie nadpisywała diod),
a po zakończeniu (Enter albo Ctrl+C) gasi diody i uruchamia ją ponownie.
"""

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from colors import COLORS_EXT, COLORS_INT  # noqa: E402
from display import LedDisplay  # noqa: E402

SERVICE = "termometr"


def service_active() -> bool:
    return subprocess.run(["systemctl", "is-active", "--quiet", SERVICE]).returncode == 0


def print_table() -> None:
    """Wypisuje numer diody, temperaturę i kolor, żeby łatwo znaleźć diodę do poprawki."""
    print("\nSkala zewnętrzna (diody 0-%d):" % (config.LED_COUNT_EXT - 1))
    for i, c in enumerate(COLORS_EXT):
        print(f"  dioda {i:2d}  {config.EXT_MIN_TEMP + i:+3d} °C  #{c:06X}")
    print("\nSkala domowa (diody %d-%d):" % (config.LED_COUNT_EXT, config.LED_COUNT - 1))
    for i, c in enumerate(COLORS_INT):
        print(f"  dioda {config.LED_COUNT_EXT + i:2d}  {config.INT_MIN_TEMP + i:+3d} °C  #{c:06X}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Zapala wszystkie diody naraz w kolorach skal")
    parser.add_argument("--jasnosc", type=int, default=config.LED_BRIGHTNESS,
                        help=f"jasność 0-255 (domyślnie {config.LED_BRIGHTNESS} z config.py)")
    args = parser.parse_args()

    was_running = service_active()
    if was_running:
        print(f"Zatrzymuję usługę {SERVICE} na czas testu...")
        subprocess.run(["systemctl", "stop", SERVICE], check=False)

    display = LedDisplay()
    try:
        display.strip.setBrightness(max(0, min(255, args.jasnosc)))
        frame = list(COLORS_EXT) + list(COLORS_INT)
        display._apply(frame)  # wszystkie diody naraz, jednym show()
        print_table()
        print(f"\nŚwieci {len(frame)} diod, jasność {args.jasnosc}. Enter albo Ctrl+C kończy test.")
        input()
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        display.clear()
        if was_running:
            print(f"Uruchamiam z powrotem usługę {SERVICE}.")
            subprocess.run(["systemctl", "start", SERVICE], check=False)


if __name__ == "__main__":
    main()
