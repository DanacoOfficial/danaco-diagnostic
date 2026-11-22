# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Alarmy z gotowego stanu serwera i progów z ustawień oraz z dziennika powiadomień o awariach usług."""

import json
import os
import re
import time
from typing import Any

from .log import dziennik
from .context import BladZrodla, Kontekst, bajty_tekst, czas_lokalny, czas_trwania, iso, liczba_z_nazwa, unix_z_iso, zakoncz_zdanie
from . import alert_history as historia_alarmow, repair_queue, alert_mutes as wyciszenia_alarmow, tasks as zadania
from .services import opis_wyniku
from .disk_health import OPERACJE_ODBUDOWY

KOLEJNOSC_POZIOMOW = {"krytyczny": 0, "ostrzezenie": 1, "informacja": 2}
MIN_WIEK_ZOMBIE_S = 3600
# Kilka nieudanych startów zdarza się przy instalacji i konfiguracji usługi; alarm dopiero przy uporczywej awarii.
MIN_RESTARTOW_DO_ALARMU = 5
# Drobna pozostałość po próbach nie wymaga reakcji; ostrzeżenie dopiero, gdy zajmuje dużo pamięci.
MIN_PAMIEC_POZOSTAWIONEGO_DO_OSTRZEZENIA_B = 512 * 1024**2
MIN_KOSZ_DO_ALARMU_B = 10 * 1024**3
# Kopia jest codzienna: brak udanej kopii dłużej niż półtorej doby to alarm krytyczny.
MAKS_WIEK_KOPII_S = 36 * 3600
PROG_ZAPELNIENIA_DYSKU_KOSZ_PROC = 80
# Automatyczne aktualizacje instalują poprawki bezpieczeństwa każdej nocy, więc dłuższe czekanie oznacza, że coś je zatrzymało.
MAKS_WIEK_POPRAWEK_BEZPIECZENSTWA_S = 3 * 86400
MAKS_WIEK_OCZEKUJACEGO_RESTARTU_S = 7 * 86400
MAX_POWIADOMIEN = 5
ODSWIEZANIE_POWIADOMIEN_S = 300
# Awaria usługi z dziennika danaco-notify jest alarmem krytycznym (powiadomienie e-mail i push z panelu) przez godzinę od ostatniego
# wpisu; danaco-notify ponawia wpis najwyżej co godzinę, więc trwająca awaria zostaje krytyczna, a jednorazowa schodzi do ostrzeżenia.
CZAS_KRYTYCZNEJ_AWARII_S = 3600
# Jednostki próbne drogi powiadomień (systemd-run --unit=danaco-proba-…): tylko informacja, bez budzenia właściciela.
PREFIKS_JEDNOSTKI_PROBNEJ = "danaco-proba-"
# Pętla restartów widoczna z przyrostu licznika NRestarts: usługa, która po starcie chwilę działa, rzadko trafia w próbkę
# w stanie auto-restart, ale licznik rośnie (tak było z danaco-mcp przez 36 h: 25 000 restartów).
OKNO_RESTARTOW_S = 3600
PROG_RESTARTOW_W_OKNIE = 5
WZOR_POWIADOMIENIA = re.compile(r"awaria: (\S+) \(wynik: ([^)]*)\)")
RADA_PAMIEC = "Zakończ zbędne procesy z listy Pamięć › Największe procesy albo nieużywane sesje Claude."
RADA_PROCESOR = "Sprawdź Procesor › Najbardziej zajęte procesy. Jeśli to chwilowe zadanie, wystarczy poczekać."
RADA_DYSK_OCZEKIWANIE = "Sprawdź, czy trwa duże kopiowanie albo kopia zapasowa. Jeśli nie, przejrzyj procesy czekające na dysk."
RADA_TUNEL = "Serwery łączą się teraz zapasowo przez SSH. Sprawdź tunel danaco-vrack na obu serwerach."
RADA_MACIERZ = (
    "Sprawdź w obszarze Dyski › Macierze i dyski, który dysk wypadł z macierzy. Wymianę dysku i dołączenie go do macierzy wykonuje "
    "administrator na serwerze; do tego czasu zrób kopię ważnych danych."
)
RADA_DYSK = "Zrób kopię ważnych danych i zaplanuj wymianę dysku. Szczegóły odczytu dysku są w obszarze Dyski › Macierze i dyski."
RADY_PROCESOW = {
    "sieroty": "Jeśli nie jest potrzebny, zakończ go na jego stronie.",
    "wiszace": "Tego procesu nie da się zakończyć. Sprawdź dysk i zamontowane udziały sieciowe.",
    "zapomniane": "Upewnij się, że nikt z niego nie korzysta, i zakończ go.",
    "zatrzymane": "Wznów go w terminalu, w którym został wstrzymany, albo zakończ.",
}



# Komunikaty agenta Veeam po angielsku: w alarmie i e-mailu po polsku.
BLEDY_KOPII = {"Snapshot overflow": "zabrakło miejsca na migawkę dysku w trakcie kopiowania"}
# „The difference storage path [/ścieżka] not found”: katalog pamięci różnicowej (migawki) zniknął, np. po sprzątaniu pamięci podręcznej.
WZOR_KATALOGU_ROZNICOWEGO = re.compile(r"difference storage path \[([^\]\n]+)\] not found", re.IGNORECASE)
# Docker stop kończy kontener sygnałem TERM (kod 143) albo, po czasie, KILL (137); to zwykłe zatrzymanie, chyba że zabrakło pamięci.
KODY_ZATRZYMANIA = (137, 143)


def kontener_z_bledem(kontener: dict[str, Any]) -> bool:
    kod = kontener.get("kod_wyjscia")
    return kod not in (None, 0) and (kod not in KODY_ZATRZYMANIA or bool(kontener.get("oom")))

def _nadrzedny(punkt: str, sciezka: str) -> bool:
    return sciezka == punkt or sciezka.startswith(punkt.rstrip("/") + "/")


def _to_samo_urzadzenie(punkt: str, sciezka: str) -> bool:
    try:
        return os.stat(punkt).st_dev == os.stat(sciezka).st_dev
    except OSError:
        return False


def dysk_kosza(dyski: Any, sciezka_kosza: str) -> dict[str, Any] | None:
    """Dysk, na którym leży kosz: ten z najdłuższym punktem montowania nadrzędnym wobec ścieżki kosza (katalog główny „/” jest nadrzędny wobec
    wszystkiego, więc nie może wygrywać z punktem bliższym), a gdy takiego nie ma — dysk na tym samym urządzeniu (lista dysków pokazuje jeden
    punkt urządzenia, katalog główny serwera, a kosz może leżeć na tym samym urządzeniu pod innym punktem)."""
    if not isinstance(dyski, list):
        return None
    z_punktem = [d for d in dyski if isinstance(d, dict) and isinstance(d.get("punkt"), str)]
    nadrzedne = [d for d in z_punktem if _nadrzedny(d["punkt"], sciezka_kosza)]
    if nadrzedne:
        return max(nadrzedne, key=lambda d: len(d["punkt"].rstrip("/")))
    return next((d for d in z_punktem if _to_samo_urzadzenie(d["punkt"], sciezka_kosza)), None)


