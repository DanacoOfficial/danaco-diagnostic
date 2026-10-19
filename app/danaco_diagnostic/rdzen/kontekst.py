"""Kontekst jednej próbki stanu: pamięć między próbkami, uruchamianie poleceń przez podmienialnego wykonawcę i bezpieczne
wywołanie zbieracza.

Czas (`czas`), teksty po polsku (`teksty`), polecenia systemowe (`polecenia`) i wyjątki (`bledy`) mają własne moduły w `rdzen/`;
ten moduł reeksportuje ich nazwy, bo dawne importy `from .kontekst import iso` zostają do fali 3.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .bledy import BladLimituCzasu, BladPolecenia, BladZrodla
from .czas import STREFA_WYSWIETLANIA, czas_lokalny, iso, unix_z_iso
from .dziennik import dziennik
from .polecenia import SRODOWISKO_POLECEN, polecenie_systemowe, polecenie_systemowe_z_bledami
from .teksty import bajty_tekst, czas_trwania, liczba_z_nazwa, zakoncz_zdanie, zaokraglij

if TYPE_CHECKING:
    from ..ustawienia import Ustawienia

__all__ = [
    "BladLimituCzasu", "BladPolecenia", "BladZrodla", "Kontekst", "SRODOWISKO_POLECEN", "STREFA_WYSWIETLANIA", "bajty_tekst",
    "bezpiecznie", "czas_lokalny", "czas_trwania", "dziennik", "iso", "liczba_z_nazwa", "niedostepne", "polecenie_systemowe",
    "polecenie_systemowe_z_bledami", "sesja_uznana_za_aktywna", "unix_z_iso", "zakoncz_zdanie", "zaokraglij",
]


def sesja_uznana_za_aktywna(_: Any) -> bool:
    """Bez informacji o sesjach każdą sesję Claude Code uznajemy za aktywną, czyli krytyczną (zakończenie z ostrzeżeniem)."""
    return True


@dataclass
class Kontekst:
    """Pamięć między próbkami (liczniki do różnic, bufory) zbieracze trzymają w `poprzednia`, którą usługa przekazuje do kolejnych kontekstów."""

    ustawienia: "Ustawienia"
    poprzednia: dict[str, Any] = field(default_factory=dict)
    teraz: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    proc: Path = Path("/proc")
    sys: Path = Path("/sys")
    korzen: Path = Path("/")
    wykonawca: Callable[[list[str], float], tuple[int, str]] = polecenie_systemowe
    # Wykonawca poleceń z komunikatami błędów w wyniku (`uruchom_z_bledami`); bez niego: `wykonawca` podstawiony przez wołającego
    # (atrapa w testach dostaje wszystkie polecenia) albo `polecenie_systemowe_z_bledami` przy domyślnym wykonawcy systemowym.
    wykonawca_z_bledami: Callable[[list[str], float], tuple[int, str]] | None = None
    # Wiersze tabeli procesów (`procesy.Proces`, warstwa zbieraczy — rdzeń nie zna tego typu) odczytane raz na próbkę.
    tabela_procesow: list[Any] = field(default_factory=list)
    nazwy_kontenerow: dict[str, str] = field(default_factory=dict)
    pamiec_grup: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    potomne: dict[int, int] = field(default_factory=dict)
    sasiedzi: dict[str, Any] = field(default_factory=dict)
    sekcja_stron: Callable[[], dict[str, Any]] | None = None
    # Sekcja stanu `danaco_config` (miejsca Code CLI: zgodność z konfiguracją, wersje, uruchomienia). Rdzeń i zbieracze nie znają domeny
    # konfiguracji Code CLI, więc dostawcę ustawia kompozycja usługi (`usluga/`), tak jak `sekcja_stron`; do czasu wstrzyknięcia zbieracz
    # sięga do raportu tej domeny sam (`zbieracze._konfiguracja_code_cli`).
    sekcja_konfiguracji_code_cli: Callable[[], dict[str, Any]] | None = None
    czy_sesja_aktywna: Callable[[Any], bool] = sesja_uznana_za_aktywna
    zapisuje_historie_alarmow: bool = True
    # Wołane po każdym zakończonym poleceniu i po każdej sekcji próbki: usługa wie dzięki temu, że wolne zbieranie nadal postępuje (watchdog systemd
    # restartuje usługę dopiero przy braku postępu, a nie przy próbce wydłużonej przez przeciążony serwer).
    postep: Callable[[], None] = lambda: None
    # Adres, z którego właściciel zlecił bieżącą akcję, i sekret tej akcji (np. nowe hasło konta); sekret nie trafia do dziennika ani do wyświetlenia.
    zrodlo_zadania: str | None = None
    sekret_zadania: str | None = field(default=None, repr=False)
    # Polecenie podpisane do innego serwera w trakcie akcji (`Sasiedzi.wyslij_polecenie`): serwer, treść, limit czasu → odpowiedź; brak poza akcjami.
    polecenie_sasiada: Callable[[str, dict[str, Any], float], dict[str, Any]] | None = None

    def pamiec[T](self, klucz: str, fabryka: Callable[[], T]) -> T:
        if klucz not in self.poprzednia:
            self.poprzednia[klucz] = fabryka()
        return self.poprzednia[klucz]

    def uruchom(self, argv: list[str], czas_s: float = 5.0) -> tuple[int, str]:
        try:
            return self.wykonawca(argv, czas_s)
        finally:
            self.postep()

    def uruchom_z_bledami(self, argv: list[str], czas_s: float = 5.0) -> tuple[int, str]:
        """Jak `uruchom`, ale wynik zawiera też komunikaty błędów polecenia (stderr razem ze stdout) — bez powłoki `sh -c '… 2>&1'`."""
        wykonawca = self.wykonawca_z_bledami
        if wykonawca is None:
            wykonawca = polecenie_systemowe_z_bledami if self.wykonawca is polecenie_systemowe else self.wykonawca
        try:
            return wykonawca(argv, czas_s)
        finally:
            self.postep()

    def teraz_unix(self) -> float:
        return self.teraz.timestamp()


def niedostepne(powod: str, z_lista: bool = False) -> dict[str, Any]:
    """Sekcja stanu, której źródło zawiodło (`dokumentacja/kontrakt-api.md` › Stan serwera: `dostepne: false` z powodem)."""
    wynik: dict[str, Any] = {"dostepne": False, "powod": powod}
    if z_lista:
        wynik["lista"] = []
    return wynik


def bezpiecznie(zrodlo: str, powod: str, funkcja: Callable[[], Any], z_lista: bool = False) -> Any:
    """Wynik zbieracza albo sekcja `niedostepne`, żeby błąd jednego zbieracza nie przerywał próbki."""
    try:
        return funkcja()
    except BladZrodla as blad:
        dziennik.blad_zrodla(zrodlo, blad)
        return niedostepne(str(blad), z_lista)
    except Exception as blad:  # noqa: BLE001 — każdy inny błąd źródła też kończy się sekcją „niedostępne”
        dziennik.blad_zrodla(zrodlo, blad)
        return niedostepne(powod, z_lista)
