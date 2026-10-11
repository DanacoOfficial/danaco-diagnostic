"""Zapora UFW: lista reguł, dodawanie i usuwanie.

Żadna reguła nie jest chroniona przed usunięciem (decyzja właściciela z 11.10.2026), ale usunięcie reguły, która mogłaby odciąć właściciela od serwera,
dostaje w oknie potwierdzenia opis skutku i ryzyko wysokie. O krytyczności decyduje to, czego dotyczy reguła, a nie jej
komentarz: zakres albo lista portów zawierająca port SSH (odczytany z `sshd -T`) lub port diagnostyki, reguła bez portu (cały ruch
albo tylko źródło) oraz reguła na łączu WireGuard i łączu sieci prywatnej z ustawień. Wiersz IPv4 i jego odpowiednik IPv6 to jedna
reguła: lista łączy je, a usunięcie kasuje oba wiersze od najwyższego numeru.
"""

import ipaddress
import re
import threading
from typing import Any

from . import fail2ban, krytyczne, ochrona_adresow, poza_piaskownica, porty_dockera
from .kontekst import BladZrodla, Kontekst, iso
from .opis_akcji import OpisAkcji, potwierdzenie_wpisem
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

DODAJ = "dodaj-regule-zapory"
USUN = "usun-regule-zapory"
ZABLOKUJ_ADRES = "zablokuj-adres-w-zaporze"
AKCJE = (DODAJ, USUN, ZABLOKUJ_ADRES)
BLOKUJACE = ("DENY", "REJECT")
NAJSZERSZA_BLOKADA = {4: 16, 6: 48}
LIMIT_POLECENIA_S = 30.0
MAKS_DLUGOSC_KOMENTARZA = 80
PORT_SSH_DOMYSLNY = 22
PORT_WIREGUARD = 51820
PREFIKS_LACZA_WIREGUARD = "wg"
PORTY_BRAMY = (80, 443)
ZRODLA_CALY_INTERNET = ("0.0.0.0/0", "::/0")
PRZEDROSTEK_PORTU = r"\d{1,5}(?::\d{1,5})?(?:,\d{1,5}(?::\d{1,5})?)*"
WZOR_WIERSZA = re.compile(
    r"^\[\s*(?P<numer>\d+)\]\s+(?P<do>.+?)\s+(?P<akcja>ALLOW|DENY|REJECT|LIMIT)(?:\s+(?P<kierunek>IN|OUT|FWD))?\s+(?P<od>.+?)(?:\s+#\s*(?P<komentarz>.*?))?\s*$"
)
WZOR_PORTU = re.compile(rf"^(?P<port>{PRZEDROSTEK_PORTU})(?:/(?P<protokol>tcp|udp))?(?:\s+on\s+(?P<interfejs>\S+))?$")
WZOR_BEZ_PORTU = re.compile(r"^(?:Anywhere|[0-9a-fA-F:.]+(?:/\d{1,3})?)(?:\s+on\s+(?P<interfejs>\S+))?$")
WZOR_INTERFEJSU = re.compile(r"^[A-Za-z0-9_.:][A-Za-z0-9_.:-]{0,14}$")
_BLOKADA_ZMIAN = threading.Lock()


def _bez_v6(tekst: str) -> str:
    return re.sub(r"\s*\(v6\)", "", tekst).strip()


def _rozbierz_port(opis_do: str) -> tuple[str | None, str | None, str | None]:
    dopasowanie = WZOR_PORTU.match(_bez_v6(opis_do))
    if dopasowanie is not None:
        return dopasowanie["port"], dopasowanie["protokol"], dopasowanie["interfejs"]
    bez_portu = WZOR_BEZ_PORTU.match(_bez_v6(opis_do))
    return None, None, bez_portu["interfejs"] if bez_portu else None


def _czytelny_cel(cel: str) -> str:
    """Cel reguły po polsku: ufw podaje „Anywhere on enp7s0” (każdy port na łączu) albo „22/tcp”."""
    wynik = re.sub(r"\s+on\s+(\S+)", r" na łączu \1", cel)
    return "Każdy port" + wynik.removeprefix("Anywhere") if wynik.startswith("Anywhere") else wynik


