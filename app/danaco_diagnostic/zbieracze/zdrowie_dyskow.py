"""Stan macierzy RAID (`/proc/mdstat`) i zdrowie dysków (odczyt programem `smartctl`), wyłącznie do odczytu.

Macierz odczytuje się przy każdej próbce, bo to jeden mały plik. Odczyt dysków jest wolniejszy i zmienia się powoli, więc wynik jest
zapamiętany na kilka minut. Bez programu `smartctl` (np. na serwerze, na którym go nie zainstalowano) strona dostaje z sysfs
tylko model, wersję oprogramowania dysku i temperaturę, bez oceny stanu.
"""

import json
import re
import shutil
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ..kontekst import SRODOWISKO_POLECEN, BladLimituCzasu, BladZrodla, Kontekst, bezpiecznie, iso

ODSWIEZANIE_ODCZYTU_DYSKOW_S = 600.0
LIMIT_ODCZYTU_DYSKU_S = 30.0
# Dyski czyta się po kolei, więc bez wspólnego limitu zawieszony sterownik wstrzymywałby zbieranie stanu na kilka minut (do 16 dysków po 30 s).
LACZNY_BUDZET_ODCZYTU_DYSKOW_S = 45.0
# Krótszy przydział nie wystarcza nawet zdrowemu dyskowi, więc zamiast odczytu z pewnym przekroczeniem czasu dysk zostaje oznaczony jako niesprawdzony.
NAJKROTSZY_PRZYDZIAL_ODCZYTU_S = 2.0
# Samo wyliczenie dysków nie czyta ich stanu, więc trwa krócej niż odczyt jednego dysku; dłuższe oczekiwanie oznacza zawieszony sterownik.
PROGRAM = "smartctl"
LIMIT_SKANOWANIA_DYSKOW_S = 10.0
MAKS_DYSKOW = 16
# Ocena z ostatniego udanego odczytu jest pokazywana najwyżej przez tyle kolejnych odczytów bez powodzenia (przy buforze 600 s to ok. pół godziny);
# dłużej utrwalałaby stan, którego nikt nie potwierdził, także zdrowy.
MAKS_CYKLI_ZACHOWANEJ_OCENY = 3
POZIOMY_BEZ_NADMIAROWOSCI = frozenset({"raid0", "linear"})
OPERACJE_ODBUDOWY = frozenset({"recovery", "resync", "reshape"})
PROG_ZUZYCIA_UWAGA_PROC = 80
PROG_ZUZYCIA_KRYTYCZNY_PROC = 100
ATRYBUTY_ATA = {5: "przeniesione sektory", 197: "sektory oczekujące na przeniesienie", 198: "sektory niemożliwe do odczytania"}
BITY_OSTRZEZENIA_KRYTYCZNEGO = {
    0: "zapas bloków zamiennych spadł poniżej progu", 1: "temperatura poza dopuszczalnym zakresem", 2: "niezawodność nośnika jest obniżona",
    3: "dysk przeszedł w tryb tylko do odczytu", 4: "zawiodło podtrzymanie pamięci podręcznej dysku", 5: "pamięć trwała dysku jest tylko do odczytu",
}
WZOR_MACIERZY = re.compile(r"^(md\w+)\s*:\s*(\w+)(?:\s+\((?:auto-)?read-only\))?(?:\s+(raid\d+|linear|multipath|faulty))?\s*(.*)$")
WZOR_CZLONKA = re.compile(r"^(\S+?)\[(\d+)\]((?:\(\w\))*)$")
WZOR_ROZMIARU = re.compile(r"^\s*(\d+)\s+blocks")
WZOR_MAPY = re.compile(r"\[(\d+)/(\d+)\]\s+\[([U_]+)\]")
WZOR_POSTEPU = re.compile(r"(recovery|resync|reshape|check|repair)\s*=\s*([\d.]+)%")
WZOR_KONCA = re.compile(r"finish=([\d.]+)min")
WZOR_PREDKOSCI = re.compile(r"speed=(\d+)K/sec")
WZOR_OPOZNIENIA = re.compile(r"(resync|recovery|reshape|check|repair)\s*=\s*(DELAYED|PENDING)")
WZOR_KONTROLERA_NVME = re.compile(r"^/dev/(nvme\d+)(?:n\d+)?$")
WZOR_DYSKU_BLOKOWEGO = re.compile(r"^/dev/([a-z]+)$")


