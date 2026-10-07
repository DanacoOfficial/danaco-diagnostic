"""Zapora UFW: lista reguł, dodawanie i usuwanie.

Reguły SSH, diagnostyki i WireGuard są chronione, bo ich usunięcie odcięłoby właściciela od serwera. Wiersz IPv4 i jego
odpowiednik IPv6 to jedna reguła: lista łączy je, a usunięcie kasuje oba wiersze od najwyższego numeru.
"""

import ipaddress
import re
import threading
from typing import Any

from . import poza_piaskownica
from .kontekst import Kontekst, iso
from .opis_akcji import OpisAkcji, potwierdzenie_wpisem
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

DODAJ = "dodaj-regule-zapory"
USUN = "usun-regule-zapory"
AKCJE = (DODAJ, USUN)
LIMIT_POLECENIA_S = 30.0
MAKS_DLUGOSC_KOMENTARZA = 80
PORT_SSH = 22
PORT_WIREGUARD = 51820
ZNACZNIKI_CHRONIONE = ("danaco-diagnostic", "wireguard")
PORTY_BRAMY = (80, 443)
WZOR_WIERSZA = re.compile(
    r"^\[\s*(?P<numer>\d+)\]\s+(?P<do>.+?)\s+(?P<akcja>ALLOW|DENY|REJECT|LIMIT)(?:\s+(?P<kierunek>IN|OUT|FWD))?\s+(?P<od>.+?)(?:\s+#\s*(?P<komentarz>.*?))?\s*$"
)
WZOR_PORTU = re.compile(r"^(?P<port>\d{1,5}(?::\d{1,5})?)(?:/(?P<protokol>tcp|udp))?(?:\s+on\s+(?P<interfejs>\S+))?$")
WZOR_INTERFEJSU = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")
_BLOKADA_ZMIAN = threading.Lock()


def _bez_v6(tekst: str) -> str:
    return re.sub(r"\s*\(v6\)", "", tekst).strip()


def _rozbierz_port(opis_do: str) -> tuple[str | None, str | None, str | None]:
    dopasowanie = WZOR_PORTU.match(_bez_v6(opis_do))
    if dopasowanie is None:
        return None, None, None
    return dopasowanie["port"], dopasowanie["protokol"], dopasowanie["interfejs"]


def rozbierz_status(tekst: str) -> dict[str, Any]:
    """Wynik `ufw status numbered`: reguły z numerami; wiersze IPv4 i IPv6 tej samej reguły trafiają do jednej pozycji."""
    aktywna = any(w.strip() == "Status: active" for w in tekst.splitlines())
    grupy: dict[str, dict[str, Any]] = {}
    for wiersz in tekst.splitlines():
        dopasowanie = WZOR_WIERSZA.match(wiersz.strip())
        if dopasowanie is None:
            continue
        d = dopasowanie.groupdict()
        cel, od = _bez_v6(d["do"]), _bez_v6(d["od"])
        komentarz = (d["komentarz"] or "").strip()
        kierunek = f" {d['kierunek']}" if d["kierunek"] else ""
        klucz = f"{cel} | {d['akcja']}{kierunek} | {od} | {komentarz}"
        port, protokol, interfejs = _rozbierz_port(d["do"])
        wpis = grupy.setdefault(klucz, {
            "id": klucz, "numery": [], "cel": cel, "dzialanie": d["akcja"], "kierunek": d["kierunek"], "zrodlo": od, "komentarz": komentarz or None,
            "port": port, "protokol": protokol, "interfejs": interfejs, "ipv4": False, "ipv6": False,
        })
        wpis["numery"].append(int(d["numer"]))
        wpis["ipv6" if "(v6)" in d["do"] else "ipv4"] = True
    return {"aktywna": aktywna, "reguly": list(grupy.values())}


