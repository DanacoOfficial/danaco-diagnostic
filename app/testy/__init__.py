"""Testy programu diagnostycznego (uruchomienie: `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`).

Import pakietu wycisza dziennik systemowy (`pomoce/srodowisko.py`). Łatka „usługa działa jako root” nie jest globalna: włączają ją testy, które jej
potrzebują (`srodowisko.udawaj_root()`); moduły z listy `MODULY_Z_LATKA_ROOT` (dziś pustej) dostają dopisany `setUpModule` z łatką.
"""

from .pomoce import srodowisko

srodowisko.przygotuj()