@dataclass(frozen=True)
class OdczytDysku:
    """Ostatnie faktyczne podejście do odczytu dysku: jego numer i to, czy się nie powiodło."""
    numer: int
    niepowodzenie: bool


@dataclass(frozen=True)
class OcenaDysku:
    """Ocena z ostatniego udanego odczytu dysku, razem z tożsamością dysku i liczbą kolejnych odczytów, które się nie udały."""
    urzadzenie: str
    czas_unix: float
    model: str | None
    numer_seryjny: str | None
    stan: str | None
    powody: tuple[str, ...]
    cykle_bez_odczytu: int = 0


@dataclass(frozen=True)
class WynikOdczytu:
    """Wpis dysku i to, czy odczyt nie doszedł do skutku z braku czasu (limit dysku albo wyczerpany łączny budżet), a nie z powodu jego treści."""
    dysk: dict[str, Any]
    z_braku_czasu: bool = False
    numer_seryjny: str | None = None


@dataclass
class StanZdrowia:
    odczytano: float | None = None
    wynik: dict[str, Any] = field(default_factory=dict)
    numer_odczytu: int = 0
    ostatnie_odczyty: dict[str, OdczytDysku] = field(default_factory=dict)
    oceny: dict[str, OcenaDysku] = field(default_factory=dict)


def _czlonkowie(opis: str) -> list[dict[str, Any]]:
    wynik = []
    for element in opis.split():
        dopasowanie = WZOR_CZLONKA.match(element)
        if dopasowanie:
            znaczniki = dopasowanie.group(3)
            wynik.append({
                "urzadzenie": dopasowanie.group(1), "numer": int(dopasowanie.group(2)),
                "uszkodzony": "(F)" in znaczniki, "zapasowy": "(S)" in znaczniki,
            })
    return wynik


def _ocena_macierzy(m: dict[str, Any]) -> str:
    if m["stan"] != "active" or m["zdegradowana"] or m["uszkodzone"]:
        return "krytyczne"
    return "uwaga" if m["operacja"] in OPERACJE_ODBUDOWY else "ok"


def rozbierz_mdstat(tekst: str) -> list[dict[str, Any]]:
    """Macierze z `/proc/mdstat`: poziom, członkowie, liczba działających dysków, trwająca odbudowa i ocena (ok, uwaga, krytyczne)."""
    macierze: list[dict[str, Any]] = []
    biezaca: dict[str, Any] | None = None
    for wiersz in tekst.splitlines():
        naglowek = WZOR_MACIERZY.match(wiersz)
        if naglowek:
            czlonkowie = _czlonkowie(naglowek.group(4))
            biezaca = {
                "nazwa": naglowek.group(1), "urzadzenie": "/dev/" + naglowek.group(1), "stan": naglowek.group(2), "poziom": naglowek.group(3),
                "czlonkowie": czlonkowie, "uszkodzone": sum(1 for c in czlonkowie if c["uszkodzony"]), "rozmiar_b": None, "oczekiwane": None,
                "dzialajace": None, "mapa": None, "zdegradowana": False, "operacja": None, "postep_proc": None, "pozostalo_min": None,
                "predkosc_kb_s": None, "oczekuje": None,
            }
            biezaca["bez_nadmiarowosci"] = biezaca["poziom"] in POZIOMY_BEZ_NADMIAROWOSCI
            macierze.append(biezaca)
            continue
        if biezaca is None or not wiersz.startswith((" ", "\t")):
            continue
        rozmiar = WZOR_ROZMIARU.match(wiersz)
        if rozmiar:
            biezaca["rozmiar_b"] = int(rozmiar.group(1)) * 1024
        mapa = WZOR_MAPY.search(wiersz)
        if mapa:
            biezaca.update(oczekiwane=int(mapa.group(1)), dzialajace=int(mapa.group(2)), mapa=mapa.group(3))
            biezaca["zdegradowana"] = biezaca["dzialajace"] < biezaca["oczekiwane"] or "_" in biezaca["mapa"]
        postep = WZOR_POSTEPU.search(wiersz)
        if postep:
            biezaca.update(operacja=postep.group(1), postep_proc=float(postep.group(2)))
            koniec, predkosc = WZOR_KONCA.search(wiersz), WZOR_PREDKOSCI.search(wiersz)
            biezaca["pozostalo_min"] = float(koniec.group(1)) if koniec else None
            biezaca["predkosc_kb_s"] = int(predkosc.group(1)) if predkosc else None
        opoznienie = WZOR_OPOZNIENIA.search(wiersz)
        if opoznienie:
            biezaca.update(operacja=opoznienie.group(1), oczekuje=opoznienie.group(2).lower())
    for macierz in macierze:
        macierz["ocena"] = _ocena_macierzy(macierz)
    return macierze