def _czytelne_zrodlo(zrodlo: str) -> str:
    return "każdy adres" if zrodlo == "Anywhere" else zrodlo


def _od_zrodla(zrodlo: str) -> str:
    return "od każdego adresu" if zrodlo == "Anywhere" else f"od {zrodlo}"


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


def _zakresy(port: str | None) -> list[tuple[int, int]]:
    if not port:
        return []
    wynik = []
    for czesc in port.split(","):
        poczatek, _, koniec = czesc.partition(":")
        wynik.append((int(poczatek), int(koniec or poczatek)))
    return wynik


def _zawiera_port(port: str | None, szukane: set[int]) -> bool:
    return any(od <= p <= do for od, do in _zakresy(port) for p in szukane)


def porty_ssh(k: Kontekst) -> set[int]:
    """Porty, na których nasłuchuje sshd (`sshd -T`); przy niedostępnym poleceniu domyślny port 22, żeby ochrona nie znikła."""
    try:
        kod, tekst = k.uruchom(["sshd", "-T"], LIMIT_POLECENIA_S)
    except BladZrodla:
        return {PORT_SSH_DOMYSLNY}
    porty = {int(m[1]) for w in tekst.splitlines() if (m := re.match(r"^port\s+(\d{1,5})$", w.strip()))} if kod == 0 else set()
    return porty or {PORT_SSH_DOMYSLNY}


def skutek_krytycznej_reguly(ustawienia: Ustawienia, regula: dict[str, Any], porty_sshd: set[int] | None = None) -> str | None:
    """Zdanie o skutku usunięcia reguły krytycznej dla dostępu do serwera (okno potwierdzenia ostrzega, usunięcia nie blokuje); None dla innej reguły."""
    if regula["dzialanie"] in BLOKUJACE:
        return None
    port, interfejs = regula["port"], regula["interfejs"] or ""
    if port is None:
        return "Reguła bez wskazanego portu obejmuje cały ruch z łącza albo źródła, więc może przepuszczać SSH i diagnostykę: po jej usunięciu możesz stracić dostęp do serwera."
    if _zawiera_port(port, porty_sshd or {PORT_SSH_DOMYSLNY}):
        return "Reguła obejmuje port SSH: po jej usunięciu nie połączysz się z serwerem przez SSH."
    if _zawiera_port(port, {ustawienia.port}):
        return "Reguła obejmuje port diagnostyki: po jej usunięciu strona przestanie być dostępna w sieci prywatnej."
    laczadla_prywatne = {n for n in (ustawienia.siec.vrack, ustawienia.siec.wireguard) if n}
    if _zawiera_port(port, {PORT_WIREGUARD}) or interfejs.startswith(PREFIKS_LACZA_WIREGUARD) or interfejs in laczadla_prywatne:
        return "Reguła dotyczy WireGuard albo sieci prywatnej serwerów: po jej usunięciu serwery stracą ze sobą łączność."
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
    porty = porty_ssh(k)
    for regula in status["reguly"]:
        regula["krytyczna"] = skutek_krytycznej_reguly(k.ustawienia, regula, porty)
        regula["cel_opis"], regula["zrodlo_opis"] = _czytelny_cel(regula["cel"]), _czytelne_zrodlo(regula["zrodlo"])
    return {
        **status, "domyslne": _domyslne(k), "fail2ban": fail2ban.odczytaj(k), "docker": porty_dockera.odczytaj(k), "pobrano": iso(k.teraz_unix()),
    }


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


def _adres_blokady(wartosc: Any) -> str:
    zakres = ochrona_adresow.siec(wartosc) if isinstance(wartosc, str) and len(wartosc) <= 50 else None
    if zakres is None or zakres.network_address.is_unspecified:
        raise _bladz("Adres musi być adresem IP albo siecią w zapisie 203.0.113.0/24.")
    if zakres.prefixlen < NAJSZERSZA_BLOKADA[zakres.version]:
        raise _bladz(f"Blokować można pojedynczy adres albo sieć nie większą niż /{NAJSZERSZA_BLOKADA[zakres.version]}.")
    return str(zakres.network_address) if zakres.num_addresses == 1 else str(zakres)