def punkt_dysku_kosza(dyski: Any, sciezka_kosza: str) -> str | None:
    """Punkt montowania dysku kosza (patrz `dysk_kosza`); None, gdy żaden."""
    dysk = dysk_kosza(dyski, sciezka_kosza)
    return dysk["punkt"] if dysk else None


class StanAlarmow:
    def __init__(self) -> None:
        self.pierwszy_raz: dict[str, str] = {}
        self.powiadomienia: list[dict[str, Any]] = []
        self.powiadomienia_pobrano = 0.0
        self.brak_sasiada_od: dict[str, float] = {}
        # Jednostka → próbki (czas, NRestarts) z okna OKNO_RESTARTOW_S; nowa próbka tylko przy zmianie licznika.
        self.restarty: dict[str, list[tuple[float, int]]] = {}


def _lista(sekcja: Any) -> list[dict[str, Any]]:
    if isinstance(sekcja, list):
        return sekcja
    if isinstance(sekcja, dict):
        lista = sekcja.get("lista")
        return lista if isinstance(lista, list) else []
    return []


def _slownik(sekcja: Any) -> dict[str, Any]:
    return sekcja if isinstance(sekcja, dict) and sekcja.get("dostepne") is not False else {}


def _poziom(wartosc: float, progi: tuple[float, float], odwrotnie: bool = False) -> str | None:
    ostrzezenie, krytyczny = progi
    if odwrotnie:
        return "krytyczny" if wartosc <= krytyczny else "ostrzezenie" if wartosc <= ostrzezenie else None
    return "krytyczny" if wartosc >= krytyczny else "ostrzezenie" if wartosc >= ostrzezenie else None


def _czas(tekst: str | None) -> float:
    return unix_z_iso(tekst) or 0.0


def _procent(wartosc: float) -> str:
    return f"{wartosc:.0f}%" if wartosc >= 10 else f"{wartosc:.1f}%".replace(".", ",")


def _tekst_powiadomienia(jednostka: str, wynik: str) -> str:
    """Wpis „awaria: X (wynik: success)” powstaje, gdy usługa padła, ale zanim przyszło powiadomienie, systemd uruchomił ją ponownie."""
    if wynik == "success":
        return (
            f"W ostatniej dobie usługa {jednostka} na chwilę przestała działać, ale system od razu uruchomił ją ponownie. "
            "Jeśli to się powtarza, sprawdź jej dziennik."
        )
    return f"W ostatniej dobie usługa {jednostka} przestała działać. Przyczyna: {opis_wyniku(wynik)}."