def _macierze(k: Kontekst) -> dict[str, Any]:
    sciezka = k.proc / "mdstat"
    if not sciezka.exists():
        return {"dostepne": True, "powod": None, "lista": []}
    return {"dostepne": True, "powod": None, "lista": rozbierz_mdstat(sciezka.read_text(encoding="utf-8", errors="replace"))}


def _krotka_liczba(wartosc: Any) -> int | None:
    return wartosc if isinstance(wartosc, int) and not isinstance(wartosc, bool) else None


def _opis_ostrzezenia_krytycznego(kod: int) -> str:
    opisy = [opis for bit, opis in BITY_OSTRZEZENIA_KRYTYCZNEGO.items() if kod & (1 << bit)]
    return "; ".join(opisy) if opisy else f"kod 0x{kod:02x}"


def _powody_nvme(dysk: dict[str, Any]) -> list[tuple[str, str]]:
    """Pary (poziom, powód) dla dysku NVMe, od najpoważniejszych; poziom `krytyczny` albo `uwaga`."""
    powody: list[tuple[str, str]] = []
    if dysk["zdrowie_ok"] is False:
        powody.append(("krytyczny", "Dysk sam zgłasza, że jego stan nie przechodzi oceny producenta."))
    if dysk["ostrzezenie_krytyczne"]:
        powody.append(("krytyczny", "Dysk zgłasza ostrzeżenie krytyczne: " + _opis_ostrzezenia_krytycznego(dysk["ostrzezenie_krytyczne"]) + "."))
    zapas, prog_zapasu = dysk["zapas_proc"], dysk["zapas_prog_proc"]
    if zapas is not None and prog_zapasu is not None and zapas <= prog_zapasu:
        powody.append(("krytyczny", f"Zapas bloków zamiennych spadł do {zapas}% (próg {prog_zapasu}%)."))
    zuzycie = dysk["zuzycie_proc"]
    if zuzycie is not None and zuzycie >= PROG_ZUZYCIA_KRYTYCZNY_PROC:
        powody.append(("krytyczny", f"Dysk zużył całą deklarowaną trwałość ({zuzycie}%)."))
    elif zuzycie is not None and zuzycie >= PROG_ZUZYCIA_UWAGA_PROC:
        powody.append(("uwaga", f"Dysk zużył {zuzycie}% deklarowanej trwałości — czas zaplanować wymianę."))
    if dysk["bledy_nosnika"]:
        powody.append(("uwaga", f"Dysk zgłosił nieusuwalne błędy danych: {dysk['bledy_nosnika']}."))
    temperatura = dysk["temperatura_c"]
    if temperatura is not None and dysk["temperatura_krytyczna_c"] is not None and temperatura >= dysk["temperatura_krytyczna_c"]:
        powody.append(("krytyczny", f"Dysk ma {temperatura} °C, czyli temperaturę krytyczną."))
    elif temperatura is not None and dysk["temperatura_prog_c"] is not None and temperatura >= dysk["temperatura_prog_c"]:
        powody.append(("uwaga", f"Dysk ma {temperatura} °C, czyli więcej niż dopuszcza producent."))
    return sorted(powody, key=lambda p: p[0] != "krytyczny")


