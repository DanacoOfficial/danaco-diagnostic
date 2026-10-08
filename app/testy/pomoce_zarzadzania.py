"""Wspólne pomoce testów obszarów zarządzania: rozpakowanie poleceń uruchamianych poza piaskownicą i podstawa z atrapą systemu."""

from danaco_diagnostic.poza_piaskownica import POLECENIE_POZA_PIASKOWNICA

from .test_akcje import PodstawaAkcji


def polecenie_wewnetrzne(argv: list[str]) -> list[str]:
    """Polecenie właściwe, bez opakowania w `sh -c` i `systemd-run` z `poza_piaskownica.uruchom`."""
    if argv[:3] == ["sh", "-c", 'exec "$@" 2>&1'] and tuple(argv[4:4 + len(POLECENIE_POZA_PIASKOWNICA)]) == POLECENIE_POZA_PIASKOWNICA:
        return argv[4 + len(POLECENIE_POZA_PIASKOWNICA):]
    return argv


class PodstawaZarzadzania(PodstawaAkcji):
    """Akcje z atrapą systemu: podklasa implementuje `symuluj` dla poleceń poza piaskownicą i dla pozostałych poleceń."""

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        wynik = self.symuluj(polecenie_wewnetrzne(argv))
        if wynik is None:
            return super().wykonawca(argv, czas_s)
        self.polecenia.append(argv)
        return wynik

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        return None

    def wewnetrzne(self) -> list[list[str]]:
        return [polecenie_wewnetrzne(a) for a in self.polecenia]
