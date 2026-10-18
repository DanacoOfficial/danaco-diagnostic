"""Łatki środowiska wspólne dla całego pakietu testów, włączane raz przy imporcie pakietu `testy` (`srodowisko.przygotuj()`).

Obie łatki pochodzą z dawnego `testy/__init__.py` i działają do końca procesu testów (zachowanie bez zmian w fali 1; zdjęcie
globalnej łatki na rzecz łatek w klasach bazowych to zadanie pakietu W18):
- wpisy dziennika nie trafiają do dziennika systemowego pod identyfikatorem działającej usługi (`danaco-diagnostic`), gdzie
  wyglądałyby jak jej prawdziwe błędy; testy sprawdzające wpisy podstawiają własnego odbiorcę;
- testy dróg SSH zakładają usługę root (polecenia z `setpriv`); gałąź usługi bez roota (`sudo`) sprawdza osobny test.
"""

from unittest import mock

from danaco_diagnostic.dziennik import dziennik

_przygotowane = False


def przygotuj() -> None:
    """Włącza łatki środowiska; kolejne wywołania nic nie robią (pakiet `testy` importuje się raz na proces)."""
    global _przygotowane
    if _przygotowane:
        return
    _przygotowane = True
    dziennik.ustaw_odbiorce(lambda poziom, tekst: None)
    mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root", return_value=True).start()