def _komentarz(wartosc: Any) -> str:
    if not isinstance(wartosc, str) or len(wartosc) > MAKS_DLUGOSC_KOMENTARZA or not wartosc.isprintable():
        raise _bladz(f"Komentarz może mieć najwyżej {MAKS_DLUGOSC_KOMENTARZA} znaków i nie może zawierać znaków sterujących.")
    if "'" in wartosc:
        raise _bladz("Komentarz nie może zawierać apostrofu: zapora zapisuje go w pliku reguł jako tekst w apostrofach.")
    return wartosc.strip()


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == ZABLOKUJ_ADRES:
        if not isinstance(cel, dict) or set(cel) != {"adres", "komentarz"}:
            raise _bladz("Blokadę trzeba opisać adresem i komentarzem.")
        return {"adres": _adres_blokady(cel["adres"]), "komentarz": _komentarz(cel["komentarz"])}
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
    return {"port": port, "protokol": cel["protokol"], "zrodlo": _zrodlo(cel["zrodlo"]), "interfejs": interfejs, "komentarz": _komentarz(cel["komentarz"])}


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
    return f"port {cel['port']}{protokol}{na} z {'całego internetu' if cel['zrodlo'] in ZRODLA_CALY_INTERNET else (cel['zrodlo'] or 'każdego adresu')}"


