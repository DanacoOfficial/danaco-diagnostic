"""Mowa asystenta jak w Nexusie: Google Cloud najpierw, a przy błędzie albo pustym wyniku zapasowo lokalnie (faster-whisper i Piper).

Programy lokalne działają w osobnych jednostkach systemd na koncie bez uprawnień administratora (`asystent.mowa.uzytkownik`), z ukrytymi danymi
Nexusa i tokenami. Nagranie i tekst idą wejściem procesu, nie argumentami. Serwer bez programów Danaco (danaco-server) ustawia `asystent.mowa.mowa_serwer`:
te same programy uruchamia wtedy sąsiad przez SSH stałym poleceniem (moduł `mowa_zdalna`), a dane idą standardowym wejściem i wyjściem.
"""

import json
import re
import secrets
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .dziennik import dziennik
from .kontekst import SRODOWISKO_POLECEN
from .asystent_ustawienia import DOMYSLNE, UstawieniaWlasciciela
from .mowa_google import PRZEDROSTEK_GLOSU, BladGoogle, FfmpegZdalny, KlientGoogle
from . import mowa_zdalna
from .oczyszczanie import maskuj_tekst
from .ustawienia import Mowa, Ustawienia
from .uwierzytelnianie import BladAkcji

# Nazwa jednostki niesie port usługi (jak w terminalu i asystencie), więc usługa próbna na innym porcie nie koliduje z produkcyjną.
NAZWA_JEDNOSTKI_ROZPOZNAWANIA = "danaco-diagnostic-mowa-rozpoznawanie"
MAKS_NAGRANIA_B = 7 * 1000 * 1000
MAKS_TEKSTU_MOWY = 1200
MAKS_SYNTEZ_LOKALNYCH = 2
MAKS_SYNTEZ_GOOGLE = 4
MAKS_ROZPOZNAN_GOOGLE = 2
PROG_PUSTEGO_WYNIKU_S = 1.0
PRZEDROSTEK_GLOSU_LOKALNEGO = "lokalny:"
WZOR_GLOSU = re.compile(r"^(?:google:[A-Za-z0-9-]{1,60}|lokalny:[A-Za-z0-9_.-]{1,60})$")
NAZWY_GLOSOW_LOKALNYCH = {"pl_PL-gosia-medium": "Gosia", "pl_PL-mc_speech-medium": "Magda", "pl_PL-darkman-medium": "Marek"}
# Tyle stderr jednostki mowy trafia do dziennika usługi: wystarczy na komunikat `systemd-run`, ślad Pythona albo błąd Pipera.
MAKS_BLEDU_JEDNOSTKI_B = 2000


def poczatek_bledow(bledy: Any) -> str:
    """Początek stderr programu mowy jako jeden wiersz tekstu bez sekretów (ścieżki i wartości haseł są maskowane jak wszystko w dzienniku)."""
    if not bledy:
        return ""
    tekst = bledy[:MAKS_BLEDU_JEDNOSTKI_B].decode("utf-8", errors="replace") if isinstance(bledy, bytes) else str(bledy)[:MAKS_BLEDU_JEDNOSTKI_B]
    return maskuj_tekst(" ".join(tekst.split()))


def tekst_do_czytania(tekst: str) -> str:
    """Zamiana zapisu na mówiony, jak `spoken_text()` w Nexusie: znaczniki Markdown i adresy znikają (adres to „link”), a cała treść zostaje.

    Strona zamienia zapis przed podziałem na zdania, więc tu zostają tylko zamiany bezpieczne dla fragmentu (bez reguł początku wiersza, które zjadłyby np. „12.”)."""
    tekst = re.sub(r"```akcja.*", " ", tekst, flags=re.DOTALL)
    tekst = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", tekst)
    tekst = re.sub(r"https?://\S*[^\s.,;:!?)\]]", "link", tekst)
    tekst = re.sub(r"```.*?```", " ", tekst, flags=re.DOTALL)
    # Kod, ścieżki i nazwy techniczne w odwrotnych apostrofach nie są czytane (słuchać się ich nie da); zostaje krótkie „(szczegół na ekranie)”.
    tekst = re.sub(r"`[^`\n]{25,}`", " (szczegół na ekranie) ", tekst)
    tekst = re.sub(r"(?<![\w])/[\w.@-]+(?:/[\w.@<>-]+)+/?", " (ścieżka na ekranie) ", tekst)
    tekst = re.sub(r"```[\w-]*", " ", tekst).replace("`", "").replace("**", "").replace("__", "")
    tekst = tekst.replace("|", " ").replace("–", ", ").replace("—", ", ")
    return re.sub(r"\s+", " ", tekst).strip()