class Zbieracz:
    def __init__(self, k: Kontekst, stan: dict[str, Any]) -> None:
        self.k = k
        self.stan = stan
        self.pamiec = k.pamiec("alarmy", StanAlarmow)
        self.progi = k.ustawienia.progi
        self.alarmy: list[dict[str, Any]] = []
        self.klucze: set[str] = set()
        self.teraz = iso(k.teraz_unix()) or ""

    def dodaj(self, poziom: str, obszar: str, klucz: str, tekst: str, cel: Any = None, od: str | None = None, rada: str | None = None) -> None:
        """Alarm z trwałym identyfikatorem `obszar:klucz:poziom` (adres strony szczegółów) i radą, co zrobić."""
        pelny_klucz = f"{obszar}:{klucz}:{poziom}"
        self.klucze.add(pelny_klucz)
        if pelny_klucz not in self.pamiec.pierwszy_raz:
            # Po restarcie usługi pamięć jest pusta, ale początek trwającego alarmu zna plik historii.
            self.pamiec.pierwszy_raz[pelny_klucz] = od or historia_alarmow.poczatek_trwajacego(self.k, pelny_klucz) or self.teraz
        pierwszy = self.pamiec.pierwszy_raz[pelny_klucz]
        self.alarmy.append({"id": pelny_klucz, "poziom": poziom, "obszar": obszar, "tekst": tekst, "od": od or pierwszy, "cel": cel, "rada": rada})

    def dyski(self) -> None:
        for dysk in _lista(self.stan.get("dyski")):
            punkt = dysk["punkt"]
            poziom = _poziom(dysk["uzycie_proc"], self.progi["dysk_proc"]) if dysk.get("uzycie_proc") is not None else None
            if poziom:
                self.dodaj(poziom, "dysk", punkt, (
                    f"Dysk {punkt} jest zapełniony w {_procent(dysk['uzycie_proc'])} (zostało {bajty_tekst(dysk['wolne_b'])}). "
                    "Gdy miejsce się skończy, programy nie zapiszą danych — usuń zbędne pliki."
                ), punkt, rada="Zwolnij miejsce: usuń zbędne pliki w obszarze Pliki. Usunięte pliki zajmują miejsce w koszu do najbliższego czyszczenia.")
            poziom = _poziom(dysk["inody_proc"], self.progi["inody_proc"]) if dysk.get("inody_proc") is not None else None
            if poziom:
                self.dodaj(poziom, "dysk", f"{punkt}:inody", (
                    f"Na dysku {punkt} kończy się limit liczby plików (wykorzystano {_procent(dysk['inody_proc'])} i-węzłów). "
                    "Po jego wyczerpaniu nie da się utworzyć nowego pliku, nawet przy wolnym miejscu — usuń zbędne drobne pliki, np. pamięci podręczne."
                ), punkt, rada="Na dysku jest bardzo dużo małych plików. Usuń zbędne katalogi z plikami tymczasowymi albo pamięcią podręczną.")

    def pamiec_i_swap(self) -> None:
        pamiec = _slownik(self.stan.get("pamiec"))
        if not pamiec or not pamiec.get("razem_b"):
            return
        dostepne_proc = 100.0 * pamiec["dostepne_b"] / pamiec["razem_b"]
        poziom = _poziom(dostepne_proc, self.progi["pamiec_dostepna_proc"], odwrotnie=True)
        if poziom:
            self.dodaj(poziom, "pamiec", "dostepna", (
                f"Zostało mało wolnej pamięci RAM: {_procent(dostepne_proc)} ({bajty_tekst(pamiec['dostepne_b'])}). Gdy się skończy, "
                "system zacznie zamykać programy — sprawdź, co zajmuje pamięć, i zakończ zbędne procesy."
            ), rada=RADA_PAMIEC)
        wymiana = (pamiec.get("wymiana_we_na_s") or 0) + (pamiec.get("wymiana_wy_na_s") or 0)
        poziom = _poziom(wymiana, self.progi["wymiana_strony_na_s"])
        if poziom:
            self.dodaj(poziom, "pamiec", "wymiana", (
                f"Brakuje pamięci RAM: system bez przerwy przenosi dane między pamięcią a dyskiem ({wymiana:.0f} stron na sekundę), "
                "przez co serwer zwalnia. Sprawdź, który program zajmuje najwięcej pamięci, i zakończ zbędne procesy."
            ), rada=RADA_PAMIEC)
        if pamiec.get("swap_razem_b"):
            swap_proc = 100.0 * pamiec["swap_uzyte_b"] / pamiec["swap_razem_b"]
            if _poziom(swap_proc, self.progi["swap_proc"]) and not poziom:
                self.dodaj(
                    "informacja", "pamiec", "swap",
                    f"Pamięć zapasowa na dysku (swap) jest zajęta w {_procent(swap_proc)} ({bajty_tekst(pamiec['swap_uzyte_b'])}), "
                    "ale system teraz z niej nie korzysta. To ślad wcześniejszego braku pamięci RAM, a nie bieżący problem.",
                    rada="Nic nie trzeba robić. Pamięć zapasowa zwolni się, gdy programy znów użyją tych danych albo po ich ponownym uruchomieniu.",
                )
        if pamiec.get("oom_od_rozruchu"):
            self.dodaj("informacja", "pamiec", "oom", (
                f"Od uruchomienia serwera system musiał zamknąć {liczba_z_nazwa(pamiec['oom_od_rozruchu'], 'proces', 'procesy', 'procesów')} "
                "z powodu braku pamięci RAM."
            ), rada="Sprawdź, które programy zajmują najwięcej pamięci i czy któryś nie zajmuje jej coraz więcej.")

    def procesor(self) -> None:
        procesor = _slownik(self.stan.get("procesor"))
        if not procesor:
            return
        psi = procesor.get("psi") or {}
        for pole, prog, obszar, opis, rada in (
            ("cpu_some10", "psi_cpu_some10", "procesor", "Programy czekają w kolejce na wolny procesor ({} czasu w ostatnich 10 sekundach), więc serwer zwalnia.", RADA_PROCESOR),
            (
                "pamiec_full10", "psi_pamiec_full10", "pamiec",
                "Programy stoją, bo system szuka wolnej pamięci RAM ({} czasu w ostatnich 10 sekundach). Serwer zwalnia — zakończ zbędne procesy.",
                RADA_PAMIEC,
            ),
            (
                "io_full10", "psi_io_full10", "dysk",
                "Programy stoją, bo dysk nie nadąża z odczytem i zapisem ({} czasu w ostatnich 10 sekundach). Serwer zwalnia.",
                RADA_DYSK_OCZEKIWANIE,
            ),
        ):
            wartosc = psi.get(pole)
            if wartosc is None:
                continue
            poziom = _poziom(wartosc, self.progi[prog])
            if poziom:
                self.dodaj(poziom, obszar, f"psi-{pole}", opis.format(_procent(wartosc)), rada=rada)
        if procesor.get("obciazenie") and procesor.get("watki"):
            na_watek = procesor["obciazenie"][0] / procesor["watki"]
            poziom = _poziom(na_watek, self.progi["obciazenie_na_watek"])
            if poziom:
                self.dodaj(poziom, "procesor", "obciazenie", (
                    f"Procesor jest przeciążony: na każdy jego wątek przypada średnio {na_watek:.1f}".replace(".", ",")
                    + " programu chcącego pracować (ostatnia minuta), więc część programów czeka w kolejce."
                ), rada=RADA_PROCESOR)

    def _petla_restartow(self, nazwa: str, restarty: Any, teraz: float) -> tuple[int, float] | None:
        """(przyrost NRestarts, początek okna) dla usługi, której licznik restartów urósł o co najmniej PROG_RESTARTOW_W_OKNIE
        w ostatnich OKNO_RESTARTOW_S; licznik mniejszy niż poprzednio (ręczny restart, przeładowanie) zaczyna okno od nowa."""
        if not isinstance(restarty, int) or isinstance(restarty, bool):
            return None
        probki = [p for p in self.pamiec.restarty.get(nazwa, []) if teraz - p[0] <= OKNO_RESTARTOW_S]
        if probki and restarty < probki[-1][1]:
            probki = []
        if not probki or probki[-1][1] != restarty:
            probki.append((teraz, restarty))
        self.pamiec.restarty[nazwa] = probki
        przyrost = restarty - probki[0][1]
        return (przyrost, probki[0][0]) if przyrost >= PROG_RESTARTOW_W_OKNIE else None

    def uslugi(self) -> None:
        z_zadan = zadania.uslugi_zadan(self.stan.get("zadania"))
        teraz = self.k.teraz_unix()
        widziane: set[str] = set()
        for usluga in _lista(self.stan.get("uslugi")):
            if usluga.get("dodatkowa"):
                continue
            nazwa, stan = usluga["jednostka"], usluga["stan"]
            if nazwa in z_zadan:
                continue  # awarię usługi uruchamianej przez timer opisuje alarm zadania (reguła `zadania`)
            widziane.add(nazwa)
            # Alarm z przyrostu licznika ma stały identyfikator przez całe okno, więc zastępuje alarm stanu auto-restart, który przy
            # pętli miga między próbkami (raz „uruchamia”, raz „działa”) i przez to nie doczekałby się powiadomienia.
            petla = self._petla_restartow(nazwa, usluga.get("restarty"), teraz)
            if petla:
                przyrost, od = petla
                minuty = max(1, round((teraz - od) / 60))
                self.dodaj(
                    "krytyczny", "usluga", f"{nazwa}:restarty",
                    f"Usługa {nazwa} restartuje się w kółko: {przyrost} automatycznych restartów w ciągu ostatnich {minuty} min "
                    f"(razem {usluga.get('restarty')}). Po każdym starcie chwilę działa i znowu pada.", nazwa, iso(od),
                    rada="Ponowne uruchomienie nie pomoże, dopóki przyczyna nie zostanie usunięta. Przyczynę pokaże dziennik usługi (jest na stronie usługi).",
                )
            if stan == "awaria":
                okresowa = bool(usluga.get("wyzwalacze")) or usluga.get("typ") == "oneshot"
                rada = (
                    "Nie trzeba jej uruchamiać ręcznie, bo nie musi działać stale. Jeśli błąd się powtarza, przyczynę pokaże dziennik usługi (jest na stronie usługi)."
                    if okresowa else
                    "Uruchom usługę ponownie na jej stronie. Jeśli znów się zatrzyma, przyczynę pokaże dziennik usługi (jest na stronie usługi)."
                )
                self.dodaj("ostrzezenie", "usluga", nazwa, f"Usługa {nazwa} zatrzymała się z błędem. {usluga.get('uwaga') or ''}".strip(), nazwa, usluga.get("od"), rada=rada)
            elif stan == "uruchamia" and usluga.get("pod_stan") == "auto-restart" and not petla:
                restarty = usluga.get("restarty")
                if restarty is not None and restarty < MIN_RESTARTOW_DO_ALARMU:
                    continue
                proby = f" (próbowała już {restarty} razy)" if restarty is not None else ""
                # Pętla restartów to przerwa w działaniu usługi: alarm krytyczny, więc idzie e-mailem i na telefon.
                self.dodaj(
                    "krytyczny", "usluga", nazwa,
                    f"Usługa {nazwa} nie może się uruchomić{proby}: każdy start kończy się błędem. Sprawdź jej dziennik.", nazwa,
                    rada="Ponowne uruchomienie nie pomoże, dopóki przyczyna nie zostanie usunięta. Przyczynę pokaże dziennik usługi (jest na stronie usługi).",
                )
            elif stan == "zatrzymana":
                self.dodaj(
                    "ostrzezenie", "usluga", nazwa,
                    f"Usługa {nazwa} powinna działać (uruchamia się razem z serwerem), ale jest zatrzymana. Uruchom ją ponownie albo sprawdź jej dziennik.",
                    nazwa, usluga.get("od"), rada="Uruchom ją ponownie na jej stronie.",
                )
        self.pamiec.restarty = {k: v for k, v in self.pamiec.restarty.items() if k in widziane}

    def kontenery(self) -> None:
        for kontener in _lista(self.stan.get("kontenery")):
            nazwa = kontener["nazwa"]
            if kontener["stan"] == "restartuje":
                # Kontener w pętli restartów (produkcja nexus-one, nexus-mail, danaco-aio…) nie działa: alarm krytyczny.
                self.dodaj(
                    "krytyczny", "kontener", nazwa,
                    f"Kontener {nazwa} raz po raz uruchamia się od nowa, bo jego program kończy pracę z błędem. Sprawdź dziennik kontenera.", nazwa,
                    rada="Przyczynę pokaże dziennik kontenera (polecenie jest na stronie kontenera).",
                )
            elif kontener["stan"] == "dziala" and kontener.get("zdrowie") == "chory":
                self.dodaj(
                    "ostrzezenie", "kontener", nazwa,
                    f"Kontener {nazwa} działa, ale nie przechodzi własnej kontroli działania: program w środku nie odpowiada tak, jak powinien.", nazwa,
                    rada="Przyczynę pokaże dziennik kontenera (polecenie jest na stronie kontenera).",
                )
            elif kontener["stan"] == "zatrzymany" and kontener_z_bledem(kontener):
                self.dodaj(
                    "ostrzezenie", "kontener", nazwa,
                    f"Kontener {nazwa} zatrzymał się z błędem i nie działa.", nazwa, kontener.get("od"),
                    rada=(
                        "Jeśli kontener powinien działać, uruchom go ponownie (polecenie jest na stronie kontenera). "
                        "Jeśli to zadanie jednorazowe, można go usunąć."
                    ),
                )

    def procesy(self) -> None:
        procesy = _slownik(self.stan.get("procesy"))
        for zombie in procesy.get("zombie", []):
            wiek = self.k.teraz_unix() - _czas(zombie.get("od"))
            if wiek >= MIN_WIEK_ZOMBIE_S:
                rodzic = (zombie.get("rodzic") or {}).get("nazwa")
                self.dodaj(
                    "informacja", "proces", f"zombie-{zombie['pid']}",
                    f"Proces {zombie['nazwa']} (PID {zombie['pid']}) zakończył pracę, ale od {czas_trwania(wiek)} pozostaje na liście procesów (zombie), "
                    + (f"bo program nadrzędny {rodzic} nie odebrał informacji o jego końcu." if rodzic else "bo program nadrzędny nie odebrał informacji o jego końcu.")
                    + " Nie zajmuje pamięci; zniknie po zakończeniu programu nadrzędnego.",
                    zombie["pid"], zombie.get("od"),
                    rada="Zwykle nic nie trzeba robić: wpis nie zajmuje zasobów i zniknie po zakończeniu programu nadrzędnego.",
                )
        for klucz, poziom, opis in (
            (
                "sieroty", None,
                "Proces {nazwa} (PID {pid}) został po zakończonej sesji albo usuniętym katalogu i nadal zajmuje {pamiec}. "
                "Nikt na niego nie czeka — można go zakończyć.",
            ),
            (
                "wiszace", "ostrzezenie",
                "Proces {nazwa} (PID {pid}) od ponad minuty czeka na dysk lub urządzenie i nie robi postępu. "
                "Jeśli to się utrzymuje, sprawdź dysk albo udział sieciowy.",
            ),
            (
                "zapomniane", "informacja",
                "Proces {nazwa} (PID {pid}) od wielu godzin prawie nic nie robi, a zajmuje {pamiec} — wygląda na pozostałość po próbach. "
                "Jeśli nikt z niego nie korzysta, można go zakończyć.",
            ),
            (
                "zatrzymane", "informacja",
                "Proces {nazwa} (PID {pid}) jest wstrzymany i nic nie robi, dopóki ktoś go nie wznowi. "
                "Zwykle to pozostałość po przerwanej pracy w terminalu.",
            ),
        ):
            for proces in procesy.get(klucz, []):
                self.dodaj(
                    poziom or ("ostrzezenie" if (proces.get("pamiec_b") or 0) >= MIN_PAMIEC_POZOSTAWIONEGO_DO_OSTRZEZENIA_B else "informacja"), "proces", f"{klucz}-{proces['pid']}", opis.format(nazwa=proces["nazwa"], pid=proces["pid"], pamiec=bajty_tekst(proces["pamiec_b"])),
                    proces["pid"], rada=RADY_PROCESOW[klucz],
                )

    def maszyny(self) -> None:
        for strefa in _slownik(self.stan.get("maszyny")).get("strefy", []):
            for maszyna in strefa["maszyny"]:
                if maszyna["podejrzenie_zawieszenia"]:
                    cel = {"strefa": strefa["strefa"], "gniazdo": maszyna["gniazdo"]}
                    self.dodaj(
                        "ostrzezenie", "maszyna", f"{strefa['strefa']}-{maszyna['gniazdo']}",
                        f"Maszyna {strefa['strefa']} (gniazdo {maszyna['gniazdo']}): {maszyna['powod_podejrzenia']}", cel,
                        rada="Zatrzymaj maszynę na jej stronie. Wyniki pracy pozostawione na tej maszynie zostaną utracone.",
                    )

    def siec(self) -> None:
        siec = _slownik(self.stan.get("siec"))
        for interfejs in _lista(siec.get("interfejsy")):
            if interfejs["rola"] in ("vrack", "wireguard", "publiczny") and interfejs["stan"] != "dziala":
                opis, skutek = {
                    "vrack": ("prywatna sieć vRack OVH między serwerami", "Serwery mogą nie widzieć się w sieci prywatnej."),
                    "wireguard": ("tunel danaco-vrack: sieć prywatna serwerów i komputera właściciela", "Serwery łączą się wtedy zapasowo przez SSH."),
                    "publiczny": ("dostęp do internetu", "Serwer może być niedostępny z internetu."),
                }[interfejs["rola"]]
                powod = "nie istnieje na serwerze" if interfejs["stan"] == "brak" else "jest wyłączone"
                self.dodaj(
                    "krytyczny" if interfejs["rola"] == "publiczny" else "ostrzezenie", "siec", interfejs["nazwa"],
                    f"Połączenie sieciowe {interfejs['nazwa']} ({opis}) {powod}. {skutek}", interfejs["nazwa"],
                    rada=(
                        "Serwer nie ma połączenia z internetem. Sprawdź sieć w konsoli awaryjnej dostawcy (OVH)."
                        if interfejs["rola"] == "publiczny" else RADA_TUNEL
                    ),
                )
        wireguard = _slownik(siec.get("wireguard"))
        for peer in wireguard.get("peery", []):
            self.peer_wireguard(peer)
        for sasiad in _lista(siec.get("sasiedzi")):
            self.sasiad(sasiad)
        monitoring = _slownik(siec.get("monitoring_sieci"))
        for sprawdzenie in monitoring.get("sprawdzenia", []):
            stan = str(sprawdzenie.get("stan", "")).lower()
            if stan in ("brak", "awaria", "blad", "błąd"):
                self.dodaj(
                    "ostrzezenie", "siec", f"monitoring-{sprawdzenie['nazwa']}",
                    f"Monitoring sieci zgłasza problem: {sprawdzenie['nazwa']} — {sprawdzenie.get('szczegoly') or stan}.", sprawdzenie["nazwa"],
                    rada="Zobacz szczegóły sprawdzenia w obszarze Sieć.",
                )
        if monitoring and monitoring.get("wiek_s", 0) > 600:
            self.dodaj(
                "informacja", "siec", "monitoring-wiek", f"Monitoring sieci nie odświeżył wyników od {czas_trwania(monitoring['wiek_s'])}, więc mogą być nieaktualne.",
                rada="Sprawdź, czy działa zadanie monitoringu sieci prywatnej.",
            )

    def peer_wireguard(self, peer: dict[str, Any]) -> None:
        """Serwery mają stały ruch przez WireGuard, więc ich cisza to awaria; komputer właściciela łączy się tylko wtedy, gdy jest włączony."""
        nazwa = peer.get("nazwa") or peer.get("adres") or "nieznany"
        serwer = str(nazwa).startswith("danaco-")
        uzgodnienie = peer.get("ostatnie_uzgodnienie")
        if uzgodnienie is None:
            if serwer:
                self.dodaj("ostrzezenie", "siec", f"danaco-vrack-{nazwa}", f"Tunel danaco-vrack: serwer {nazwa} jeszcze ani razu nie połączył się przez sieć prywatną.", nazwa, rada=RADA_TUNEL)
            else:
                self.dodaj(
                    "informacja", "siec", f"danaco-vrack-{nazwa}",
                    f"Tunel danaco-vrack: {nazwa} jeszcze nie połączył się przez sieć prywatną — to normalne, dopóki nie zacznie z niej korzystać.", nazwa,
                    rada="Nic nie trzeba robić.",
                )
            return
        wiek = self.k.teraz_unix() - _czas(uzgodnienie)
        poziom = _poziom(wiek, self.progi["wg_uzgodnienie_s"])
        if not poziom:
            return
        if serwer:
            self.dodaj(
                poziom, "siec", f"danaco-vrack-{nazwa}",
                f"Tunel danaco-vrack: ostatnie połączenie z serwerem {nazwa} było {czas_trwania(wiek)} temu — sieć prywatna mogła się zerwać "
                "(serwery łączą się wtedy zapasowo przez SSH).", nazwa, rada=RADA_TUNEL,
            )
        else:
            self.dodaj(
                "informacja", "siec", f"danaco-vrack-{nazwa}",
                f"Tunel danaco-vrack: {nazwa} nie łączył się od {czas_trwania(wiek)} — to normalne, gdy jest wyłączony albo nie korzysta z sieci prywatnej.", nazwa,
                rada="Nic nie trzeba robić.",
            )

    def sasiad(self, sasiad: dict[str, Any]) -> None:
        """Pojedyncze nieudane odpytanie (co 15 s) to jeszcze nie awaria: alarm dopiero po progu `sasiad_brak_s` bez kontaktu.

        Bez żadnego kontaktu od startu usługi czas liczy się od pierwszej obserwacji braku połączenia.
        """
        serwer = sasiad["serwer"]
        if sasiad.get("osiagalny"):
            self.pamiec.brak_sasiada_od.pop(serwer, None)
            return
        kontakt = sasiad.get("ostatni_kontakt")
        od = _czas(kontakt) if kontakt else self.pamiec.brak_sasiada_od.setdefault(serwer, self.k.teraz_unix())
        brak_s = self.k.teraz_unix() - od
        poziom = _poziom(brak_s, self.progi["sasiad_brak_s"])
        if not poziom:
            return
        poczatek = f"Brak połączenia z serwerem {serwer}"
        powod = sasiad.get("powod") or ""
        szczegol = powod[len(poczatek):].strip(" .") if powod.startswith(poczatek) else ""
        tekst = zakoncz_zdanie(f"{poczatek} od {czas_trwania(brak_s)}" + (f" {szczegol}" if szczegol else ""))
        if powod and not powod.startswith(poczatek):
            tekst += f" {powod}"
        self.dodaj(
            poziom, "sasiad", serwer, tekst, serwer, kontakt or iso(od),
            rada="Sprawdź, czy drugi serwer działa i czy działa na nim usługa danaco-diagnostic.",
        )

    def kosz(self) -> None:
        kosz = _slownik(self.stan.get("kosz"))
        if not kosz or not kosz.get("rozmiar_b") or kosz["rozmiar_b"] < MIN_KOSZ_DO_ALARMU_B:
            return
        sciezka_kosza = kosz.get("sciezka") or str(self.k.ustawienia.kosz)
        dysk = dysk_kosza(_lista(self.stan.get("dyski")), sciezka_kosza)
        if dysk is not None:
            if (dysk.get("uzycie_proc") or 0) >= PROG_ZAPELNIENIA_DYSKU_KOSZ_PROC:
                czyszczenie = czas_lokalny(unix_z_iso(kosz.get("nastepne_czyszczenie")), "%Y-%m-%d o %H:%M")
                kiedy = f" Kosz opróżni się sam {czyszczenie}." if czyszczenie else ""
                self.dodaj(
                    "informacja", "kosz", "rozmiar", f"Kosz zajmuje {bajty_tekst(kosz['rozmiar_b'])}, a dysk {dysk['punkt']} jest zapełniony w {_procent(dysk['uzycie_proc'])}.{kiedy}",
                    rada="Nic nie trzeba robić: kosz opróżnia się sam. Jeśli miejsce jest potrzebne od razu, opróżnienie kosza zleca właściciel.",
                )

    def kopie(self) -> None:
        """Brak udanej kopii od ponad `MAKS_WIEK_KOPII_S` (albo żadnej) to alarm krytyczny; nieudana ostatnia próba
        przy świeżej udanej kopii — ostrzeżenie. Serwer bez agenta Veeam nie daje alarmu."""
        kopie = self.stan.get("kopie")
        if not isinstance(kopie, dict) or kopie.get("brak_agenta"):
            return
        if kopie.get("dostepne") is False:
            self.dodaj("ostrzezenie", "kopie", "agent", kopie.get("powod") or "Agent kopii Veeam nie odpowiada.",
                       rada="Sprawdź usługę veeamservice na tym serwerze.")
            return
        if not kopie.get("zadania") or kopie.get("zmierzono") is None:
            return
        zakonczone = [s for s in _lista(kopie.get("sesje")) if s.get("stan") in ("success", "warning", "failed")
                      and (s.get("rodzaj") or "backup").lower() == "backup"]
        ostatnia = zakonczone[0] if zakonczone else None
        udana = kopie.get("ostatnia_udana")
        wiek = self.k.teraz_unix() - unix_z_iso(udana) if udana else None
        nieudana = ""
        rada = "Sprawdź zadanie kopii w panelu OVH Backup Agent (Veeam)."
        if ostatnia is not None and ostatnia.get("stan") == "failed":
            kiedy = czas_lokalny(unix_z_iso(ostatnia.get("rozpoczeto")), "%Y-%m-%d o %H:%M") or "ostatnio"
            blad = BLEDY_KOPII.get(ostatnia.get("blad") or "", ostatnia.get("blad"))
            nieudana = f" Ostatnia próba ({kiedy}) nie udała się" + (f": {blad}." if blad else ".")
            if ostatnia.get("blad") == "Snapshot overflow":
                rada = "Na czas kopii potrzeba więcej miejsca na migawkę dysku albo mniej zapisów na dysku. " + rada
            brak_katalogu = WZOR_KATALOGU_ROZNICOWEGO.search(ostatnia.get("blad") or "")
            if brak_katalogu:
                blad = f"nie ma katalogu pamięci różnicowej kopii ({brak_katalogu.group(1)})"
                nieudana = f" Ostatnia próba ({kiedy}) nie udała się: {blad}."
                rada = (f"Agent Veeam nie tworzy katalogu pamięci różnicowej sam: utwórz katalog {brak_katalogu.group(1)} na dysku z wolnym miejscem "
                        "(albo wskaż inny w ustawieniach zadania kopii) i sprawdź, czy nikt go nie sprząta. " + rada)
        if wiek is None or wiek > MAKS_WIEK_KOPII_S:
            od = f" od {czas_lokalny(unix_z_iso(udana), '%Y-%m-%d %H:%M')}" if udana else ""
            self.dodaj("krytyczny", "kopie", "brak", f"Serwer nie ma udanej kopii zapasowej{od}.{nieudana}", rada=rada)
        elif nieudana:
            self.dodaj("ostrzezenie", "kopie", "nieudana", nieudana.strip(), rada=rada)

    def strony(self) -> None:
        """Alarmy wyliczone przez sprawdzanie stron i usług (po potwierdzeniu awarii); znikają same, gdy cel znów działa."""
        sekcja = self.stan.get("strony")
        if not isinstance(sekcja, dict) or sekcja.get("dostepne") is False:
            return
        for alarm in sekcja.get("alarmy") or []:
            self.dodaj(alarm["poziom"], "strony", alarm["klucz"], alarm["tekst"], alarm.get("cel"), alarm.get("od"), alarm.get("rada"))

    def kontrole(self) -> None:
        """Wyniki monitorów aplikacji (`kontrole_zewnetrzne`): błąd kontroli to alarm krytyczny, uwaga to ostrzeżenie; plik
        nieczytelny albo starszy niż jego ważność to alarm krytyczny, bo bez świeżego wyniku awaria aplikacji przeszłaby bez echa."""
        sekcja = _slownik(self.stan.get("kontrole"))
        if sekcja.get("dostepne") is False:
            return
        teraz = self.k.teraz_unix()
        for z in _lista(sekcja.get("zrodla")):
            zrodlo, nazwa = z["zrodlo"], z.get("nazwa") or z["zrodlo"]
            rada_monitora = f"Sprawdź na tym serwerze zadanie monitora, który zapisuje plik {z.get('plik')} (dziennik zadania pokaże przyczynę)."
            if z.get("blad"):
                self.dodaj("krytyczny", "kontrola", f"{zrodlo}:plik", f"Wynik kontroli {nazwa} jest nieczytelny ({z['blad']}), więc awarie {nazwa} nie są wykrywane.",
                           zrodlo, rada=rada_monitora)
                continue
            if z.get("nieswieze"):
                od = z.get("zmierzono")
                self.dodaj("krytyczny", "kontrola", f"{zrodlo}:brak-wyniku",
                           f"Monitor {nazwa} nie przysłał wyniku kontroli od {czas_trwania(teraz - _czas(od))}, więc awarie {nazwa} nie są wykrywane.",
                           zrodlo, od, rada=rada_monitora)
                continue
            for kontrola in z.get("kontrole") or []:
                poziom = {"blad": "krytyczny", "uwaga": "ostrzezenie"}.get(kontrola["stan"])
                if poziom:
                    self.dodaj(poziom, "kontrola", f"{zrodlo}:{kontrola['klucz']}", f"{nazwa}: {kontrola['tekst']}", zrodlo, kontrola.get("od"),
                               rada=kontrola.get("rada") or f"Sprawdź {kontrola['nazwa']} na tym serwerze.")

    def danaco_config(self) -> None:
        """Naruszenia zasady Code CLI i problemy wersji z sekcji `danaco_config` (`config_raport`): miejsca działające inaczej niż konfiguracja,
        uruchomienia spoza rejestru i binarki spoza Code CLI, treść zaszyta w kodzie oraz błędy aktualizacji Code CLI. Poziom podaje sama sekcja."""
        sekcja = _slownik(self.stan.get("danaco_config"))
        if sekcja.get("dostepne") is False:
            return
        for naruszenie in sekcja.get("naruszenia") or []:
            self.dodaj(naruszenie["poziom"], "config", naruszenie["klucz"], naruszenie["tekst"], naruszenie["klucz"], naruszenie.get("od"), rada=naruszenie.get("rada"))

    def zadania(self) -> None:
        """Przebieg zakończony błędem: ostrzeżenie, a dla zadań kopii zapasowej (nazwa z „kopia” lub „backup”) alarm krytyczny.
        Zadanie włączone, które nie uruchomiło się dłużej niż dwa swoje okresy: ostrzeżenie. Alarmy znikają, gdy kolejny
        przebieg się uda albo zadanie ruszy; wyłączone zadania nie dają alarmów (wyłączył je właściciel)."""
        teraz = self.k.teraz_unix()
        for z in zadania.zadania_z_stanu(self.stan.get("zadania")):
            timer = z["zadanie"]
            if z.get("timer_awaria"):
                self.dodaj("ostrzezenie", "zadanie", f"{timer}:timer", f"Timer zadania {zadania.nazwa_do_pokazania(timer)} przestał działać, więc zadanie nie uruchamia się samo.",
                           timer, rada="Włącz zadanie jeszcze raz na jego stronie albo sprawdź w dzienniku, dlaczego timer się zatrzymał.")
                continue
            if not z.get("wlaczone"):
                continue
            if z.get("wynik") == "blad":
                kopia = bool(z.get("kopia"))
                self.dodaj(
                    "krytyczny" if kopia else "ostrzezenie", "zadanie", f"{timer}:blad", zadania.tekst_alarmu_bledu(z, teraz), timer,
                    z.get("zakonczono") or z.get("uruchomiono"),
                    rada=("Kopia zapasowa nie powstała. Sprawdź dziennik zadania na jego stronie i uruchom je ponownie przyciskiem „Uruchom teraz”."
                          if kopia else "Przyczynę pokaże dziennik zadania na jego stronie. Możesz uruchomić zadanie jeszcze raz przyciskiem „Uruchom teraz”."),
                )
            if z.get("zalegle"):
                self.dodaj(
                    "ostrzezenie", "zadanie", f"{timer}:zaleglosc", zadania.tekst_alarmu_zaleglosci(z, teraz), timer, z.get("zalegle_od"),
                    rada="Sprawdź, czy serwer nie był wyłączony i czy zadanie nie utknęło. Możesz uruchomić je ręcznie przyciskiem „Uruchom teraz”.",
                )

    def aktualizacje(self) -> None:
        """Ostrzeżenie (nigdy krytyczne), gdy poprawki bezpieczeństwa czekają dłużej niż 3 dni albo restart po aktualizacji
        czeka dłużej niż 7 dni; czas czekania liczony od pierwszego zobaczenia poprawki albo od pliku reboot-required."""
        sekcja = _slownik(self.stan.get("aktualizacje"))
        if not sekcja:
            return
        teraz = self.k.teraz_unix()
        liczba = _slownik(sekcja.get("liczby")).get("bezpieczenstwa") or 0
        od = sekcja.get("pierwsza_poprawka_od")
        if liczba and od and teraz - _czas(od) > MAKS_WIEK_POPRAWEK_BEZPIECZENSTWA_S:
            nazwa = liczba_z_nazwa(liczba, "poprawka bezpieczeństwa", "poprawki bezpieczeństwa", "poprawek bezpieczeństwa")
            self.dodaj(
                "ostrzezenie", "aktualizacje", "bezpieczenstwa",
                f"Na serwerze czeka {nazwa}, najdłużej od {czas_trwania(teraz - _czas(od))}. Automatyczna instalacja ich nie wykonała.",
                od=od, rada="Zainstaluj je w obszarze Aktualizacje przyciskiem „Zainstaluj poprawki bezpieczeństwa”.",
            )
        restart = _slownik(sekcja.get("restart"))
        if restart.get("potrzebny") and restart.get("od") and teraz - _czas(restart["od"]) > MAKS_WIEK_OCZEKUJACEGO_RESTARTU_S:
            self.dodaj(
                "ostrzezenie", "aktualizacje", "restart",
                f"Serwer czeka na ponowne uruchomienie od {czas_trwania(teraz - _czas(restart['od']))}: po aktualizacji system nadal używa starych wersji jądra lub bibliotek.",
                od=restart["od"], rada="Uruchom serwer ponownie w obszarze Aktualizacje, gdy nikt na nim nie pracuje.",
            )

    def zdrowie_dyskow(self) -> None:
        """Macierz RAID zdegradowana, nieaktywna albo z uszkodzonym dyskiem i dysk w krytycznym stanie to alarm krytyczny; odbudowa macierzy
        bez degradacji i dysk z zastrzeżeniami (zużycie, błędy nośnika, temperatura) to informacja i ostrzeżenie. Odczyt jest tylko do wglądu."""
        sekcja = self.stan.get("zdrowie_dyskow")
        if not isinstance(sekcja, dict):
            return
        for macierz in _lista(sekcja.get("macierze")):
            nazwa, poziom = macierz["nazwa"], macierz.get("poziom") or "bez poziomu"
            opis = f"Macierz RAID {nazwa} ({poziom}{', bez nadmiarowości' if macierz.get('bez_nadmiarowosci') else ''})"
            postep = ""
            if macierz.get("operacja") in OPERACJE_ODBUDOWY and macierz.get("postep_proc") is not None:
                postep = f" Trwa odbudowa: {_procent(macierz['postep_proc'])}" + (
                    f", do końca około {czas_trwania(macierz['pozostalo_min'] * 60)}." if macierz.get("pozostalo_min") is not None else "."
                )
            if macierz["stan"] != "active":
                self.dodaj("krytyczny", "dysk", f"raid-{nazwa}", f"{opis} jest nieaktywna, więc dane na niej są niedostępne.", nazwa, rada=RADA_MACIERZ)
            elif macierz.get("zdegradowana"):
                self.dodaj(
                    "krytyczny", "dysk", f"raid-{nazwa}",
                    f"{opis} jest zdegradowana: działa {macierz['dzialajace']} z {macierz['oczekiwane']} dysków. Uszkodzenie kolejnego dysku może zniszczyć dane.{postep}",
                    nazwa, rada=RADA_MACIERZ,
                )
            elif macierz.get("uszkodzone"):
                uszkodzone = ", ".join(c["urzadzenie"] for c in macierz["czlonkowie"] if c["uszkodzony"])
                self.dodaj("krytyczny", "dysk", f"raid-{nazwa}", f"W macierzy RAID {nazwa} dysk {uszkodzone} jest oznaczony jako uszkodzony.", nazwa, rada=RADA_MACIERZ)
            elif macierz.get("ocena") == "uwaga":
                self.dodaj(
                    "informacja", "dysk", f"raid-{nazwa}", f"{opis} synchronizuje dyski.{postep}", nazwa,
                    rada="Nic nie trzeba robić: synchronizacja kończy się sama, a macierz działa w tym czasie normalnie.",
                )
        for dysk in _lista(sekcja.get("dyski")):
            if dysk.get("stan") not in ("krytyczny", "uwaga"):
                continue
            model = f" ({dysk['model']})" if dysk.get("model") else ""
            self.dodaj(
                "krytyczny" if dysk["stan"] == "krytyczny" else "ostrzezenie", "dysk", f"zdrowie-{dysk['urzadzenie']}",
                f"Dysk {dysk['urzadzenie']}{model}: {' '.join(dysk['powody'])}", dysk["urzadzenie"], rada=RADA_DYSK,
            )

    def powiadomienia(self) -> None:
        teraz = time.monotonic()
        if self.pamiec.powiadomienia_pobrano == 0.0 or teraz - self.pamiec.powiadomienia_pobrano >= ODSWIEZANIE_POWIADOMIEN_S:
            self.pamiec.powiadomienia_pobrano = teraz
            try:
                kod, tekst = self.k.uruchom(["journalctl", "-t", "danaco-notify", "-t", "danaco-powiadom", "--since", "-24h", "-o", "json", "--no-pager"], 10.0)
            except BladZrodla as blad:
                dziennik.blad_zrodla("alarmy.powiadomienia", blad)
                kod, tekst = 1, ""
            wpisy: dict[str, dict[str, Any]] = {}
            for wiersz in tekst.splitlines() if kod == 0 else []:
                try:
                    wpis = json.loads(wiersz)
                    dopasowanie = WZOR_POWIADOMIENIA.search(str(wpis.get("MESSAGE", "")))
                    if dopasowanie:
                        wpisy[dopasowanie.group(1)] = {
                            "jednostka": dopasowanie.group(1), "wynik": dopasowanie.group(2),
                            "od": iso(int(wpis["__REALTIME_TIMESTAMP"]) / 1_000_000),
                        }
                except (ValueError, KeyError):
                    continue
            self.pamiec.powiadomienia = sorted(wpisy.values(), key=lambda w: w["od"], reverse=True)[:MAX_POWIADOMIEN]
        teraz = self.k.teraz_unix()
        for wpis in self.pamiec.powiadomienia:
            jednostka = wpis["jednostka"]
            if jednostka.startswith(PREFIKS_JEDNOSTKI_PROBNEJ):
                self.dodaj("informacja", "powiadomienie", jednostka,
                           f"Próba powiadomień: jednostka próbna {jednostka} celowo zakończyła się błędem; wpis w dzienniku i e-mail "
                           "poszły prawdziwą drogą OnFailure.", jednostka, wpis["od"])
                continue
            rada = (
                "Usługa działa ponownie. Jeśli to się powtarza, przyczynę pokaże dziennik usługi (jest na stronie usługi)."
                if wpis["wynik"] == "success" else "Przyczynę pokaże dziennik usługi (jest na stronie usługi)."
            )
            # Awaria usługi produkcyjnej: krytyczny (e-mail i push z panelu) w pierwszej godzinie, potem ostrzeżenie do końca doby;
            # usługa, którą system zdążył uruchomić ponownie (wynik success), od razu ostrzeżenie.
            swieza = teraz - _czas(wpis["od"]) < CZAS_KRYTYCZNEJ_AWARII_S
            poziom = "krytyczny" if wpis["wynik"] != "success" and swieza else "ostrzezenie"
            self.dodaj(poziom, "powiadomienie", jednostka, _tekst_powiadomienia(jednostka, wpis["wynik"]), jednostka, wpis["od"], rada=rada)

    def naprawy(self) -> None:
        """Naprawa z kolejki napraw, która się nie udała (stan `failed`, ostatnia doba, bez cofnięcia ani późniejszej udanej naprawy tego celu): alarm krytyczny `naprawa-nieudana`.

        Obszar `naprawa` jest w `OBSZARY_POTWIERDZONE` powiadomień, więc e-mail i push idą od razu, bez karencji 180 s: porażka naprawy zatwierdzonej przez właściciela nie czeka na
        kolejną próbkę. Alarm znika po cofnięciu naprawy, po udanej kolejnej naprawie tego celu albo po dobie. Alarm dotyczy kolejki tego serwera (każdy serwer ma własną)."""
        for p in repair_queue.nieudane_do_alarmu(self.k.ustawienia, self.k.teraz_unix()):
            run = p.get("run") or {}
            powod = str(run.get("failure") or run.get("message") or "Naprawa zakończyła się niepowodzeniem.")
            powod = powod if len(powod) <= 300 else powod[:299].rstrip() + "…"
            cofniecie = " Naprawę można tam od razu cofnąć." if repair_queue.mozna_cofnac(p) is None else ""
            problem = f" Problem: {zakoncz_zdanie(str(p['problem']))}" if p.get("problem") else ""
            self.dodaj(
                "krytyczny", "naprawa", p["id"], f"Naprawa „{p['name']}” na serwerze {p['server']} nie powiodła się: {zakoncz_zdanie(powod)}{problem}", p["id"], p.get("updated_at"),
                rada="Sprawdź przebieg i kontrole skutku w Centrum napraw (pozycja w sekcji „W toku i ostatnie”)." + cofniecie
                     + " System nie ponowi jej sam: kolejna propozycja pojawi się po godzinie albo po zmianie przyczyny i znów będzie czekać na Twoje zatwierdzenie.",
            )

    def zbierz(self) -> list[dict[str, Any]]:
        for regula in (self.dyski, self.pamiec_i_swap, self.procesor, self.uslugi, self.kontenery, self.procesy, self.maszyny, self.siec, self.kosz, self.kopie, self.strony, self.kontrole, self.danaco_config, self.zadania, self.aktualizacje, self.powiadomienia, self.zdrowie_dyskow, self.naprawy):
            try:
                regula()
            except Exception as blad:  # noqa: BLE001 — błąd jednej reguły nie może zgasić pozostałych alarmów
                dziennik.blad_zrodla(f"alarmy.{regula.__name__}", blad)
        self.pamiec.pierwszy_raz = {k: v for k, v in self.pamiec.pierwszy_raz.items() if k in self.klucze}
        self.wyciszenia()
        ostatnie = self.k.pamiec(wyciszenia_alarmow.KLUCZ_PAMIECI, wyciszenia_alarmow.OstatnieAlarmy)
        ostatnie.alarmy, ostatnie.zebrano = {a["id"]: a for a in self.alarmy}, True
        if self.k.zapisuje_historie_alarmow:
            try:
                historia_alarmow.zapisz_przebieg(self.k, self.alarmy)
            except Exception as blad:  # noqa: BLE001 — historia jest dodatkiem: jej błąd nie może odebrać stronie alarmów
                dziennik.blad_zrodla("alarmy.historia", blad)
        return sorted(self.alarmy, key=lambda a: (KOLEJNOSC_POZIOMOW[a["poziom"]], a["od"] or ""))

    def wyciszenia(self) -> None:
        """Dokłada `wyciszony` ({od, do}) do alarmów, które właściciel wyciszył na czas; powiadomienia pomijają takie alarmy."""
        try:
            aktywne = wyciszenia_alarmow.aktywne(self.k.ustawienia, self.k.teraz_unix())
        except Exception as blad:  # noqa: BLE001 — odczyt wyciszeń nie może odebrać stronie alarmów
            dziennik.blad_zrodla("alarmy.wyciszenia", blad)
            return
        for alarm in self.alarmy:
            if alarm["id"] in aktywne:
                alarm["wyciszony"] = aktywne[alarm["id"]]


def zbierz(k: Kontekst, stan: dict[str, Any]) -> list[dict[str, Any]]:
    return Zbieracz(k, stan).zbierz()
