"""Testy programu diagnostycznego: `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`

Import pakietu włącza łatki środowiska z `pomoce/srodowisko.py` (wyciszony dziennik systemowy, usługa jako root w drogach SSH).
"""

from .pomoce import srodowisko

srodowisko.przygotuj()