def powod_ochrony(ustawienia: Ustawienia, regula: dict[str, Any]) -> str | None:
    opis = f"{regula['cel']} {regula['komentarz'] or ''}".lower()
    port = regula["port"]
    if (port is not None and port.isdigit() and int(port) == PORT_SSH) or "ssh" in opis:
        return "Reguła SSH jest chroniona: bez niej nie dałoby się połączyć z serwerem."
    if "danaco-diagnostic" in opis or (port == str(ustawienia.port) and regula["interfejs"]):
        return "Reguła diagnostyki jest chroniona: bez niej strona nie byłaby dostępna w sieci prywatnej."
    if "wireguard" in opis or port == str(PORT_WIREGUARD) or (regula["interfejs"] or "").startswith("wg"):
        return "Reguła WireGuard jest chroniona: bez niej serwery straciłyby sieć prywatną."
    return None


def _odczytaj_status(k: Kontekst) -> dict[str, Any]:
    kod, tekst = poza_piaskownica.uruchom(k, ["ufw", "status", "numbered"], LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Nie udało się odczytać reguł zapory. System odpowiedział: {poza_piaskownica.ostatni_wiersz(tekst)}")
    return rozbierz_status(tekst)


def _domyslne(k: Kontekst) -> dict[str, str]:
    kod, tekst = poza_piaskownica.uruchom(k, ["ufw", "status", "verbose"], LIMIT_POLECENIA_S)
    wynik: dict[str, str] = {}
    if kod != 0:
        return wynik
    for wiersz in tekst.splitlines():
        if wiersz.startswith("Default:"):
            for czesc in wiersz.removeprefix("Default:").split(","):
                dopasowanie = re.match(r"\s*(\w+)\s+\((\w+)\)", czesc)
                if dopasowanie:
                    wynik[dopasowanie[2]] = dopasowanie[1]
        elif wiersz.startswith("Logging:"):
            wynik["logowanie"] = wiersz.removeprefix("Logging:").strip()
    return wynik


def odczytaj(k: Kontekst, _: dict[str, Any] | None = None) -> dict[str, Any]:
    status = _odczytaj_status(k)
    for regula in status["reguly"]:
        regula["powod_ochrony"] = powod_ochrony(k.ustawienia, regula)
    return {**status, "domyslne": _domyslne(k), "pobrano": iso(k.teraz_unix())}


def _bladz(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def _port(wartosc: Any) -> str:
    tekst = str(wartosc) if isinstance(wartosc, int) and not isinstance(wartosc, bool) else wartosc
    dopasowanie = re.fullmatch(r"(\d{1,5})(?::(\d{1,5}))?", tekst) if isinstance(tekst, str) else None
    if dopasowanie is None:
        raise _bladz("Port musi być liczbą od 1 do 65535 albo zakresem w postaci 8000:8010.")
    numery = [int(x) for x in dopasowanie.groups() if x]
    if any(not 1 <= n <= 65535 for n in numery) or (len(numery) == 2 and numery[0] >= numery[1]):
        raise _bladz("Port musi być liczbą od 1 do 65535, a zakres musi rosnąć.")
    return tekst


def _zrodlo(wartosc: Any) -> str:
    if not isinstance(wartosc, str):
        raise _bladz("Źródło musi być tekstem.")
    if wartosc == "":
        return ""
    try:
        return str(ipaddress.ip_network(wartosc, strict=False))
    except ValueError as blad:
        raise _bladz("Źródło musi być adresem IP albo siecią w zapisie 10.0.0.0/24 (puste oznacza każdy adres).") from blad


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == USUN:
        if not isinstance(cel, dict) or set(cel) != {"numery", "regula"}:
            raise _bladz("Regułę trzeba wskazać numerami (numery) i jej opisem (regula).")
        numery, regula = cel["numery"], cel["regula"]
        if not isinstance(numery, list) or not 1 <= len(numery) <= 2 or any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 9999 for n in numery):
            raise _bladz("Numery reguły są niepoprawne.")
        if not isinstance(regula, str) or not 1 <= len(regula) <= 300:
            raise _bladz("Opis reguły jest niepoprawny.")
        return {"numery": sorted(set(numery)), "regula": regula}
    if not isinstance(cel, dict) or set(cel) != {"port", "protokol", "zrodlo", "interfejs", "komentarz"}:
        raise _bladz("Regułę trzeba opisać portem, protokołem, źródłem, interfejsem i komentarzem.")
    port = _port(cel["port"])
    if cel["protokol"] not in ("tcp", "udp", "dowolny"):
        raise _bladz("Protokół musi być tcp, udp albo dowolny.")
    if ":" in port and cel["protokol"] == "dowolny":
        raise _bladz("Zakres portów wymaga wskazania protokołu tcp albo udp.")
    interfejs = cel["interfejs"]
    if not isinstance(interfejs, str) or (interfejs and not WZOR_INTERFEJSU.fullmatch(interfejs)):
        raise _bladz("Nazwa interfejsu jest niepoprawna.")
    komentarz = cel["komentarz"]
    if not isinstance(komentarz, str) or len(komentarz) > MAKS_DLUGOSC_KOMENTARZA or not komentarz.isprintable():
        raise _bladz(f"Komentarz może mieć najwyżej {MAKS_DLUGOSC_KOMENTARZA} znaków i nie może zawierać znaków sterujących.")
    if any(z in komentarz.lower() for z in ZNACZNIKI_CHRONIONE):
        raise _bladz("Komentarz nie może zawierać nazw reguł chronionych („danaco-diagnostic”, „WireGuard”).")
    return {"port": port, "protokol": cel["protokol"], "zrodlo": _zrodlo(cel["zrodlo"]), "interfejs": interfejs, "komentarz": komentarz.strip()}


def polecenie_dodania(cel: dict[str, Any]) -> list[str]:
    argv = ["ufw", "allow", "in"]
    if cel["interfejs"]:
        argv += ["on", cel["interfejs"]]
    argv += ["from", cel["zrodlo"] or "any", "to", "any", "port", cel["port"]]
    if cel["protokol"] != "dowolny":
        argv += ["proto", cel["protokol"]]
    if cel["komentarz"]:
        argv += ["comment", cel["komentarz"]]
    return argv


def _opis_reguly(cel: dict[str, Any]) -> str:
    protokol = "" if cel["protokol"] == "dowolny" else f"/{cel['protokol']}"
    na = f" na interfejsie {cel['interfejs']}" if cel["interfejs"] else ""
    return f"port {cel['port']}{protokol}{na} z {cel['zrodlo'] or 'każdego adresu'}"


def przygotuj_dodanie(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    status = _odczytaj_status(k)
    if not status["aktywna"]:
        raise BladAkcji("cel-niedozwolony", "Zapora jest wyłączona, więc nowa reguła niczego by nie zmieniła.")
    ostrzezenia = ["Nowy ruch będzie przepuszczany do tego portu od razu. Reguła obowiązuje także po restarcie serwera."]
    wszystkie_adresy = not cel["zrodlo"] and not cel["interfejs"]
    if wszystkie_adresy:
        ostrzezenia.append("Reguła bez źródła i interfejsu otwiera port dla całego internetu.")
    if cel["port"] in ("22", "80", "443"):
        ostrzezenia.append("Ten port ma już zwykle własną regułę — sprawdź listę, żeby nie dublować.")
    return OpisAkcji(
        f"Otworzyć {_opis_reguly(cel)} na serwerze {ustawienia.serwer}?", ostrzezenia,
        "wysokie" if wszystkie_adresy else "srednie", "otwarcie portu zwiększa powierzchnię ataku serwera." if wszystkie_adresy else "reguła zawęża ruch do wskazanego źródła albo interfejsu.",
        "tak", "Regułę usuwa się na tej stronie przyciskiem „Usuń regułę”.",
        [("Port", cel["port"]), ("Protokół", cel["protokol"]), ("Źródło", cel["zrodlo"] or "każdy adres"), ("Interfejs", cel["interfejs"] or "każdy"), ("Komentarz", cel["komentarz"] or "brak")],
        potwierdzenie_wpisem(cel["port"], "Aby potwierdzić otwarcie portu w zaporze, wpisz numer portu"),
    )


def _znajdz(status: dict[str, Any], cel: dict[str, Any]) -> dict[str, Any]:
    for regula in status["reguly"]:
        if regula["id"] == cel["regula"] and regula["numery"] == cel["numery"]:
            return regula
    raise BladAkcji("cel-zmienil-sie", "Lista reguł zapory zmieniła się od chwili wyświetlenia. Odśwież stronę.")


def przygotuj_usuniecie(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    regula = _znajdz(_odczytaj_status(k), cel)
    powod = powod_ochrony(ustawienia, regula)
    if powod:
        raise BladAkcji("cel-niedozwolony", powod)
    brama = regula["port"] is not None and regula["port"].isdigit() and int(regula["port"]) in PORTY_BRAMY
    ostrzezenia = ["Ruch dopuszczany tą regułą zostanie zablokowany od razu, o ile żadna inna reguła go nie przepuszcza."]
    if brama:
        ostrzezenia.append("To port bramy HTTPS (Caddy): po usunięciu reguły witryny przestaną być dostępne z internetu.")
    return OpisAkcji(
        f"Usunąć regułę zapory: {regula['cel']} od {regula['zrodlo']}?", ostrzezenia,
        "wysokie" if brama else "srednie", "usunięcie reguły może odciąć usługę od użytkowników." if brama else "usługa korzystająca z tej reguły może przestać odpowiadać.",
        "tak", "Regułę można dodać z powrotem na tej stronie z tymi samymi parametrami.",
        [("Reguła", regula["cel"]), ("Działanie", regula["dzialanie"]), ("Źródło", regula["zrodlo"]), ("Komentarz", regula["komentarz"] or "brak"),
         ("Wiersze na liście", ", ".join(str(n) for n in regula["numery"]))],
        potwierdzenie_wpisem("usuń regułę", "Aby potwierdzić usunięcie reguły zapory, wpisz słowa"),
    )


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    return przygotuj_dodanie(k, ustawienia, cel) if akcja == DODAJ else przygotuj_usuniecie(k, ustawienia, cel)


def _uruchom_ufw(k: Kontekst, argv: list[str], opis: str) -> str:
    kod, tekst = poza_piaskownica.uruchom(k, argv, LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"{opis} System odpowiedział: {poza_piaskownica.ostatni_wiersz(tekst)}")
    return tekst


def _wykonaj_dodanie(k: Kontekst, cel: dict[str, Any]) -> dict[str, Any]:
    przed = {r["id"] for r in _odczytaj_status(k)["reguly"]}
    tekst = _uruchom_ufw(k, polecenie_dodania(cel), "Nie udało się dodać reguły zapory.")
    if "existing rule" in tekst.lower():
        raise BladAkcji("cel-niedozwolony", "Taka reguła już istnieje na liście.")
    po = _odczytaj_status(k)["reguly"]
    if not any(r["id"] not in przed for r in po):
        raise BladAkcji("blad-wykonania", "Zapora przyjęła polecenie, ale na liście nie pojawiła się nowa reguła.")
    return {"komunikat": f"Reguła została dodana: {_opis_reguly(cel)}.", "szczegoly": {"port": cel["port"], "protokol": cel["protokol"]}}


def _wykonaj_usuniecie(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    regula = _znajdz(_odczytaj_status(k), cel)
    powod = powod_ochrony(ustawienia, regula)
    if powod:
        raise BladAkcji("cel-niedozwolony", powod)
    for numer in sorted(regula["numery"], reverse=True):
        _uruchom_ufw(k, ["ufw", "--force", "delete", str(numer)], "Nie udało się usunąć reguły zapory.")
    if any(r["id"] == regula["id"] for r in _odczytaj_status(k)["reguly"]):
        raise BladAkcji("blad-wykonania", "Zapora przyjęła polecenie, ale reguła nadal jest na liście.")
    return {"komunikat": f"Reguła została usunięta: {regula['cel']} od {regula['zrodlo']}.", "szczegoly": {"numery": ", ".join(str(n) for n in regula["numery"])}}


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    with _BLOKADA_ZMIAN:
        return _wykonaj_dodanie(k, cel) if akcja == DODAJ else _wykonaj_usuniecie(k, ustawienia, cel)
