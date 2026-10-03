"""Alarmy z gotowego stanu serwera i progów z ustawień oraz z dziennika powiadomień o awariach usług."""

import json
import re
import time
from typing import Any

from .dziennik import dziennik
from .kontekst import BladZrodla, Kontekst, bajty_tekst, czas_trwania, iso, liczba_z_nazwa, unix_z_iso

KOLEJNOSC_POZIOMOW = {"krytyczny": 0, "ostrzezenie": 1, "informacja": 2}
MIN_WIEK_ZOMBIE_S = 3600
MIN_KOSZ_DO_ALARMU_B = 10 * 1024**3
PROG_ZAPELNIENIA_DYSKU_KOSZ_PROC = 80
MAX_POWIADOMIEN = 5
ODSWIEZANIE_POWIADOMIEN_S = 300
WZOR_POWIADOMIENIA = re.compile(r"awaria: (\S+) \(wynik: ([^)]*)\)")


class StanAlarmow:
    def __init__(self) -> None:
        self.pierwszy_raz: dict[str, str] = {}
        self.powiadomienia: list[dict[str, Any]] = []
        self.powiadomienia_pobrano = 0.0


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


class Zbieracz:
    def __init__(self, k: Kontekst, stan: dict[str, Any]) -> None:
        self.k = k
        self.stan = stan
        self.pamiec = k.pamiec("alarmy", StanAlarmow)
        self.progi = k.ustawienia.progi
        self.alarmy: list[dict[str, Any]] = []
        self.klucze: set[str] = set()
        self.teraz = iso(k.teraz_unix()) or ""

    def dodaj(self, poziom: str, obszar: str, klucz: str, tekst: str, cel: Any = None, od: str | None = None) -> None:
        pelny_klucz = f"{obszar}:{klucz}:{poziom}"
        self.klucze.add(pelny_klucz)
        pierwszy = self.pamiec.pierwszy_raz.setdefault(pelny_klucz, od or self.teraz)
        self.alarmy.append({"poziom": poziom, "obszar": obszar, "tekst": tekst, "od": od or pierwszy, "cel": cel})

    def dyski(self) -> None:
        for dysk in _lista(self.stan.get("dyski")):
            punkt = dysk["punkt"]
            poziom = _poziom(dysk["uzycie_proc"], self.progi["dysk_proc"]) if dysk.get("uzycie_proc") is not None else None
            if poziom:
                self.dodaj(poziom, "dysk", punkt, f"Dysk {punkt} zajęty w {_procent(dysk['uzycie_proc'])} (wolne {bajty_tekst(dysk['wolne_b'])}).", punkt)
            poziom = _poziom(dysk["inody_proc"], self.progi["inody_proc"]) if dysk.get("inody_proc") is not None else None
            if poziom:
                self.dodaj(poziom, "dysk", f"{punkt}:inody", f"Na dysku {punkt} kończą się inody (zajęte {_procent(dysk['inody_proc'])}) — nie da się tworzyć nowych plików.", punkt)

    def pamiec_i_swap(self) -> None:
        pamiec = _slownik(self.stan.get("pamiec"))
        if not pamiec or not pamiec.get("razem_b"):
            return
        dostepne_proc = 100.0 * pamiec["dostepne_b"] / pamiec["razem_b"]
        poziom = _poziom(dostepne_proc, self.progi["pamiec_dostepna_proc"], odwrotnie=True)
        if poziom:
            self.dodaj(poziom, "pamiec", "dostepna", f"Dostępna pamięć RAM: {_procent(dostepne_proc)} ({bajty_tekst(pamiec['dostepne_b'])}) — serwer może zacząć zabijać procesy.")
        wymiana = (pamiec.get("wymiana_we_na_s") or 0) + (pamiec.get("wymiana_wy_na_s") or 0)
        poziom = _poziom(wymiana, self.progi["wymiana_strony_na_s"])
        if poziom:
            self.dodaj(poziom, "pamiec", "wymiana", f"System intensywnie wymienia strony ze swapem ({wymiana:.0f} stron na sekundę) — to oznacza zbyt mało pamięci.")
        if pamiec.get("swap_razem_b"):
            swap_proc = 100.0 * pamiec["swap_uzyte_b"] / pamiec["swap_razem_b"]
            if _poziom(swap_proc, self.progi["swap_proc"]) and not poziom:
                self.dodaj(
                    "informacja", "pamiec", "swap",
                    f"Swap zajęty w {_procent(swap_proc)} ({bajty_tekst(pamiec['swap_uzyte_b'])}), ale teraz nie jest używany — "
                    "to pozostałość po wcześniejszym obciążeniu.",
                )
        if pamiec.get("oom_od_rozruchu"):
            self.dodaj("informacja", "pamiec", "oom", f"Od rozruchu jądro zabiło {liczba_z_nazwa(pamiec['oom_od_rozruchu'], 'proces', 'procesy', 'procesów')} z braku pamięci.")

    def procesor(self) -> None:
        procesor = _slownik(self.stan.get("procesor"))
        if not procesor:
            return
        psi = procesor.get("psi") or {}
        for pole, prog, obszar, opis in (
            ("cpu_some10", "psi_cpu_some10", "procesor", "Procesy czekają na procesor ({})."),
            ("pamiec_full10", "psi_pamiec_full10", "pamiec", "Procesy stoją, bo czekają na pamięć ({})."),
            ("io_full10", "psi_io_full10", "dysk", "Procesy stoją, bo czekają na dysk ({})."),
        ):
            wartosc = psi.get(pole)
            if wartosc is None:
                continue
            poziom = _poziom(wartosc, self.progi[prog])
            if poziom:
                self.dodaj(poziom, obszar, f"psi-{pole}", opis.format(_procent(wartosc)))
        if procesor.get("obciazenie") and procesor.get("watki"):
            na_watek = procesor["obciazenie"][0] / procesor["watki"]
            poziom = _poziom(na_watek, self.progi["obciazenie_na_watek"])
            if poziom:
                self.dodaj(poziom, "procesor", "obciazenie", f"Obciążenie procesora {na_watek:.1f} na wątek".replace(".", ",") + " — kolejka procesów czeka na swoją kolej.")

    def uslugi(self) -> None:
        for usluga in _lista(self.stan.get("uslugi")):
            nazwa, stan = usluga["jednostka"], usluga["stan"]
            if stan == "awaria":
                self.dodaj("ostrzezenie", "usluga", nazwa, f"Usługa {nazwa} nie działa (awaria). {usluga.get('uwaga') or ''}".strip(), nazwa, usluga.get("od"))
            elif stan == "uruchamia" and usluga.get("pod_stan") == "auto-restart":
                self.dodaj("ostrzezenie", "usluga", nazwa, f"Usługa {nazwa} ciągle się restartuje.", nazwa)
            elif stan == "zatrzymana":
                self.dodaj("ostrzezenie", "usluga", nazwa, f"Usługa {nazwa} jest włączona do autostartu, ale nie działa.", nazwa, usluga.get("od"))

    def kontenery(self) -> None:
        for kontener in _lista(self.stan.get("kontenery")):
            nazwa = kontener["nazwa"]
            if kontener["stan"] == "restartuje":
                self.dodaj("ostrzezenie", "kontener", nazwa, f"Kontener {nazwa} restartuje się bez przerwy.", nazwa)
            elif kontener.get("zdrowie") == "chory":
                self.dodaj("ostrzezenie", "kontener", nazwa, f"Kontener {nazwa} działa, ale jego kontrola zdrowia kończy się błędem.", nazwa)
            elif kontener["stan"] == "zatrzymany" and kontener.get("kod_wyjscia") not in (None, 0):
                self.dodaj("ostrzezenie", "kontener", nazwa, f"Kontener {nazwa} zakończył pracę z błędem (kod {kontener['kod_wyjscia']}).", nazwa, kontener.get("od"))

    def procesy(self) -> None:
        procesy = _slownik(self.stan.get("procesy"))
        for zombie in procesy.get("zombie", []):
            wiek = self.k.teraz_unix() - _czas(zombie.get("od"))
            if wiek >= MIN_WIEK_ZOMBIE_S:
                rodzic = (zombie.get("rodzic") or {}).get("nazwa")
                self.dodaj(
                    "informacja", "proces", f"zombie-{zombie['pid']}",
                    f"Proces zombie {zombie['nazwa']} (PID {zombie['pid']}) istnieje od {czas_trwania(wiek)}" + (f"; jego rodzic to {rodzic}." if rodzic else "."),
                    zombie["pid"], zombie.get("od"),
                )
        for klucz, poziom, opis in (
            ("sieroty", "ostrzezenie", "Osierocony proces {nazwa} (PID {pid}) zajmuje {pamiec} i nic już na niego nie czeka."),
            ("wiszace", "ostrzezenie", "Proces {nazwa} (PID {pid}) wisi na dysku lub urządzeniu od ponad 10 sekund."),
            ("zapomniane", "informacja", "Zapomniany proces {nazwa} (PID {pid}) zajmuje {pamiec} i prawie nic nie robi."),
            ("zatrzymane", "informacja", "Proces {nazwa} (PID {pid}) jest zatrzymany i nic nie robi."),
        ):
            for proces in procesy.get(klucz, []):
                self.dodaj(poziom, "proces", f"{klucz}-{proces['pid']}", opis.format(nazwa=proces["nazwa"], pid=proces["pid"], pamiec=bajty_tekst(proces["pamiec_b"])), proces["pid"])

    def maszyny(self) -> None:
        for strefa in _slownik(self.stan.get("maszyny")).get("strefy", []):
            for maszyna in strefa["maszyny"]:
                if maszyna["podejrzenie_zawieszenia"]:
                    cel = {"strefa": strefa["strefa"], "gniazdo": maszyna["gniazdo"]}
                    self.dodaj("ostrzezenie", "maszyna", f"{strefa['strefa']}-{maszyna['gniazdo']}", f"Maszyna {strefa['strefa']} (gniazdo {maszyna['gniazdo']}): {maszyna['powod_podejrzenia']}", cel)

    def siec(self) -> None:
        siec = _slownik(self.stan.get("siec"))
        for interfejs in _lista(siec.get("interfejsy")):
            if interfejs["rola"] in ("vrack", "wireguard", "publiczny") and interfejs["stan"] != "dziala":
                opis = {"vrack": "vRack (sieć prywatna między serwerami)", "wireguard": "WireGuard (sieć prywatna z komputerem właściciela)", "publiczny": "publiczny"}[interfejs["rola"]]
                powod = "nie istnieje" if interfejs["stan"] == "brak" else "jest wyłączony"
                self.dodaj("krytyczny" if interfejs["rola"] == "publiczny" else "ostrzezenie", "siec", interfejs["nazwa"], f"Interfejs {interfejs['nazwa']} — {opis} — {powod}.", interfejs["nazwa"])
        wireguard = _slownik(siec.get("wireguard"))
        for peer in wireguard.get("peery", []):
            nazwa = peer.get("nazwa") or peer.get("adres") or "nieznany"
            uzgodnienie = peer.get("ostatnie_uzgodnienie")
            if uzgodnienie is None:
                self.dodaj("ostrzezenie", "siec", f"wg-{nazwa}", f"WireGuard: {nazwa} jeszcze nie nawiązał połączenia.", nazwa)
                continue
            wiek = self.k.teraz_unix() - _czas(uzgodnienie)
            poziom = _poziom(wiek, self.progi["wg_uzgodnienie_s"])
            if poziom:
                if poziom == "krytyczny" and not str(nazwa).startswith("danaco-"):
                    poziom = "ostrzezenie"
                self.dodaj(poziom, "siec", f"wg-{nazwa}", f"WireGuard: ostatnie uzgodnienie z {nazwa} było {czas_trwania(wiek)} temu — połączenie mogło się zerwać.", nazwa)
        for sasiad in _lista(siec.get("sasiedzi")):
            if sasiad.get("osiagalny"):
                continue
            kontakt = sasiad.get("ostatni_kontakt")
            brak_s = self.k.teraz_unix() - _czas(kontakt) if kontakt else None
            poziom = "krytyczny" if brak_s is not None and brak_s >= self.progi["sasiad_brak_s"][1] else "ostrzezenie"
            tekst = f"Brak połączenia z serwerem {sasiad['serwer']}" + (f" od {czas_trwania(brak_s)}" if brak_s is not None else "") + "."
            if sasiad.get("powod"):
                tekst += f" {sasiad['powod']}"
            self.dodaj(poziom, "sasiad", sasiad["serwer"], tekst, sasiad["serwer"], kontakt)
        monitoring = _slownik(siec.get("monitoring_sieci"))
        for sprawdzenie in monitoring.get("sprawdzenia", []):
            stan = str(sprawdzenie.get("stan", "")).lower()
            if stan in ("brak", "awaria", "blad", "błąd"):
                self.dodaj("ostrzezenie", "siec", f"monitoring-{sprawdzenie['nazwa']}", f"Monitoring sieci: {sprawdzenie['nazwa']} — {sprawdzenie.get('szczegoly') or stan}.", sprawdzenie["nazwa"])
        if monitoring and monitoring.get("wiek_s", 0) > 600:
            self.dodaj("informacja", "siec", "monitoring-wiek", f"Monitoring sieci nie odświeża danych od {czas_trwania(monitoring['wiek_s'])}.")

    def kosz(self) -> None:
        kosz = _slownik(self.stan.get("kosz"))
        if not kosz or not kosz.get("rozmiar_b") or kosz["rozmiar_b"] < MIN_KOSZ_DO_ALARMU_B:
            return
        for dysk in _lista(self.stan.get("dyski")):
            if dysk["punkt"] == "/danaco" and dysk.get("uzycie_proc", 0) >= PROG_ZAPELNIENIA_DYSKU_KOSZ_PROC:
                kiedy = f" Zostanie opróżniony {kosz['nastepne_czyszczenie'][:10]} o {kosz['nastepne_czyszczenie'][11:16]} UTC." if kosz.get("nastepne_czyszczenie") else ""
                self.dodaj("informacja", "kosz", "rozmiar", f"Kosz zajmuje {bajty_tekst(kosz['rozmiar_b'])}, a dysk /danaco jest zapełniony w {_procent(dysk['uzycie_proc'])}.{kiedy}")

    def powiadomienia(self) -> None:
        teraz = time.monotonic()
        if self.pamiec.powiadomienia_pobrano == 0.0 or teraz - self.pamiec.powiadomienia_pobrano >= ODSWIEZANIE_POWIADOMIEN_S:
            self.pamiec.powiadomienia_pobrano = teraz
            try:
                kod, tekst = self.k.uruchom(["journalctl", "-t", "danaco-powiadom", "--since", "-24h", "-o", "json", "--no-pager"], 10.0)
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
        for wpis in self.pamiec.powiadomienia:
            self.dodaj("informacja", "powiadomienie", wpis["jednostka"], f"Powiadomienie o awarii usługi {wpis['jednostka']} (wynik: {wpis['wynik']}).", wpis["jednostka"], wpis["od"])

    def zbierz(self) -> list[dict[str, Any]]:
        for regula in (self.dyski, self.pamiec_i_swap, self.procesor, self.uslugi, self.kontenery, self.procesy, self.maszyny, self.siec, self.kosz, self.powiadomienia):
            try:
                regula()
            except Exception as blad:  # noqa: BLE001 — błąd jednej reguły nie może zgasić pozostałych alarmów
                dziennik.blad_zrodla(f"alarmy.{regula.__name__}", blad)
        self.pamiec.pierwszy_raz = {k: v for k, v in self.pamiec.pierwszy_raz.items() if k in self.klucze}
        return sorted(self.alarmy, key=lambda a: (KOLEJNOSC_POZIOMOW[a["poziom"]], a["od"] or ""))


def zbierz(k: Kontekst, stan: dict[str, Any]) -> list[dict[str, Any]]:
    return Zbieracz(k, stan).zbierz()
