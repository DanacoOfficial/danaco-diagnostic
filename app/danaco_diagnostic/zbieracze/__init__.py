"""Warstwa 3: zbieracze stanu serwera. Każdy moduł czyta jedno źródło (/proc, systemd, Docker, pliki, agent kopii) i oddaje jedną sekcję
stanu; `SEKCJE` wylicza je w kolejności zbierania, a `stan.zbierz_serwer` iteruje tablicę i składa próbkę serwera (kontrakt
`testy/kontraktowe/kontrakt/stan-ksztalt.json`). Zbieracze importują tylko warstwy 0–2 i siebie nawzajem, nigdy domen ani akcji."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..kontekst import Kontekst
from . import aktualizacje, kontenery, kontrole_zewnetrzne, kopie, kosz, maszyny, procesy, sesje, siec, uslugi, zadania, zasoby, zdrowie_dyskow

# Zbieracz sekcji: `None` oznacza brak źródła (np. usługa nie wstrzyknęła dostawcy) — sekcja jest wtedy `niedostepne` z powodem z tablicy.
Zbieracz = Callable[[Kontekst], dict[str, Any] | None]


@dataclass(frozen=True)
class Sekcja:
    """Jedna sekcja stanu serwera: klucz w stanie, zbieracz i tekst sekcji `niedostepne` na wypadek błędu zbieracza."""

    nazwa: str
    zbierz: Zbieracz
    powod_niedostepnosci: str
    # Sekcje, które muszą być zebrane wcześniej, bo zbieracz czyta ich wynik z pól `Kontekst` (`nazwy_kontenerow`, `tabela_procesow`, `pamiec_grup`)
    # albo stan składa z nich pola pochodne (`stan.zbierz_serwer`).
    po: tuple[str, ...] = ()
    # Strona czyta z sekcji listę, więc sekcja `niedostepne` ma pustą `lista`.
    z_lista: bool = False


def z_kontekstu(pole: str) -> Zbieracz:
    """Sekcja dostarczana przez usługę przez pole `Kontekst` (np. `sekcja_stron`); bez dostawcy zbieracz oddaje `None`."""

    def zbierz(k: Kontekst) -> dict[str, Any] | None:
        dostawca = getattr(k, pole, None)
        return dostawca() if dostawca is not None else None

    return zbierz


def _konfiguracja_code_cli(k: Kontekst) -> dict[str, Any] | None:
    """Sekcja `danaco_config`. Docelowo usługa wstrzykuje ją jak `sekcja_stron` (pole `Kontekst.sekcja_konfiguracji_code_cli`: W19 dodaje pole,
    W12 wstrzykuje); do tego czasu zostaje dotychczasowe wywołanie `config_raport.sekcja_stanu`. Import jest leniwy, żeby warstwa zbieraczy
    nie zależała od domeny Danaco Config przy imporcie."""
    dostawca = getattr(k, "sekcja_konfiguracji_code_cli", None)
    if dostawca is not None:
        return dostawca()
    from ..config_raport import sekcja_stanu

    return sekcja_stanu(k)


SEKCJE: tuple[Sekcja, ...] = (
    Sekcja("kontenery", kontenery.zbierz, "Docker nie odpowiada albo brak dostępu do jego gniazda.", z_lista=True),
    Sekcja("procesy", procesy.zbierz, "Nie udało się odczytać listy procesów (/proc).", po=("kontenery",)),
    Sekcja("uslugi", uslugi.zbierz, "Nie udało się odczytać usług systemd.", po=("procesy",), z_lista=True),
    # Procesor, pamięć, dyski, rozruch, jądro i nazwa systemu: `stan.zbierz_serwer` rozkłada tę sekcję na osobne pola stanu
    # i dokłada do procesora i pamięci listy procesów z sekcji `procesy`.
    Sekcja("zasoby", zasoby.zbierz, "Nie udało się odczytać zasobów serwera (/proc).", po=("procesy",)),
    Sekcja("maszyny", maszyny.zbierz, "Nie udało się odczytać stanu maszyn wirtualnych."),
    Sekcja("siec", siec.zbierz, "Nie udało się odczytać stanu sieci."),
    Sekcja("sesje", sesje.zbierz, "Nie udało się ustalić sesji Claude Code.", po=("procesy",)),
    Sekcja("kosz", kosz.zbierz, "Nie udało się odczytać stanu kosza.", po=("zasoby",)),
    Sekcja("kopie", kopie.zbierz, "Nie udało się odczytać stanu kopii zapasowych."),
    Sekcja("strony", z_kontekstu("sekcja_stron"), "Sprawdzanie stron i usług nie jest uruchomione."),
    Sekcja("zadania", zadania.zbierz, "Nie udało się odczytać zadań zaplanowanych (timerów systemd).", z_lista=True),
    Sekcja("kontrole", kontrole_zewnetrzne.zbierz, "Nie udało się odczytać wyników kontroli aplikacji."),
    Sekcja("aktualizacje", aktualizacje.zbierz, "Nie udało się odczytać stanu aktualizacji systemu."),
    Sekcja("zdrowie_dyskow", zdrowie_dyskow.zbierz, "Nie udało się odczytać stanu zdrowia dysków."),
    Sekcja("danaco_config", _konfiguracja_code_cli, "Nie udało się ustalić stanu konfiguracji Code CLI."),
)
# Pola stanu, na które `stan.zbierz_serwer` rozkłada sekcję `zasoby` (w kolejności w stanie).
POLA_ZASOBOW = ("rozruch", "jadro", "system", "procesor", "pamiec", "dyski")
