"""Polecenia wykonywane poza sandboxem usługi.

Jednostka usługi ma `ProtectSystem=full`, więc /etc i /usr są dla niej tylko do odczytu, a konta, zapora i grupy
zapisują właśnie tam. Polecenie uruchomione przez `systemd-run` działa w osobnej jednostce menedżera systemd, bez tych
ograniczeń. Opis jednostki jest stały, bo domyślnie systemd opisuje jednostkę całym poleceniem (z nazwą konta czy komentarzem reguły)
i zapisuje go w dzienniku. Wynik zawiera także komunikaty błędów, bo to one tłumaczą właścicielowi odmowę systemu.
"""

from ..rdzen.kontekst import Kontekst
from ..rdzen.polecenia import polecenie_systemowe

# Początek każdego polecenia uruchamianego w osobnej jednostce systemd z wyjściem wracającym do wołającego; warianty niżej różnią się
# tylko dodatkami, więc zmiana sposobu uruchamiania poza piaskownicą dotyczy wszystkich naraz.
PRZEDROSTEK_URUCHOMIENIA_POZA_PIASKOWNICA = ("systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec")
# Wariant odczytów, których wyjście program rozbiera (kopie, apt): język C i wyjście tylko ze standardowego strumienia.
POLECENIE_ODCZYTU_POZA_SANDBOXEM = (*PRZEDROSTEK_URUCHOMIENIA_POZA_PIASKOWNICA, "-E", "LC_ALL=C")
POLECENIE_POZA_SANDBOX = (*PRZEDROSTEK_URUCHOMIENIA_POZA_PIASKOWNICA, "--setenv=LC_ALL=C", "--description=danaco-diagnostic: zarzadzanie serwerem")
# Opakowanie, w którym polecenie poza sandboxem dostawał podstawiony wykonawca (atrapa w testach): pomoce testów rozpakowują je i szukają
# poleceń właściwych. Kod produkcyjny uruchamia polecenie bez powłoki; to opakowanie dostają wyłącznie podstawieni wykonawcy.
OPAKOWANIE_PODSTAWIONEGO_WYKONAWCY = ("sh", "-c", 'exec "$@" 2>&1', "sh")
LIMIT_DOMYSLNY_S = 30.0


def uruchom(k: Kontekst, argv: list[str], limit_s: float = LIMIT_DOMYSLNY_S) -> tuple[int, str]:
    """Kod wyjścia i połączone wyjście (stdout oraz stderr) polecenia `argv` uruchomionego poza sandboxem.

    Wykonawca systemowy łączy strumienie sam, bez powłoki (`Kontekst.uruchom_z_bledami`). Wykonawca podstawiony przez wołającego
    (atrapa testów), który nie ma wariantu z błędami, dostaje polecenie w `OPAKOWANIE_PODSTAWIONEGO_WYKONAWCY`."""
    polecenie = [*POLECENIE_POZA_SANDBOX, *argv]
    if k.wykonawca is not polecenie_systemowe and k.wykonawca_z_bledami is None:
        return k.uruchom([*OPAKOWANIE_PODSTAWIONEGO_WYKONAWCY, *polecenie], limit_s)
    return k.uruchom_z_bledami(polecenie, limit_s)


def ostatni_wiersz(tekst: str, domyslny: str = "brak opisu błędu") -> str:
    """Ostatni niepusty wiersz wyjścia polecenia: zwykle to on podaje przyczynę odmowy."""
    wiersze = [w.strip() for w in tekst.splitlines() if w.strip()]
    return wiersze[-1] if wiersze else domyslny
