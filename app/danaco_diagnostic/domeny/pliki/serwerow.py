"""Eksplorator plików po stronie serwera naprawczego: zleca operacje podpolecenia `pliki` (moduł eksplorator) na tym albo innym serwerze.

Wykonanie jest w `serwery/zdalne.py`: na tym serwerze `systemd-run --pipe` poza sandboxem usługi (ProtectSystem=full zablokowałby zapis w /etc
i /usr), na innych osobne połączenie SSH i `sudo -n danaco-diagnostic pliki …`; parametry idą na standardowe wejście, a operacje tylko do odczytu
po zerwanym połączeniu (kod 255) są ponawiane raz. Pobieranie idzie przez jednorazowy token (link otwierany w przeglądarce), wysyłanie
i pobieranie strumieniem, bez trzymania całego pliku w pamięci. Tu zostają tylko listy operacji i odwzorowanie wysyłania.
"""

from typing import IO, Any

from ..serwery.zdalne import ARGUMENT_PARAMETROW, LIMIT_OPERACJI_S, OperacjeSerwerow, Pobranie, zamknij_wyjscia

__all__ = ["LIMIT_OPERACJI_S", "MAKS_WYSYLANIE_B", "OPERACJE_DO_ODCZYTU", "OPERACJE_Z_LIMITEM_JEDNOSTKI", "PlikiSerwerow", "Pobranie", "zamknij_wyjscia"]

MAKS_WYSYLANIE_B = 4 * 1000 ** 3  # tyle samo przepuszcza Caddy (request_body max_size 4GB)
OPERACJE_DO_ODCZYTU = frozenset({"lista", "tekst", "szukaj", "katalog-terminala", "kosz-lista", "kosz-rozmiar", "uprawnienia-odczyt", "uprawnienia-podglad",
                                 "wlasciwosci-odczyt", "wlasciwosci-rozmiar", "wlasciwosci-suma", "punkt-stan", "punkt-przywroc-podglad", "punkt-porownaj",
                                 "konfig-stan", "konfig-pliki", "konfig-plik", "konfig-historia", "konfig-zmiana", "konfig-roznica", "konfig-sprawdz"})
# Operacje długie i przerywane przez usługę po czasie: zabicie klienta `systemd-run` nie zatrzymuje jednostki, więc na tym serwerze
# jednostka dostaje `RuntimeMaxSec` równe limitowi usługi i systemd kończy ją sam. Na innych serwerach operacja przerywa się po
# własnym terminie (krótszym od limitu usługi), bo połączenie SSH zamknięte przez usługę nie kończy programu na drugim końcu.
OPERACJE_Z_LIMITEM_JEDNOSTKI = frozenset({"przenies", "kopiuj", "spakuj", "wlasciwosci-rozmiar", "wlasciwosci-suma", "punkt-montuj", "punkt-przywroc",
                                          "konfig-zapisz", "konfig-usun", "konfig-cofnij", "konfig-wdroz", "konfig-testy"})


class PlikiSerwerow(OperacjeSerwerow):
    grupa = "pliki"
    operacje_do_odczytu = OPERACJE_DO_ODCZYTU
    operacje_z_limitem_jednostki = OPERACJE_Z_LIMITEM_JEDNOSTKI

    def wyslij(self, serwer: str, katalog: str, nazwa: str, rozmiar: int, nadpisz: bool, dane: IO[bytes], czas_s: float) -> dict[str, Any]:
        """Przekazuje `rozmiar` bajtów z `dane` (treść żądania HTTP) do operacji `wyslij` na serwerze."""
        parametry = {"katalog": katalog, "nazwa": nazwa, "rozmiar": rozmiar, "nadpisz": nadpisz}
        return self.wykonawca.wyslij(serwer, self.grupa, ["wyslij", ARGUMENT_PARAMETROW], parametry, dane, rozmiar, czas_s,
                                     zrodlo=f"{self.grupa}-wyslij", maks_b=MAKS_WYSYLANIE_B)