def _powody_ata(dysk: dict[str, Any]) -> list[tuple[str, str]]:
    powody: list[tuple[str, str]] = []
    if dysk["zdrowie_ok"] is False:
        powody.append(("krytyczny", "Dysk sam zgłasza, że jego stan nie przechodzi oceny producenta."))
    for numer, opis in ATRYBUTY_ATA.items():
        wartosc = dysk["atrybuty_ata"].get(str(numer))
        if wartosc:
            powody.append(("uwaga", f"Dysk ma {opis}: {wartosc}."))
    return powody


def dysk_z_odczytu(dane: dict[str, Any]) -> dict[str, Any]:
    urzadzenie = (dane.get("device") or {}).get("name") or "nieznane"
    typ = (dane.get("device") or {}).get("type") or "nieznany"
    zdrowie = (dane.get("nvme_smart_health_information_log") or {})
    temperatura = dane.get("temperature") or {}
    status = (dane.get("smart_status") or {}).get("passed")
    pojemnosc = _krotka_liczba(dane.get("nvme_total_capacity")) or _krotka_liczba((dane.get("user_capacity") or {}).get("bytes"))
    atrybuty = {
        str(w.get("id")): _krotka_liczba((w.get("raw") or {}).get("value"))
        for w in (dane.get("ata_smart_attributes") or {}).get("table") or [] if w.get("id") in ATRYBUTY_ATA
    }
    dysk: dict[str, Any] = {
        "urzadzenie": urzadzenie, "typ": typ, "model": dane.get("model_name"), "firmware": dane.get("firmware_version"), "pojemnosc_b": pojemnosc,
        "dostepny": True, "powod": None, "zdrowie_ok": status if isinstance(status, bool) else None,
        "zuzycie_proc": _krotka_liczba(zdrowie.get("percentage_used")), "zapas_proc": _krotka_liczba(zdrowie.get("available_spare")),
        "zapas_prog_proc": _krotka_liczba(zdrowie.get("available_spare_threshold")), "bledy_nosnika": _krotka_liczba(zdrowie.get("media_errors")),
        "ostrzezenie_krytyczne": _krotka_liczba(zdrowie.get("critical_warning")) or 0, "wpisy_bledow": _krotka_liczba(zdrowie.get("num_err_log_entries")),
        "temperatura_c": _krotka_liczba(temperatura.get("current")), "temperatura_prog_c": _krotka_liczba(temperatura.get("op_limit_max")),
        "temperatura_krytyczna_c": _krotka_liczba(temperatura.get("critical_limit_max")),
        "godziny_pracy": _krotka_liczba((dane.get("power_on_time") or {}).get("hours")), "wylaczenia_awaryjne": _krotka_liczba(zdrowie.get("unsafe_shutdowns")),
        "atrybuty_ata": atrybuty,
    }
    powody = _powody_nvme(dysk) if typ == "nvme" else _powody_ata(dysk)
    dysk["powody"] = [tekst for _, tekst in powody]
    del dysk["atrybuty_ata"]
    dysk["stan"] = "krytyczny" if any(p == "krytyczny" for p, _ in powody) else "uwaga" if powody else "ok"
    return dysk


def _dysk_niedostepny(urzadzenie: str, powod: str) -> dict[str, Any]:
    return {"urzadzenie": urzadzenie, "dostepny": False, "powod": powod, "stan": None, "powody": []}


def _komunikat_smartctl(dane: dict[str, Any]) -> str | None:
    komunikaty = (dane.get("smartctl") or {}).get("messages") or []
    return next((str(m.get("string")) for m in komunikaty if m.get("severity") == "error"), None)


def _dysk_niesprawdzony(urzadzenie: str) -> WynikOdczytu:
    powod = f"Nie sprawdzono: łączny czas odczytu dysków ({LACZNY_BUDZET_ODCZYTU_DYSKOW_S:g} s) wyczerpał się, zanim przyszła kolej na ten dysk."
    return WynikOdczytu(_dysk_niedostepny(urzadzenie, powod), z_braku_czasu=True)


