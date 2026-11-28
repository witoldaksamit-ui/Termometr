"""Generuje colors.py: palety pasków LED w stylu skali temperatury z Windy.

Uruchom z katalogu projektu (bez sudo, nie dotyka diod):
    python3 tools/make_colors.py          # nadpisuje colors.py
    python3 tools/make_colors.py --print  # tylko wypisuje wynik

Założenia:
- Kolory bazowe pochodzą ze skali Windy (odczytane z jej paska legendy).
- Między 0 °C a +1 °C jest wyraźny przeskok: 0 °C = niebieski, +1 °C = zielony.
- Skala domowa (10–30 °C) to ta sama skala co zewnętrzna (-20…+40 °C), tylko
  "ściśnięta" 3 razy: 1 °C w domu = 3 °C na zewnątrz (10→-20, 20→+10, 30→+40),
  i jest płynna – bez przeskoku (błękit przechodzi w zieleń w okolicach 16–18 °C).
- Ekran wyświetla kolory z korekcją gamma, a diody WS2812 świecą liniowo.
  Dlatego kolory są przeliczane (GAMMA) i rozjaśniane do pełnej jasności,
  inaczej na diodach wychodzą blade, prawie białe. Gorący koniec skali
  (od +25 °C) jest celowo ciemniejszy, jak w Windy (ciemna czerwień przy +40 °C).
"""

import argparse
from pathlib import Path

# Kolory ze skali Windy: (temperatura °C, kolor na ekranie)
WINDY_STOPS = [
    (-20, 0x9186CF),  # fiolet
    (-18, 0x939ED2),
    (-15, 0x96CCD8),  # jasny błękit (szron)
    (-10, 0x80CBC5),
    (-5, 0x67B4BB),
    (-2, 0x629FC1),
    (0, 0x2A46D2),    # głęboki niebieski – ostatni kolor "mrozu" (ciemniejszy niż w Windy, dla kontrastu)
    (0.5, 0x3CA03C),  # ...przeskok: od +1 °C soczysta zieleń (punkt tuż za zerem)
    (2, 0x538D55),
    (5, 0x518C3C),
    (10, 0x7A901C),   # oliwkowy
    (15, 0xAFA20D),
    (20, 0xDEAB06),   # złoty
    (25, 0xF28F07),   # pomarańczowy
    (30, 0xE15915),   # czerwono-pomarańczowy
    (35, 0xB53D10),
    (40, 0x87290A),   # ciemna czerwień
]
JUMP_AFTER = 0      # po tej temperaturze kolor przeskakuje (bez przejścia)
GAMMA = 2.2         # 1.0 = bez korekcji (kolory jak na ekranie, na diodach bledsze)
DARK_FROM = 25      # od tej temperatury kolory są przyciemniane jak w Windy
DARK_STRENGTH = 1.5

EXT_MIN, EXT_COUNT = -20, 61
INT_MIN, INT_COUNT = 10, 21
INT_TO_EXT = 3      # 1 °C w domu = 3 °C na skali zewnętrznej


def rgb(c):
    return (c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF


def windy(t: float, smooth: bool = False):
    """Kolor Windy (na ekranie) dla temperatury t, z ostrym przeskokiem po JUMP_AFTER.

    smooth=True: bez przeskoku – punkty między -5 a +5 °C są pomijane i kolor
    przechodzi płynnie z błękitu (-5 °C) w zieleń (+5 °C). Używane dla skali domowej.
    """
    stops = WINDY_STOPS
    if smooth:
        stops = [st for st in stops if not (JUMP_AFTER - 5 < st[0] < JUMP_AFTER + 5)]
    if t <= stops[0][0]:
        return rgb(stops[0][1])
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t0 <= t <= t1:
            if t0 == JUMP_AFTER and not smooth:  # odcinek przeskoku: brak przejścia
                return rgb(c1) if t > t0 else rgb(c0)
            f = (t - t0) / (t1 - t0)
            return tuple(round(a + (b - a) * f) for a, b in zip(rgb(c0), rgb(c1)))
    return rgb(stops[-1][1])


def to_led(t: float, color) -> int:
    """Przelicza kolor z ekranu na wartości dla diody: gamma + pełna jasność (+ przyciemnienie gorących)."""
    lin = [255 * (c / 255) ** GAMMA for c in color]
    peak = max(lin) or 1
    scale = 255 / peak
    if t >= DARK_FROM:
        ref = max(windy(DARK_FROM, smooth=True))
        scale *= min(1.0, max(color) / ref) ** DARK_STRENGTH
    r, g, b = (min(255, round(c * scale)) for c in lin)
    return (r << 16) | (g << 8) | b


def build():
    ext = [(EXT_MIN + i, to_led(EXT_MIN + i, windy(EXT_MIN + i))) for i in range(EXT_COUNT)]
    inner = []
    for i in range(INT_COUNT):
        t_in = INT_MIN + i
        t_ext = EXT_MIN + (t_in - INT_MIN) * INT_TO_EXT
        inner.append((t_in, t_ext, to_led(t_ext, windy(t_ext, smooth=True))))  # skala domowa: płynnie, bez przeskoku
    return ext, inner


def render(ext, inner) -> str:
    lines = [
        '"""Palety kolorów dla pasków LED (wygenerowane przez tools/make_colors.py – zmieniaj tam).',
        "",
        "Każda lista ma jeden kolor na jedną diodę. Dioda o indeksie i zapala się,",
        "gdy temperatura jest równa lub wyższa niż temperatura podana w komentarzu.",
        "Kolory w stylu skali temperatury Windy, z wyraźnym przeskokiem między 0 a +1 °C.",
        "Skala domowa to ta sama skala ściśnięta 3 razy (w nawiasie odpowiednik zewnętrzny), płynna, bez przeskoku.",
        '"""',
        "",
        f"COLORS_EXT = [  # temperatura zewnętrzna, od {EXT_MIN} °C ({EXT_COUNT} diod)",
    ]
    lines += [f"    0x{c:06X},  # {t:+d} °C" for t, c in ext]
    lines += ["]", "", f"COLORS_INT = [  # temperatura w domu, od {INT_MIN} °C ({INT_COUNT} diod)"]
    lines += [f"    0x{c:06X},  # {t} °C  ({te:+d} °C)" for t, te, c in inner]
    lines += ["]", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generuje colors.py w stylu skali Windy")
    parser.add_argument("--print", action="store_true", help="tylko wypisz, nie zapisuj colors.py")
    args = parser.parse_args()
    text = render(*build())
    if args.print:
        print(text)
    else:
        path = Path(__file__).resolve().parent.parent / "colors.py"
        path.write_text(text, encoding="utf-8")
        print(f"Zapisano {path}")


if __name__ == "__main__":
    main()