class MowaAsystenta:
    def __init__(self, ustawienia: Callable[[], Ustawienia], dostepnosc: Callable[[], tuple[bool, str | None]], katalog_roboczy: Callable[[], Path],
                 uruchom: Callable[..., subprocess.Popen] = subprocess.Popen, fabryka_klienta: Callable[..., KlientGoogle] = KlientGoogle,
                 ustawienia_wlasciciela: Callable[[], UstawieniaWlasciciela] = lambda: DOMYSLNE) -> None:
        self._ustawienia = ustawienia
        self._ustawienia_wlasciciela = ustawienia_wlasciciela
        self._dostepnosc = dostepnosc
        self._katalog_roboczy = katalog_roboczy
        self._uruchom = uruchom
        self._fabryka_klienta = fabryka_klienta
        self._klient: tuple[tuple[Path, str, FfmpegZdalny | None], KlientGoogle] | None = None
        self._blokada = threading.Lock()
        self._rozpoznawanie = threading.Semaphore(1)
        self._synteza = threading.Semaphore(MAKS_SYNTEZ_LOKALNYCH)
        self._rozpoznawanie_google = threading.Semaphore(MAKS_ROZPOZNAN_GOOGLE)
        self._synteza_google = threading.Semaphore(MAKS_SYNTEZ_GOOGLE)
        self.program_mowy: list[str] = [str(Path(__file__).with_name("mowa_rozpoznawanie.py"))]

    # --- dostępność ----------------------------------------------------------------------------------

    def _ustawienia_mowy(self) -> Mowa:
        return self._ustawienia().asystent.mowa

    def klient_google(self) -> KlientGoogle | None:
        """Klient Google, gdy plik klucza ma treść; po zmianie ustawień powstaje nowy."""
        ustawienia = self._ustawienia()
        m = ustawienia.asystent.mowa
        sasiad = ustawienia.sasiad(m.ffmpeg_serwer) if m.ffmpeg_serwer else None
        zdalny = FfmpegZdalny(sasiad.serwer, sasiad.ssh_konto, sasiad.ssh, sasiad.ssh_konfiguracja) if sasiad is not None and sasiad.ssh else None
        with self._blokada:
            if self._klient is None or self._klient[0] != (m.google_klucz, m.ffmpeg, zdalny):
                self._klient = ((m.google_klucz, m.ffmpeg, zdalny), self._fabryka_klienta(m.google_klucz, m.ffmpeg, ffmpeg_zdalny=zdalny))
            klient = self._klient[1]
        return klient if klient.dostepny() else None

    def _zdalna(self) -> mowa_zdalna.MowaZdalna | None:
        """Sąsiad z programami mowy (`asystent.mowa.mowa_serwer`) albo None, gdy mowa lokalna działa na tym serwerze."""
        return mowa_zdalna.mowa_zdalna(self._ustawienia())

    def lokalne_rozpoznawanie(self) -> bool:
        """Programy mowy są na tym serwerze albo (z `mowa_serwer`) na sąsiedzie; dostępności sąsiada nie sprawdza się przy każdym zapytaniu strony
        (to osobne połączenie SSH), tylko w samokontroli, a brak połączenia daje komunikat przy użyciu."""
        m = self._ustawienia_mowy()
        return self._zdalna() is not None or (m.python_rozpoznawania.exists() and m.model_rozpoznawania.exists())

    def lokalna_synteza(self) -> bool:
        return self._zdalna() is not None or self._ustawienia_mowy().piper.exists()

    def mozliwosci(self) -> dict[str, bool]:
        """Co działa teraz (dla strony): rozpoznawanie i synteza (Google albo lokalnie) oraz sam Google."""
        dostepny, _ = self._dostepnosc()
        wlaczona = dostepny and self._ustawienia_mowy().wlaczona
        google = wlaczona and self.klient_google() is not None
        return {"rozpoznawanie": google or (wlaczona and self.lokalne_rozpoznawanie()), "synteza": google or (wlaczona and self.lokalna_synteza()), "google": google}

    def _wlaczona(self) -> None:
        dostepny, powod = self._dostepnosc()
        if not dostepny:
            raise BladAkcji("asystent-niedostepny", powod or "Asystent jest niedostępny.")
        if not self._ustawienia_mowy().wlaczona:
            raise BladAkcji("mowa-wylaczona", "Rozmowa głosowa nie jest włączona na tym serwerze.")

    # --- głosy ----------------------------------------------------------------------------------------

    def glosy(self) -> list[dict[str, str]]:
        m = self._ustawienia_mowy()
        klient = self.klient_google()
        lista = list(klient.glosy()) if klient is not None else []
        if self.lokalna_synteza():
            lista.append({"id": PRZEDROSTEK_GLOSU_LOKALNEGO + m.glos.stem, "nazwa": f"{NAZWY_GLOSOW_LOKALNYCH.get(m.glos.stem, m.glos.stem)} (lokalny)"})
        return lista

    def konfiguracja(self) -> dict[str, Any]:
        """Dla strony: czy mowa działa, jakie są głosy i który jest domyślny (wybrany przez właściciela w oknie ustawień, inaczej z ustawień usługi,
        a w razie braku na liście — pierwszy z listy)."""
        self._wlaczona()
        glosy = self.glosy()
        identyfikatory = [g["id"] for g in glosy]
        zadany = self._ustawienia_wlasciciela().glos or self._ustawienia_mowy().glos_domyslny
        return {"dostepna": bool(identyfikatory), "glosy": glosy, "glos_domyslny": zadany if zadany in identyfikatory else (identyfikatory[0] if identyfikatory else "")}

    # --- rozpoznawanie --------------------------------------------------------------------------------

    def rozpoznaj(self, nagranie: bytes) -> tuple[str, str]:
        """Zamienia nagranie (WebM/Opus, MP4, WAV) na tekst; zwraca tekst i nazwę engine rozpoznawania mowy (`google` albo `lokalnie`)."""
        self._wlaczona()
        if not nagranie or len(nagranie) > MAKS_NAGRANIA_B:
            raise BladAkcji("zle-zadanie", "Nagranie jest puste albo za długie.")
        klient = self.klient_google()
        wynik = self._rozpoznaj_google(klient, nagranie) if klient is not None else None
        tekst, engine = (wynik, "google") if wynik is not None else (self._rozpoznaj_lokalnie(nagranie), "lokalnie")
        # Bez tego wpisu nie da się odróżnić „strona nie wysłała nagrania” od „mowa nie została rozpoznana”.
        dziennik.info(f"asystent: rozpoznano nagranie bajtow={len(nagranie)} engine={engine} znakow={len(tekst.strip())}")
        return maskuj_tekst(tekst.strip()), engine

    def _rozpoznaj_google(self, klient: KlientGoogle, nagranie: bytes) -> str | None:
        """Tekst z Google albo None, gdy trzeba spróbować lokalnie (błąd usługi albo pusty wynik przy dłuższym nagraniu)."""
        if not self._rozpoznawanie_google.acquire(blocking=False):
            raise BladAkcji("mowa-zajeta", "Poprzednie wypowiedzi są jeszcze rozpoznawane.")
        try:
            tekst, czas = klient.rozpoznaj(nagranie, frazy=self._frazy_rozpoznawania())
        except BladGoogle as blad:
            dziennik.ostrzezenie(f"asystent: rozpoznawanie Google niedostępne, próba modelem lokalnym ({maskuj_tekst(str(blad))})")
            return None
        finally:
            self._rozpoznawanie_google.release()
        if tekst or czas < PROG_PUSTEGO_WYNIKU_S or not self.lokalne_rozpoznawanie():
            return tekst
        dziennik.info(f"asystent: Google nie rozpoznał mowy ({czas:.1f} s), próba modelem lokalnym")
        return None

    def _frazy_rozpoznawania(self) -> tuple[str, ...]:
        """Nazwy serwerów z ustawień: bez podpowiedzi rozpoznawanie rozbija „danaco-nexus” na zwykłe słowa."""
        u = self._ustawienia()
        return tuple(dict.fromkeys([u.serwer, *(s.serwer for s in u.sasiedzi if not s.wylaczony)]))

    def _rozpoznaj_lokalnie(self, nagranie: bytes) -> str:
        if not self.lokalne_rozpoznawanie():
            raise BladAkcji("mowa-blad", "Nie udało się rozpoznać mowy. Spróbuj jeszcze raz albo wpisz pytanie.")
        if not self._rozpoznawanie.acquire(blocking=False):
            raise BladAkcji("mowa-zajeta", "Poprzednia wypowiedź jest jeszcze rozpoznawana.")
        try:
            m = self._ustawienia_mowy()
            zdalna = self._zdalna()
            if zdalna is not None:
                polecenie = mowa_zdalna.polecenie_ssh(zdalna, mowa_zdalna.polecenie_rozpoznawania(m, Path(self.program_mowy[-1]).read_text(encoding="utf-8")))
            else:
                program = [str(m.python_rozpoznawania), "-I", *self.program_mowy]
                polecenie = self.polecenie_izolowane(f"{NAZWA_JEDNOSTKI_ROZPOZNAWANIA}-{self._ustawienia().port}", m.limit_czasu_s, program, pamiec="3G")
            parametry = json.dumps({"model": str(m.model_rozpoznawania), "jezyk": "pl", "watki": 8}).encode("utf-8")
            kod, wyjscie, bledy = self._uruchom_z_wejsciem(polecenie, parametry + b"\n" + nagranie, m.limit_czasu_s + 15)
            self._zapisz_blad_zdalny(zdalna, kod)
            try:
                tekst = json.loads(wyjscie.splitlines()[-1])["tekst"] if kod == 0 and wyjscie.strip() else None
            except (ValueError, KeyError, IndexError, TypeError):
                tekst = None
            if not isinstance(tekst, str):
                self._zapisz_blad_programu("rozpoznawanie", kod, bledy)
                raise BladAkcji("mowa-blad", "Nie udało się rozpoznać mowy. Spróbuj jeszcze raz albo wpisz pytanie.")
            return tekst
        finally:
            self._rozpoznawanie.release()

    # --- synteza --------------------------------------------------------------------------------------

    def syntezuj(self, tekst: str, glos: str = "", tempo: float | None = None) -> tuple[bytes, str]:
        """Czyta tekst po polsku wybranym głosem i tempem (bez tempa — tempo z ustawień właściciela); zwraca dźwięk i jego typ (MP3 z Google, WAV z Piper)."""
        self._wlaczona()
        if tempo is None:
            tempo = self._ustawienia_wlasciciela().tempo
        do_czytania = tekst_do_czytania(tekst)
        if not do_czytania:
            raise BladAkcji("zle-zadanie", "Nie ma tekstu do przeczytania.")
        if len(do_czytania) > MAKS_TEKSTU_MOWY:
            raise BladAkcji("zle-zadanie", f"Tekst do przeczytania jest za długi (najwyżej {MAKS_TEKSTU_MOWY} znaków). Podziel go na części.")
        if glos and not WZOR_GLOSU.match(glos):
            raise BladAkcji("zle-zadanie", "Nieznany głos.")
        glos = glos or self.konfiguracja()["glos_domyslny"]
        klient = self.klient_google() if glos.startswith(PRZEDROSTEK_GLOSU) else None
        if klient is not None:
            dzwiek = self._syntezuj_google(klient, do_czytania, glos, tempo)
            if dzwiek is not None:
                return dzwiek, "audio/mpeg"
        return self._syntezuj_lokalnie(do_czytania, tempo), "audio/wav"

    def _syntezuj_google(self, klient: KlientGoogle, tekst: str, glos: str, tempo: float) -> bytes | None:
        if not self._synteza_google.acquire(blocking=False):
            raise BladAkcji("mowa-zajeta", "Poprzednie zdania są jeszcze czytane.")
        try:
            return klient.syntezuj(tekst, glos, tempo)
        except BladGoogle as blad:
            dziennik.ostrzezenie(f"asystent: synteza Google niedostępna, użyto głosu lokalnego ({maskuj_tekst(str(blad))})")
            return None
        finally:
            self._synteza_google.release()

    def _syntezuj_lokalnie(self, tekst: str, tempo: float = 1.0) -> bytes:
        if not self.lokalna_synteza():
            raise BladAkcji("mowa-blad", "Nie udało się przeczytać odpowiedzi na głos. Odpowiedź jest dostępna w tekście.")
        if not self._synteza.acquire(blocking=False):
            raise BladAkcji("mowa-zajeta", "Poprzednie zdanie jest jeszcze czytane.")
        try:
            m = self._ustawienia_mowy()
            zdalna = self._zdalna()
            if zdalna is not None:
                polecenie = mowa_zdalna.polecenie_ssh(zdalna, mowa_zdalna.polecenie_syntezy(m, tempo))
            else:
                # Piper wydłuża fonemy o `--length_scale`, więc tempo 1,25 to skala 0,8.
                program = [str(m.piper), "-q", "-m", str(m.glos), "--sentence_silence", "0.15", "--length_scale", f"{1 / tempo:.3f}", "-f", "-"]
                polecenie = self.polecenie_izolowane(f"danaco-diagnostic-mowa-synteza-{secrets.token_hex(4)}", m.limit_czasu_s, program, pamiec="1G")
            kod, wyjscie, bledy = self._uruchom_z_wejsciem(polecenie, tekst.encode("utf-8") + b"\n", m.limit_czasu_s + 15, binarnie=True)
            self._zapisz_blad_zdalny(zdalna, kod)
            if kod != 0 or not wyjscie.startswith(b"RIFF"):
                self._zapisz_blad_programu("synteza", kod, bledy)
                raise BladAkcji("mowa-blad", "Nie udało się przeczytać odpowiedzi na głos. Odpowiedź jest dostępna w tekście.")
            return wyjscie
        finally:
            self._synteza.release()

    @staticmethod
    def _zapisz_blad_zdalny(zdalna: mowa_zdalna.MowaZdalna | None, kod: int) -> None:
        """Powód porażki mowy na sąsiedzie (połączenie, brak programu, limit czasu) trafia do dziennika; stronie zostaje zwykły komunikat."""
        powod = mowa_zdalna.opis_bledu(zdalna, kod) if zdalna is not None else None
        if powod:
            dziennik.ostrzezenie(f"asystent: mowa lokalna przez SSH niedostępna ({powod})")

    # --- jednostki lokalne ----------------------------------------------------------------------------

    def polecenie_izolowane(self, jednostka: str, czas_max_s: int, program: list[str], pamiec: str = "2G") -> list[str]:
        """`systemd-run` programu mowy z ograniczeniami: konto bez uprawnień, system plików tylko do odczytu, ukryte dane Nexusa i tokeny."""
        u = self._ustawienia().asystent
        katalog = self._katalog_roboczy()
        wlasciwosci = [
            "NoNewPrivileges=yes", "ProtectSystem=strict", "PrivateTmp=yes", "PrivateDevices=yes", "ProtectKernelTunables=yes", "ProtectKernelModules=yes",
            "ProtectControlGroups=yes", "RestrictSUIDSGID=yes", "LockPersonality=yes", "RestrictRealtime=yes", "CapabilityBoundingSet=",
            f"MemoryMax={pamiec}", "TasksMax=256", f"RuntimeMaxSec={czas_max_s}", f"ReadWritePaths={katalog}",
            "InaccessiblePaths=" + " ".join(f"-{sciezka}" for sciezka in (*u.mowa.ukryte, u.tokeny)),
        ]
        polecenie = ["systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec", f"--unit={jednostka}", f"--description=danaco-diagnostic: {jednostka}",
                     f"--uid={u.mowa.uzytkownik}"]  # grupa: główna grupa konta (po zmianie nazwy konta grupa ma dawną nazwę)
        for wlasciwosc in wlasciwosci:
            polecenie += ["-p", wlasciwosc]
        return [*polecenie, *program]

    def _uruchom_z_wejsciem(self, polecenie: list[str], wejscie: bytes, limit_s: float, binarnie: bool = False) -> tuple[int, Any, str]:
        """Kod wyjścia, standardowe wyjście i początek stderr programu mowy (błąd startu jednostki, Pythona albo Pipera); stderr jest czytany
        w całości przez `communicate`, więc gadatliwy program nie zatrzyma się na pełnym potoku."""
        proces = self._uruchom(polecenie, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=SRODOWISKO_POLECEN)
        try:
            wyjscie, bledy = proces.communicate(wejscie, timeout=limit_s)
        except subprocess.TimeoutExpired:
            proces.kill()
            proces.communicate()
            raise BladAkcji("mowa-blad", "Przetwarzanie mowy trwało zbyt długo.") from None
        return proces.returncode, wyjscie if binarnie else wyjscie.decode("utf-8", errors="replace"), poczatek_bledow(bledy)

    @staticmethod
    def _zapisz_blad_programu(co: str, kod: int, bledy: str) -> None:
        """Dlaczego program mowy lokalnej nie oddał wyniku: kod wyjścia i początek stderr jednostki do dziennika usługi; strona dostaje zwykły komunikat."""
        dziennik.ostrzezenie(f"asystent: {co} lokalnie nieudane kod={kod} stderr={bledy or 'brak'}")