def przygotuj_dodanie(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    status = _odczytaj_status(k)
    if not status["aktywna"]:
        raise BladAkcji("cel-niedozwolony", "Zapora jest wyłączona, więc nowa reguła niczego by nie zmieniła.")
    ostrzezenia = ["Nowy ruch będzie przepuszczany do tego portu od razu. Reguła obowiązuje także po restarcie serwera."]
    wszystkie_adresy = (not cel["zrodlo"] or cel["zrodlo"] in ZRODLA_CALY_INTERNET) and not cel["interfejs"]
    if wszystkie_adresy:
        ostrzezenia.append("Reguła bez źródła i interfejsu (albo ze źródłem obejmującym cały internet) otwiera port dla całego internetu.")
    if cel["port"] in ("22", "80", "443"):
        ostrzezenia.append("Ten port ma już zwykle własną regułę — sprawdź listę, żeby nie dublować.")
    return OpisAkcji(
        f"Otworzyć {_opis_reguly(cel)} na serwerze {ustawienia.serwer}?", ostrzezenia,
        "wysokie" if wszystkie_adresy else "srednie", "otwarcie portu zwiększa powierzchnię ataku serwera." if wszystkie_adresy else "reguła zawęża ruch do wskazanego źródła albo interfejsu.",
        "tak", "Regułę usuwa się na tej stronie przyciskiem „Usuń regułę”.",
        [("Port", cel["port"]), ("Protokół", cel["protokol"]), ("Źródło", "cały internet" if cel["zrodlo"] in ZRODLA_CALY_INTERNET else (cel["zrodlo"] or "każdy adres")), ("Interfejs", cel["interfejs"] or "każdy"), ("Komentarz", cel["komentarz"] or "brak")],
        potwierdzenie_wpisem(cel["port"], "Aby potwierdzić otwarcie portu w zaporze, wpisz numer portu"),
    )


def _blokada_adresu(status: dict[str, Any], zakres: ochrona_adresow.Siec) -> dict[str, Any] | None:
    for regula in status["reguly"]:
        if regula["dzialanie"] in BLOKUJACE and regula["port"] is None and regula["cel"] == "Anywhere" and ochrona_adresow.siec(regula["zrodlo"]) == zakres:
            return regula
    return None


def _sprawdz_blokade(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> tuple[dict[str, Any], ochrona_adresow.Siec]:
    status = _odczytaj_status(k)
    if not status["aktywna"]:
        raise BladAkcji("cel-niedozwolony", "Zapora jest wyłączona, więc blokada adresu niczego by nie zmieniła.")
    zakres = ochrona_adresow.siec(cel["adres"])
    if zakres is None:
        raise _bladz("Adres jest niepoprawny.")
    if _blokada_adresu(status, zakres) is not None:
        raise BladAkcji("cel-niedozwolony", "Ten adres jest już zablokowany w zaporze.")
    return status, zakres


def polecenie_blokady(cel: dict[str, Any], status: dict[str, Any]) -> list[str]:
    """Blokada staje na początku listy swojej rodziny adresów (IPv4 przed IPv6), żeby wyprzedziła reguły przepuszczające; numer pozycji
    ufw liczy wspólnie dla IPv4 i IPv6, a przy pustej rodzinie reguła po prostu trafia na listę."""
    zakres = ochrona_adresow.siec(cel["adres"])
    reguly = status["reguly"]
    ile_v4, ile_v6 = sum(1 for r in reguly if r["ipv4"]), sum(1 for r in reguly if r["ipv6"])
    ma_rodzine = ile_v4 if zakres is not None and zakres.version == 4 else ile_v6
    pozycja = (1 if zakres is not None and zakres.version == 4 else ile_v4 + 1) if ma_rodzine else 0
    argv = ["ufw", *(["insert", str(pozycja)] if pozycja else []), "deny", "in", "from", cel["adres"], "to", "any"]
    if cel["komentarz"]:
        argv += ["comment", cel["komentarz"]]
    return argv


def przygotuj_blokade(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    _, zakres = _sprawdz_blokade(k, ustawienia, cel)
    skutek = ochrona_adresow.skutek_blokady(k, ustawienia, zakres)
    siec_cala = zakres.num_addresses > 1
    ostrzezenia = [
        *([krytyczne.ostrzezenie(skutek)] if skutek else []),
        "Zapora od razu odrzuci cały ruch przychodzący z tego adresu, także do SSH i do witryn. Reguła obowiązuje po restarcie serwera.",
        "Blokada nie obejmuje portów opublikowanych przez Docker: ruch do nich omija zaporę UFW.",
    ]
    if siec_cala:
        ostrzezenia.append(f"Blokada obejmuje całą sieć ({zakres.num_addresses} adresów), nie pojedynczy adres.")
    return OpisAkcji(
        f"Zablokować {'sieć' if siec_cala else 'adres'} {cel['adres']} w zaporze serwera {ustawienia.serwer}?", ostrzezenia,
        "wysokie" if siec_cala or skutek else "srednie",
        skutek or ("blokada całej sieci może odciąć wielu użytkowników." if siec_cala else "zablokowany adres straci dostęp do wszystkich usług serwera."),
        "tak", "Regułę blokującą usuwa się na tej stronie przyciskiem „Usuń regułę”.",
        [("Adres", cel["adres"]), ("Komentarz", cel["komentarz"] or "brak")],
        potwierdzenie_wpisem(cel["adres"], "Aby potwierdzić blokadę, wpisz adres"), skutek,
    )


def _znajdz(status: dict[str, Any], cel: dict[str, Any]) -> dict[str, Any]:
    for regula in status["reguly"]:
        if regula["id"] == cel["regula"] and regula["numery"] == cel["numery"]:
            return regula
    raise BladAkcji("cel-zmienil-sie", "Lista reguł zapory zmieniła się od chwili wyświetlenia. Odśwież stronę.")


def przygotuj_usuniecie(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    regula = _znajdz(_odczytaj_status(k), cel)
    skutek = skutek_krytycznej_reguly(ustawienia, regula, porty_ssh(k))
    if regula["dzialanie"] in BLOKUJACE and regula["port"] is not None:
        return OpisAkcji(
            f"Zdjąć blokadę zapory: {_czytelny_cel(regula['cel'])} {_od_zrodla(regula['zrodlo'])}?",
            ["Ta reguła zamyka port, a nie tylko odcina jeden adres: po jej usunięciu usługa na tym porcie może stać się dostępna z internetu."],
            "wysokie", "otwarcie portu może wystawić usługę, która nie powinna być dostępna z zewnątrz.", "tak", "Regułę blokującą port można dodać z powrotem w terminalu serwera.",
            [("Reguła", _czytelny_cel(regula["cel"])), ("Działanie", regula["dzialanie"]), ("Źródło", _czytelne_zrodlo(regula["zrodlo"])), ("Komentarz", regula["komentarz"] or "brak"),
             ("Wiersze na liście", ", ".join(str(n) for n in regula["numery"]))],
            potwierdzenie_wpisem("usuń regułę", "Aby potwierdzić usunięcie reguły zapory, wpisz słowa"),
        )
    if regula["dzialanie"] in BLOKUJACE:
        return OpisAkcji(
            f"Zdjąć blokadę zapory: {_czytelne_zrodlo(regula['zrodlo'])}?", ["Ruch z tego adresu przestanie być odrzucany przez tę regułę, o ile żadna inna reguła go nie blokuje."],
            "srednie", "adres znów będzie mógł łączyć się z usługami serwera.", "tak", "Adres można zablokować ponownie na tej stronie.",
            [("Reguła", _czytelny_cel(regula["cel"])), ("Działanie", regula["dzialanie"]), ("Źródło", _czytelne_zrodlo(regula["zrodlo"])), ("Komentarz", regula["komentarz"] or "brak"),
             ("Wiersze na liście", ", ".join(str(n) for n in regula["numery"]))],
            potwierdzenie_wpisem("usuń regułę", "Aby potwierdzić usunięcie reguły zapory, wpisz słowa"),
        )
    brama = regula["port"] is not None and regula["port"].isdigit() and int(regula["port"]) in PORTY_BRAMY
    ostrzezenia = ["Ruch dopuszczany tą regułą zostanie zablokowany od razu, o ile żadna inna reguła go nie przepuszcza."]
    if brama:
        ostrzezenia.append("To port bramy HTTPS (Caddy): po usunięciu reguły witryny przestaną być dostępne z internetu.")
    if skutek:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(skutek))
    return OpisAkcji(
        f"Usunąć regułę zapory: {_czytelny_cel(regula['cel'])} {_od_zrodla(regula['zrodlo'])}?", ostrzezenia,
        "wysokie" if brama or skutek else "srednie",
        skutek or ("usunięcie reguły może odciąć usługę od użytkowników." if brama else "usługa korzystająca z tej reguły może przestać odpowiadać."),
        "tak", "Regułę można dodać z powrotem na tej stronie z tymi samymi parametrami.",
        [("Reguła", _czytelny_cel(regula["cel"])), ("Działanie", regula["dzialanie"]), ("Źródło", _czytelne_zrodlo(regula["zrodlo"])), ("Komentarz", regula["komentarz"] or "brak"),
         ("Wiersze na liście", ", ".join(str(n) for n in regula["numery"]))],
        potwierdzenie_wpisem("usuń regułę", "Aby potwierdzić usunięcie reguły zapory, wpisz słowa"), skutek,
    )


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    return {DODAJ: przygotuj_dodanie, USUN: przygotuj_usuniecie, ZABLOKUJ_ADRES: przygotuj_blokade}[akcja](k, ustawienia, cel)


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
    for numer in sorted(regula["numery"], reverse=True):
        _uruchom_ufw(k, ["ufw", "--force", "delete", str(numer)], "Nie udało się usunąć reguły zapory.")
    if any(r["id"] == regula["id"] for r in _odczytaj_status(k)["reguly"]):
        raise BladAkcji("blad-wykonania", "Zapora przyjęła polecenie, ale reguła nadal jest na liście.")
    return {"komunikat": f"Reguła została usunięta: {_czytelny_cel(regula['cel'])} {_od_zrodla(regula['zrodlo'])}.", "szczegoly": {"numery": ", ".join(str(n) for n in regula["numery"])}}


def _wykonaj_blokade(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    status, zakres = _sprawdz_blokade(k, ustawienia, cel)
    tekst = _uruchom_ufw(k, polecenie_blokady(cel, status), "Nie udało się zablokować adresu w zaporze.")
    if "existing rule" in tekst.lower():
        raise BladAkcji("cel-niedozwolony", "Ten adres jest już zablokowany w zaporze.")
    regula = _blokada_adresu(_odczytaj_status(k), zakres)
    if regula is None:
        raise BladAkcji("blad-wykonania", "Zapora przyjęła polecenie, ale na liście nie pojawiła się reguła blokująca.")
    return {"komunikat": f"Adres {cel['adres']} został zablokowany w zaporze.", "szczegoly": {"adres": cel["adres"], "numery": ", ".join(str(n) for n in regula["numery"])}}


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    with _BLOKADA_ZMIAN:
        if akcja == ZABLOKUJ_ADRES:
            return _wykonaj_blokade(k, ustawienia, cel)
        return _wykonaj_dodanie(k, cel) if akcja == DODAJ else _wykonaj_usuniecie(k, ustawienia, cel)
