"""Palety kolorów dla pasków LED (wygenerowane przez tools/make_colors.py – zmieniaj tam).

Każda lista ma jeden kolor na jedną diodę. Dioda o indeksie i zapala się,
gdy temperatura jest równa lub wyższa niż temperatura podana w komentarzu.
Kolory w stylu skali temperatury Windy, z wyraźnym przeskokiem między 0 a +1 °C.
Skala domowa to ta sama skala ściśnięta 3 razy (w nawiasie odpowiednik zewnętrzny), płynna, bez przeskoku.
"""

COLORS_EXT = [  # temperatura zewnętrzna, od -20 °C (61 diod)
    0x7562FF,  # -20 °C
    0x7575FF,  # -19 °C
    0x7488FF,  # -18 °C
    0x74A3FF,  # -17 °C
    0x73C2FF,  # -16 °C
    0x72E1FF,  # -15 °C
    0x70EAFF,  # -14 °C
    0x6CF4FF,  # -13 °C
    0x69FAFF,  # -12 °C
    0x63FFFA,  # -11 °C
    0x5CFFEF,  # -10 °C
    0x59FFF7,  # -9 °C
    0x55FFFC,  # -8 °C
    0x50F9FF,  # -7 °C
    0x4AF3FF,  # -6 °C
    0x45EAFF,  # -5 °C
    0x40D2FF,  # -4 °C
    0x3DBBFF,  # -3 °C
    0x39A6FF,  # -2 °C
    0x1948FF,  # -1 °C
    0x0717FF,  # +0 °C
    0x2AFF2A,  # +1 °C
    0x4FFF54,  # +2 °C
    0x4DFF43,  # +3 °C
    0x4FFF34,  # +4 °C
    0x4DFF28,  # +5 °C
    0x5DFF1F,  # +6 °C
    0x6EFF16,  # +7 °C
    0x86FF11,  # +8 °C
    0x9BFF0B,  # +9 °C
    0xB1FF07,  # +10 °C
    0xCAFF05,  # +11 °C
    0xE2FF04,  # +12 °C
    0xFBFF03,  # +13 °C
    0xFFEB02,  # +14 °C
    0xFFD701,  # +15 °C
    0xFFC601,  # +16 °C
    0xFFB500,  # +17 °C
    0xFFA600,  # +18 °C
    0xFF9900,  # +19 °C
    0xFF9000,  # +20 °C
    0xFF8000,  # +21 °C
    0xFF7300,  # +22 °C
    0xFF6600,  # +23 °C
    0xFF5B00,  # +24 °C
    0xFF5000,  # +25 °C
    0xFA4400,  # +26 °C
    0xF43900,  # +27 °C
    0xEF2F01,  # +28 °C
    0xE92601,  # +29 °C
    0xE51E01,  # +30 °C
    0xD71A01,  # +31 °C
    0xCA1801,  # +32 °C
    0xBE1401,  # +33 °C
    0xB11201,  # +34 °C
    0xA50F01,  # +35 °C
    0x990D01,  # +36 °C
    0x8D0C01,  # +37 °C
    0x800A00,  # +38 °C
    0x750900,  # +39 °C
    0x6A0800,  # +40 °C
]

COLORS_INT = [  # temperatura w domu, od 10 °C (21 diod)
    0x7562FF,  # 10 °C  (-20 °C)
    0x74A3FF,  # 11 °C  (-17 °C)
    0x70EAFF,  # 12 °C  (-14 °C)
    0x63FFFA,  # 13 °C  (-11 °C)
    0x55FFFC,  # 14 °C  (-8 °C)
    0x45EAFF,  # 15 °C  (-5 °C)
    0x4AFFC4,  # 16 °C  (-2 °C)
    0x4CFF79,  # 17 °C  (+1 °C)
    0x4CFF39,  # 18 °C  (+4 °C)
    0x6EFF16,  # 19 °C  (+7 °C)
    0xB1FF07,  # 20 °C  (+10 °C)
    0xFBFF03,  # 21 °C  (+13 °C)
    0xFFC601,  # 22 °C  (+16 °C)
    0xFF9900,  # 23 °C  (+19 °C)
    0xFF7300,  # 24 °C  (+22 °C)
    0xFF5000,  # 25 °C  (+25 °C)
    0xEF2F01,  # 26 °C  (+28 °C)
    0xD71A01,  # 27 °C  (+31 °C)
    0xB11201,  # 28 °C  (+34 °C)
    0x8D0C01,  # 29 °C  (+37 °C)
    0x6A0800,  # 30 °C  (+40 °C)
]
