"""AR Studio sinov katalogi (plitka + oboy). MANBA: O'zbekiston bozorida keng tarqalgan standart o'lchamlar
(plitka/keramogranit 300x600, 600x600, 600x1200...; oboy rulonlari 1.06x10.05 m va 0.53x10.05 m).
Nomlar umumiy (brend/SKU TO'QILMAGAN), narx tasdiqlanmagan — 0. Tekstura — protsedurali (`style`).
Keyin VIDA Market mahsulotlari bilan almashtiriladi/to'ldiriladi (`source="market"`)."""

TILES = [
    # name, w, h, pack, finish, style, grout
    ("Marmar oq (Karrara uslubi)", 600, 600, 4, "glossy", {"pattern": "marble", "base": "#F2F2EE", "accent": "#A9A9A4", "seed": 11}, 2),
    ("Marmar kulrang", 600, 1200, 2, "glossy", {"pattern": "marble", "base": "#B8B9BA", "accent": "#6E7072", "seed": 12}, 2),
    ("Beton kulrang", 600, 600, 4, "mat", {"pattern": "concrete", "base": "#9FA1A2", "accent": "#7F8284", "seed": 13}, 3),
    ("Granit qora", 600, 600, 4, "glossy", {"pattern": "speckle", "base": "#232426", "accent": "#5B5C5E", "seed": 14}, 2),
    ("Yog'och uslubi — eman", 200, 1200, 6, "mat", {"pattern": "wood", "base": "#B98A55", "accent": "#8A5F33", "seed": 15}, 2),
    ("Yog'och uslubi — yong'oq", 150, 900, 8, "mat", {"pattern": "wood", "base": "#6F4A2E", "accent": "#442B18", "seed": 16}, 2),
    ("Bej matt (devor)", 300, 600, 8, "mat", {"pattern": "solid", "base": "#DDCFB2", "accent": "#CDBE9F", "seed": 17}, 2),
    ("Oq metro (g'isht)", 100, 300, 40, "glossy", {"pattern": "solid", "base": "#F5F5F3", "accent": "#E2E2DE", "seed": 18}, 2),
    ("Geometrik mozaika", 200, 200, 25, "mat", {"pattern": "geometric", "base": "#EDE6D6", "accent": "#2E6B52", "seed": 19}, 2),
    ("Terrakota", 300, 300, 11, "mat", {"pattern": "solid", "base": "#B9603A", "accent": "#A04F2E", "seed": 20}, 3),
    ("Zumrad yashil", 200, 200, 25, "glossy", {"pattern": "solid", "base": "#2E6B52", "accent": "#24573F", "seed": 21}, 2),
]

WALLPAPERS = [
    # name, roll_w, roll_len, repeat, match, finish, style
    ("Vinil damask (fil suyagi)", 1060, 10050, 640, "offset", "mat", {"pattern": "damask", "base": "#EFE8D8", "accent": "#C9B27A", "seed": 31}),
    ("Chiziqli kulrang", 1060, 10050, 0, "free", "mat", {"pattern": "stripes", "base": "#D9DADB", "accent": "#B4B6B8", "seed": 32}),
    ("Geometrik romb", 1060, 10050, 530, "straight", "mat", {"pattern": "diamond", "base": "#E9E4DA", "accent": "#8C8576", "seed": 33}),
    ("Beton effekti", 1060, 10050, 0, "free", "mat", {"pattern": "concrete", "base": "#A9ABAC", "accent": "#8E9193", "seed": 34}),
    ("Bolalar — bulutlar", 530, 10050, 320, "straight", "mat", {"pattern": "clouds", "base": "#DCEBF5", "accent": "#FFFFFF", "seed": 35}),
    ("Gul naqsh (flizelin)", 530, 10050, 640, "offset", "mat", {"pattern": "damask", "base": "#F4E9EC", "accent": "#C98C9C", "seed": 36}),
    ("Oddiy bej", 1060, 10050, 0, "free", "mat", {"pattern": "solid", "base": "#E4D9C3", "accent": "#D6C9AE", "seed": 37}),
    ("Zumrad barg", 1060, 10050, 530, "offset", "mat", {"pattern": "leaves", "base": "#E6EFE8", "accent": "#2E6B52", "seed": 38}),
]