def _odczytaj_dysk(k: Kontekst, urzadzenie: str, limit_s: float) -> WynikOdczytu:
    try:
        _, tekst = k.uruchom([PROGRAM, "-j", "-a", urzadzenie], limit_s)
    except BladLimituCzasu:
        if limit_s < LIMIT_ODCZYTU_DYSKU_S:
            powod = (f"Odczyt tego dysku nie zdążył się zakończyć: łączny czas odczytu dysków ({LACZNY_BUDZET_ODCZYTU_DYSKOW_S:g} s) "
                     f"wyczerpał się, a ten dysk dostał na odczyt tylko {limit_s:.0f} s.")
        else:
            powod = f"Odczyt tego dysku przekroczył limit czasu ({limit_s:g} s). Dysk albo jego sterownik mogą nie odpowiadać."
        return WynikOdczytu(_dysk_niedostepny(urzadzenie, powod), z_braku_czasu=True)
    try:
        dane = json.loads(tekst)
    except ValueError:
        return WynikOdczytu(_dysk_niedostepny(urzadzenie, "Program smartctl nie zwrócił odczytu tego dysku."))
    if not isinstance(dane, dict) or "device" not in dane or ("smart_status" not in dane and "nvme_smart_health_information_log" not in dane):
        blad = _komunikat_smartctl(dane) if isinstance(dane, dict) else None
        return WynikOdczytu(_dysk_niedostepny(urzadzenie, "Nie udało się odczytać stanu tego dysku" + (f": {blad}." if blad else ".")))
    numer_seryjny = dane.get("serial_number")
    return WynikOdczytu(dysk_z_odczytu(dane), numer_seryjny=numer_seryjny.strip() or None if isinstance(numer_seryjny, str) else None)


def _plik_tekstowy(sciezka: Path) -> str | None:
    try:
        return sciezka.read_text(encoding="utf-8", errors="replace").strip() or None
    except OSError:
        return None


def _temperatura_sysfs(kontroler: Path) -> int | None:
    for czujnik in sorted(kontroler.glob("hwmon*/temp1_input")):
        milistopnie = _plik_tekstowy(czujnik)
        if milistopnie is not None and milistopnie.isdigit():
            return round(int(milistopnie) / 1000)
    return None


def _z_sysfs(k: Kontekst) -> list[dict[str, Any]]:
    """Model, wersja oprogramowania i temperatura dysków NVMe bez `smartctl` (sysfs czyta się bez uprawnień roota)."""
    return [
        {
            "urzadzenie": "/dev/" + kontroler.name, "typ": "nvme", "model": _plik_tekstowy(kontroler / "model"),
            "firmware": _plik_tekstowy(kontroler / "firmware_rev"), "pojemnosc_b": None, "dostepny": False,
            "powod": "Bez programu smartctl znane są tylko model, wersja oprogramowania i temperatura dysku.", "stan": None, "powody": [],
            "temperatura_c": _temperatura_sysfs(kontroler),
        }
        for kontroler in sorted((k.sys / "class" / "nvme").glob("nvme[0-9]*"))[:MAKS_DYSKOW]
    ]


def _tozsamosc_z_sysfs(k: Kontekst, urzadzenie: str) -> tuple[str | None, str | None]:
    """Model i numer seryjny dysku z sysfs, czyli bez rozmowy z urządzeniem, więc także wtedy, gdy `smartctl` nie dostaje od niego odpowiedzi.
    Dyski blokowe pokazują tu tylko model, i to skrócony do 16 znaków."""
    nvme = WZOR_KONTROLERA_NVME.match(urzadzenie)
    if nvme:
        katalog = k.sys / "class" / "nvme" / nvme.group(1)
        return _plik_tekstowy(katalog / "model"), _plik_tekstowy(katalog / "serial")
    blokowy = WZOR_DYSKU_BLOKOWEGO.match(urzadzenie)
    if blokowy:
        return _plik_tekstowy(k.sys / "block" / blokowy.group(1) / "device" / "model"), None
    return None, None


def _ten_sam_model(zapisany: str | None, biezacy: str | None) -> bool:
    if not zapisany or not biezacy:
        return True
    a, b = " ".join(zapisany.lower().split()), " ".join(biezacy.lower().split())
    return a.startswith(b) or b.startswith(a)


def _ten_sam_dysk(k: Kontekst, urzadzenie: str, ocena: OcenaDysku) -> bool:
    """Czy pod tą nazwą urządzenia nadal jest dysk, z którego pochodzi ocena; brak danych w sysfs nie jest dowodem wymiany."""
    model, numer_seryjny = _tozsamosc_z_sysfs(k, urzadzenie)
    zgodny_numer = not (numer_seryjny and ocena.numer_seryjny and numer_seryjny != ocena.numer_seryjny)
    return zgodny_numer and _ten_sam_model(ocena.model, model)


