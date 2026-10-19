"""Repozytorium konfiguracji w katalogu testu (prawdziwy git) z katalogiem narzędzi jak w `danaco-config`: wykaz wdrożenia,
skrypt wdrożenia i skrypt testów zapisujące swoje argumenty na standardowe wyjście."""

import io
import json
import os
import stat
import subprocess
from typing import Any
from unittest import mock

from danaco_diagnostic import eksplorator, git_repozytorium, repozytorium_konfiguracji
from danaco_diagnostic.eksplorator import ZasadyKosza

from ..podstawa import PrzypadekZKatalogiem

AUTOR = git_repozytorium.Autor("Danaco Admin", "wlasciciel@example.pl")
KATALOG = "danaco-server-config"
# Plik sudoers w katalogu `accounts/sudoers.d`: plik krytyczny, który przed zapisem sprawdza `visudo`. Jego nazwa jest wspólna z cudzymi plikami testów
# (`testy/dane_config.py`, `testy/przegladarka/zrzuty-stany.cjs` budują ścieżkę ręcznie), więc zmiana na nazwę konta właściciela (`danaco-official`)
# wymaga zmiany także tam; w tym pakiecie wystarczy wtedy jedna stała.
NAZWA_PLIKU_SUDOERS = "danaco-official"
PLIK_SUDOERS = f"{KATALOG}/accounts/sudoers.d/{NAZWA_PLIKU_SUDOERS}"
PLIK_SUDOERS_NA_SERWERZE = f"/etc/sudoers.d/{NAZWA_PLIKU_SUDOERS}"
SUDOERS_TRESC = f"{NAZWA_PLIKU_SUDOERS} ALL=(ALL) NOPASSWD: ALL\n"
SUDOERS_ZMIENIONY = f"{NAZWA_PLIKU_SUDOERS} ALL=(ALL) ALL\n"
SKRYPT_WDROZENIA = """#!/bin/bash
echo "wdroz $*"
[ ! -e "$(dirname "$0")/niech-sie-nie-uda" ] || exit 3
"""
SKRYPT_TESTOW = """#!/bin/bash
echo "testy $*"
[ ! -e "$(dirname "$0")/niech-sie-nie-uda" ] || { echo "NIEZALICZONY wykaz"; exit 1; }
"""
SKRYPT_TESTOW_HOOKOW = """#!/bin/sh
echo "hooki"
"""


def operacja_poza_konfiguracja(operacja: str, parametry: Any, zasady: Any, wejscie: Any, wyjscie: Any) -> None:
    raise AssertionError(f"Operacja {operacja} nie powinna trafić do eksploratora.")


class PrzypadekZRepozytorium(PrzypadekZKatalogiem):
    """Repozytorium z dwiema rewizjami; testy podstawiają zaufany katalog nadrzędny, bo katalog testu leży w drzewie z zapisem dla grupy."""

    def setUp(self) -> None:
        super().setUp()
        zaufany = mock.patch.object(eksplorator, "nazwy_zmienia_tylko_zaufany", return_value=True)
        zaufany.start()
        self.addCleanup(zaufany.stop)
        self.korzen = self.katalog / "danaco-config"
        self.korzen.mkdir()
        self.git("init", "-q", "-b", "main", ".")
        self.zywe = self.katalog / "zywe"
        self.zywe.mkdir()
        self.zapisz_plik(".gitignore", "/secrets/\n")
        self.zapisz_plik("README.md", "opis\n")
        self.zapisz_plik("secrets/token", "tajne\n")
        self.zapisz_plik(f"{KATALOG}/deploy/manifest.tsv", "\n".join([
            "# serwer\tplik w repozytorium\tplik na serwerze\ttryb",
            f"nexus\trules/zywy.conf\t{self.zywe}/zywy.conf\tdowiazanie",
            "nexus\tsystemd/x.service\t/etc/systemd/system/x.service\tkopia",
            f"nexus\taccounts/sudoers.d/{NAZWA_PLIKU_SUDOERS}\t{PLIK_SUDOERS_NA_SERWERZE}\tkopia",
            f"server\trules/tylko-server.conf\t{self.zywe}/ts.conf\tdowiazanie",
            f"*\tskrypty\t{self.zywe}/skrypty\tdowiazanie", ""]))
        self.zapisz_plik(f"{KATALOG}/deploy/danaco-config-deploy", SKRYPT_WDROZENIA, tryb=0o755)
        self.zapisz_plik(f"{KATALOG}/tests/danaco-config-tests", SKRYPT_TESTOW, tryb=0o755)
        self.zapisz_plik(f"{KATALOG}/tests/danaco-hooki-testy", SKRYPT_TESTOW_HOOKOW, tryb=0o755)
        self.zapisz_plik(f"{KATALOG}/rules/zywy.conf", "a=1\n")
        self.zapisz_plik(f"{KATALOG}/rules/zwykly.conf", "x=1\ny=2\nz=3\n")
        self.zapisz_plik(f"{KATALOG}/rules/dane.json", '{"a": 1}\n')
        self.zapisz_plik(f"{KATALOG}/systemd/x.service", "[Unit]\nDescription=x\n")
        self.zapisz_plik(PLIK_SUDOERS, SUDOERS_TRESC)
        self.zapisz_plik(f"{KATALOG}/skrypty/uruchom.sh", "#!/bin/bash\necho ok\n", tryb=0o755)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Pierwsza rewizja")
        self.zapisz_plik(f"{KATALOG}/rules/zwykly.conf", "x=1\ny=22\nz=3\n")
        self.git("commit", "-q", "-am", "Zmiana y")
        self.konfiguracja = repozytorium_konfiguracji.Konfiguracja(str(self.korzen), AUTOR, "danaco-nexus")

    def git(self, *argumenty: str) -> str:
        wynik = subprocess.run(["/usr/bin/git", "-c", "user.name=Test", "-c", "user.email=test@example.pl", "-c", "commit.gpgsign=false", *argumenty],
                               cwd=self.korzen, capture_output=True, check=True, text=True, env={"PATH": "/usr/bin:/bin", "HOME": str(self.katalog), "LC_ALL": "C.UTF-8"})
        return wynik.stdout.strip()

    def zapisz_plik(self, sciezka: str, tresc: str, tryb: int = 0o644) -> None:
        plik = self.korzen / sciezka
        plik.parent.mkdir(parents=True, exist_ok=True)
        plik.write_text(tresc, encoding="utf-8")
        os.chmod(plik, stat.S_IMODE(tryb))

    def odczytaj(self, sciezka: str) -> str:
        return (self.korzen / sciezka).read_text(encoding="utf-8")

    def wykonaj(self, operacja: str, parametry: dict[str, Any] | None = None, tresc: str | bytes = b"") -> dict[str, Any]:
        """Operacja `konfig-*` tą samą drogą co `danaco-diagnostic pliki …`: parametry w pierwszym wierszu, treść dalej."""
        dane = tresc.encode("utf-8") if isinstance(tresc, str) else tresc
        wykonawca = repozytorium_konfiguracji.wykonawca(operacja_poza_konfiguracja, self.konfiguracja)
        wynik = wykonawca("konfig-" + operacja, parametry or {}, ZasadyKosza(None), io.BytesIO(dane), io.BytesIO())
        assert wynik is not None
        return json.loads(json.dumps(wynik))

    def rewizje(self) -> list[str]:
        return self.git("log", "--format=%s").splitlines()