def _uwzglednij_ocene(k: Kontekst, oceny: dict[str, OcenaDysku], urzadzenie: str, wynik: WynikOdczytu) -> dict[str, Any]:
    """Wpis dysku po odczycie. Udany odczyt zapamiętuje ocenę. Brak odczytu z braku czasu nie jest dowodem poprawy, więc ostatnia ocena zostaje
    (bez niej alarm krytyczny znikałby na czas buforu, a po następnym odczycie byłby zgłaszany od nowa), ale tylko przez kilka odczytów i tylko
    dla tego samego dysku. Inne niepowodzenia (nieczytelny wynik, odmowa dostępu) dają wpis bez oceny."""
    dysk = wynik.dysk
    if dysk["dostepny"]:
        oceny[urzadzenie] = OcenaDysku(dysk["urzadzenie"], k.teraz_unix(), dysk.get("model"), wynik.numer_seryjny, dysk["stan"], tuple(dysk["powody"]))
        return dysk
    ocena = oceny.get(urzadzenie)
    if ocena is None:
        return dysk
    if not wynik.z_braku_czasu:
        del oceny[urzadzenie]
        return dysk
    if not _ten_sam_dysk(k, urzadzenie, ocena):
        del oceny[urzadzenie]
        dysk["powod"] += " Zmienił się model lub numer seryjny dysku, więc poprzednia ocena nie obowiązuje."
        return dysk
    if ocena.cykle_bez_odczytu >= MAKS_CYKLI_ZACHOWANEJ_OCENY:
        del oceny[urzadzenie]
        dysk["powod"] += f" Poprzednia ocena wygasła: dysk nie został odczytany w {MAKS_CYKLI_ZACHOWANEJ_OCENY} kolejnych odczytach."
        return dysk
    oceny[urzadzenie] = replace(ocena, cykle_bez_odczytu=ocena.cykle_bez_odczytu + 1)
    # Nazwa z odczytu może różnić się od nazwy ze skanu (kontrolery RAID), a po niej rozpoznaje się dysk w alarmach.
    dysk.update(urzadzenie=ocena.urzadzenie, stan=ocena.stan, powody=list(ocena.powody), model=ocena.model, ocena_z=iso(ocena.czas_unix))
    dysk["powod"] += " Pokazana ocena pochodzi z poprzedniego odczytu."
    return dysk


def _kolejnosc_odczytu(nazwy: list[str], ostatnie: dict[str, OdczytDysku]) -> list[str]:
    """Dyski sprawne lub jeszcze nie badane idą przed tymi, którym ostatnie podejście się nie udało; w obu grupach najdawniej badane są pierwsze.
    Bez tego dwa zawieszone dyski na początku listy zjadałyby cały łączny czas, a reszta nigdy nie doczekałaby się odczytu."""
    return sorted(nazwy, key=lambda n: (ostatnie[n].niepowodzenie, ostatnie[n].numer) if n in ostatnie else (False, 0))


def program_zainstalowany(nazwa: str) -> bool:
    """Czy program jest w PATH poleceń usługi (`SRODOWISKO_POLECEN`); brak programu to stan zwyczajny, a nie błąd uruchomienia (A03-15)."""
    return shutil.which(nazwa, path=SRODOWISKO_POLECEN["PATH"]) is not None


def _dyski(k: Kontekst, stan: StanZdrowia) -> dict[str, Any]:
    poczatek = time.monotonic()
    try:
        kod, tekst = k.uruchom([PROGRAM, "--scan", "-j"], LIMIT_SKANOWANIA_DYSKOW_S)
        lista = json.loads(tekst).get("devices") if kod == 0 else None
    except BladLimituCzasu:
        return {"dostepne": False, "powod": f"Ustalenie listy dysków ({PROGRAM} --scan) przekroczyło limit czasu ({LIMIT_SKANOWANIA_DYSKOW_S:g} s). "
                                            "Sprawdź, czy któryś dysk albo sterownik nie jest zawieszony.", "lista": []}
    except BladZrodla as blad:
        # Sprawdzenie PATH dopiero po nieudanym uruchomieniu: testy strony budują tę sekcję prawdziwym zbieraczem z atrapą wykonawcy
        # na maszynie bez smartctl, a atrapa „uruchamia” program poprawnie. Brak programu w PATH to stan zwyczajny (dane z sysfs);
        # program obecny, który nie dał się uruchomić (np. brak praw), to błąd (A03-15).
        if not program_zainstalowany(PROGRAM):
            return {"dostepne": True, "powod": f"Na tym serwerze nie ma programu {PROGRAM}, więc stan zdrowia dysków nie jest odczytywany.", "lista": _z_sysfs(k)}
        return {"dostepne": False, "powod": f"Nie udało się uruchomić {PROGRAM}: {blad}", "lista": []}
    except (ValueError, AttributeError):
        lista = None
    if not isinstance(lista, list):
        return {"dostepne": False, "powod": "Nie udało się ustalić listy dysków (smartctl --scan).", "lista": []}
    nazwy = [d["name"] for d in lista if isinstance(d, dict) and isinstance(d.get("name"), str)][:MAKS_DYSKOW]
    numer = stan.numer_odczytu + 1
    ostatnie = {n: o for n, o in stan.ostatnie_odczyty.items() if n in nazwy}
    oceny = {n: o for n, o in stan.oceny.items() if n in nazwy}
    odczyty: dict[str, dict[str, Any]] = {}
    for nazwa in _kolejnosc_odczytu(nazwy, ostatnie):
        przydzial_s = min(LIMIT_ODCZYTU_DYSKU_S, LACZNY_BUDZET_ODCZYTU_DYSKOW_S - (time.monotonic() - poczatek))
        if przydzial_s < NAJKROTSZY_PRZYDZIAL_ODCZYTU_S:
            wynik = _dysk_niesprawdzony(nazwa)
        else:
            wynik = _odczytaj_dysk(k, nazwa, przydzial_s)
            # Odczyt przerwany tylko dlatego, że skończył się wspólny budżet, nie mówi nic o dysku sprawnym wcześniej: zapis niepowodzenia
            # odsyłałby go na koniec kolejki i ostatni dysk listy nigdy nie doczekałby się odczytu.
            przerwany_budzetem = wynik.z_braku_czasu and przydzial_s < LIMIT_ODCZYTU_DYSKU_S
            if not przerwany_budzetem or (nazwa in ostatnie and ostatnie[nazwa].niepowodzenie):
                ostatnie[nazwa] = OdczytDysku(numer, not wynik.dysk["dostepny"])
        odczyty[nazwa] = _uwzglednij_ocene(k, oceny, nazwa, wynik)
    stan.numer_odczytu, stan.ostatnie_odczyty, stan.oceny = numer, ostatnie, oceny
    return {"dostepne": True, "powod": None, "lista": [odczyty[nazwa] for nazwa in nazwy]}


def _dyski_z_pamieci(k: Kontekst) -> dict[str, Any]:
    pamiec = k.pamiec("zdrowie_dyskow", StanZdrowia)
    teraz = time.monotonic()
    if pamiec.odczytano is None or teraz - pamiec.odczytano >= ODSWIEZANIE_ODCZYTU_DYSKOW_S:
        pamiec.wynik = bezpiecznie("zdrowie_dyskow.odczyt", "Nie udało się odczytać stanu dysków.", lambda: _dyski(k, pamiec), z_lista=True)
        pamiec.wynik["odczytano"] = iso(k.teraz_unix())
        pamiec.odczytano = teraz
    return pamiec.wynik


def zbierz(k: Kontekst) -> dict[str, Any]:
    """Sekcja `zdrowie_dyskow`: `macierze` (z `/proc/mdstat`) i `dyski` (odczyt dysków), każda z własnym `dostepne` i `powod`."""
    return {
        "macierze": bezpiecznie("zdrowie_dyskow.macierze", "Nie udało się odczytać stanu macierzy RAID (/proc/mdstat).", lambda: _macierze(k), z_lista=True),
        "dyski": _dyski_z_pamieci(k),
    }
