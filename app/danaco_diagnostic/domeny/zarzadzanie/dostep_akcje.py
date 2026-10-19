"""Akcje na dostępie do serwera: odczyt stanu (`sprawdz-dostep`), zapamiętanie wzorca (`zapamietaj-wzorzec-dostepu`), przywrócenie całości albo samych kluczy
(`przywroc-dostep`, `przywroc-klucze-ssh`), ponowne uruchomienie tunelu (`uruchom-ponownie-tunel`) oraz dodanie i usunięcie klucza SSH (`dodaj-klucz-ssh`,
`usun-obcy-klucz`).

Moduł akcji w protokole `ModulAkcji` (`akcje/rejestr.py`). Sama logika dostępu (klucze kont, sshd, tunel, wzorzec) jest w `dostep.py` i `dostep_wzorzec.py`;
ten moduł opisuje skutki dla okna potwierdzenia i zleca im działanie. Obiekt `Dostep` instancji `Akcje` przychodzi przez `k.wspolpracownicy.dostep` (wstrzykuje go
`Akcje`, B.1 reguła 2). Przywrócenie dostępu i restart tunelu wykonuje się po jednej akcji naraz (`POJEDYNCZO`).
"""

from typing import Any

from ...rdzen.kontekst import Kontekst, czas_trwania, liczba_z_nazwa
from ...rdzen.opis_akcji import OpisAkcji
from ...uwierzytelnianie import BladAkcji
from ...ustawienia import Ustawienia
from .dostep import KONTA, WZOR_ODCISKU, BladBrakuWzorca, BladDostepu, etykieta_klucza

SPRAWDZ = "sprawdz-dostep"
ZAPAMIETAJ_WZORZEC = "zapamietaj-wzorzec-dostepu"
PRZYWROC = "przywroc-dostep"
PRZYWROC_KLUCZE = "przywroc-klucze-ssh"
URUCHOM_TUNEL = "uruchom-ponownie-tunel"
USUN_OBCY_KLUCZ = "usun-obcy-klucz"
DODAJ_KLUCZ = "dodaj-klucz-ssh"
AKCJE = (SPRAWDZ, ZAPAMIETAJ_WZORZEC, PRZYWROC, PRZYWROC_KLUCZE, URUCHOM_TUNEL, USUN_OBCY_KLUCZ, DODAJ_KLUCZ)
ODCZYTU = (SPRAWDZ,)
POJEDYNCZO = (PRZYWROC, URUCHOM_TUNEL)
MAKS_DLUGOSC_KLUCZA = 4096


def _cel_pusty(cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje żadnych parametrów.")
    return {}


def _cel_obcy_klucz(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"konto", "odcisk"}:
        raise BladAkcji("zle-zadanie", "Klucz trzeba wskazać kontem (konto) i odciskiem (odcisk).")
    konto, odcisk = cel["konto"], cel["odcisk"]
    if not isinstance(konto, str) or konto not in KONTA:
        raise BladAkcji("zle-zadanie", "Nazwa konta jest niepoprawna.")
    if not isinstance(odcisk, str) or not WZOR_ODCISKU.fullmatch(odcisk):
        raise BladAkcji("zle-zadanie", "Odcisk klucza jest niepoprawny.")
    return {"konto": konto, "odcisk": odcisk}


def _cel_nowy_klucz(cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"konto", "klucz"}:
        raise BladAkcji("zle-zadanie", "Klucz trzeba wskazać kontem (konto) i wierszem klucza publicznego (klucz).")
    konto, klucz = cel["konto"], cel["klucz"]
    if not isinstance(konto, str) or konto not in KONTA:
        raise BladAkcji("zle-zadanie", "Nazwa konta jest niepoprawna.")
    if not isinstance(klucz, str) or not klucz.strip() or len(klucz) > MAKS_DLUGOSC_KLUCZA:
        raise BladAkcji("zle-zadanie", "Wiersz klucza publicznego jest pusty albo za długi.")
    return {"konto": konto, "klucz": klucz.strip()}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == USUN_OBCY_KLUCZ:
        return _cel_obcy_klucz(cel)
    if akcja == DODAJ_KLUCZ:
        return _cel_nowy_klucz(cel)
    return _cel_pusty(cel)


def _wynik_z_listy(wiersze: list[str], gdy_pusto: str, komunikat: str) -> dict[str, Any]:
    if not wiersze:
        return {"komunikat": gdy_pusto, "wiersze": []}
    return {"komunikat": f"{komunikat} ({liczba_z_nazwa(len(wiersze), 'zmiana', 'zmiany', 'zmian')}).", "wiersze": wiersze}


def _plan_dostepu(k: Kontekst, rodzaj: str | None) -> dict[str, list[str]]:
    plan = k.wspolpracownicy.dostep.plan()
    wybrany = plan if rodzaj is None else {rodzaj: plan[rodzaj]}
    if not any(wybrany.values()):
        raise BladAkcji("cel-niedozwolony", "Dostęp zgadza się ze wzorcem — nie ma czego przywracać.")
    return wybrany


def _przygotuj_wzorzec_dostepu(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    dostep = k.wspolpracownicy.dostep
    wiersze, ostrzezenia_kluczy = dostep.podglad_wzorca()
    ostrzezenia = [
        "Wzorzec zapisze klucze logowania, ustawienia SSH i listę połączeń tunelu widoczne teraz. Od tej chwili „Przywróć dostęp” będzie dążyć do tego stanu.",
        "Zapamiętuj wzorzec tylko wtedy, gdy dostęp działa tak, jak ma działać: wszystko, co jest w pliku kluczy, trafi do wzorca.",
        *ostrzezenia_kluczy,
    ]
    if dostep.wzorzec() is not None:
        ostrzezenia.append("Poprzedni wzorzec zostanie zastąpiony.")
    return OpisAkcji(
        f"Zapamiętać obecny dostęp serwera {u.serwer} jako wzorzec?", ostrzezenia, "srednie",
        "wzorzec decyduje o tym, co przywracanie uzna za poprawny dostęp; sam zapis niczego na serwerze nie zmienia.",
        "czesciowo", "Poprzedni wzorzec zostaje zastąpiony; nowy wzorzec można w każdej chwili zapamiętać jeszcze raz z innego stanu.",
        wiersze,
    )


def _przygotuj_przywrocenie_dostepu(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    plan = _plan_dostepu(k, None)
    zmienia_klucze = bool(plan["klucze"] or plan["sshd"])
    etykiety = {"klucze": "Klucze logowania", "sshd": "Ustawienia SSH", "tunel": "Tunel"}
    return OpisAkcji(
        f"Przywrócić dostęp serwera {u.serwer} do zapamiętanego wzorca?",
        [
            "Zostaną naprawione tylko różnice ze wzorcem. Obcych kluczy to nie usuwa.",
            "Nowe ustawienia SSH wchodzą w życie dopiero po sprawdzeniu ich składni; przy błędzie wracają poprzednie pliki.",
            *(["Tunel zostanie uruchomiony ponownie: połączenia przez tunel (m.in. z komputerem właściciela) na chwilę się przerwą."] if plan["tunel"] else []),
        ],
        "srednie" if zmienia_klucze else "niskie",
        "zmienia pliki kluczy logowania lub ustawień SSH, ale tylko do stanu uznanego wcześniej za poprawny." if zmienia_klucze
        else "restart tunelu przerywa połączenia przez tunel tylko na chwilę.",
        "czesciowo", "Poprzednia treść zmienianych plików wraca na miejsce tylko przy błędzie w trakcie; potem cofa się je ręcznie albo zapamiętując wzorzec od nowa.",
        [(etykiety[klucz], " ".join(wartosc)) for klucz, wartosc in plan.items() if wartosc],
    )


def _przygotuj_przywrocenie_kluczy(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    plan = _plan_dostepu(k, "klucze")
    return OpisAkcji(
        f"Przywrócić klucze logowania serwera {u.serwer} do wzorca?",
        ["Brakujące klucze zostaną dopisane, opcje i prawa plików poprawione. Obcych kluczy to nie usuwa."],
        "srednie", "zmienia pliki authorized_keys, ale tylko do stanu uznanego wcześniej za poprawny.",
        "czesciowo", "Poprzednia treść plików wraca na miejsce tylko przy błędzie w trakcie zapisu.",
        [("Zmiany", " ".join(plan["klucze"]))],
    )


def _przygotuj_tunel(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    stan = k.wspolpracownicy.dostep.tunel.stan()
    dziala = stan["poziom"] == "ok"
    szczegoly = [("Tunel", stan["problemy"][0] if stan["problemy"] else "działa")]
    for peer in stan["peery"]:
        wiek = "brak uzgodnienia" if peer["wiek_s"] is None else f"uzgodnienie {czas_trwania(peer['wiek_s'])} temu"
        szczegoly.append((f"Połączenie z {peer['nazwa'] or peer['adres'] or 'nieznanym węzłem'}", wiek))
    return OpisAkcji(
        f"Uruchomić ponownie tunel prywatny serwera {u.serwer}?",
        [
            "Ustawienia sieci zostaną przeładowane, a gdy to nie wystarczy, interfejs tunelu zostanie usunięty i utworzony od nowa.",
            "Na kilka do kilkunastu sekund przerwą się połączenia przez tunel: z pozostałymi serwerami Danaco i z komputerem właściciela. Strona i SSH z internetu działają dalej.",
            *(["Tunel działa poprawnie, więc ponowne uruchomienie jest zwykle niepotrzebne."] if dziala else []),
        ],
        "srednie" if dziala else "niskie", "przerywa połączenia przez tunel na chwilę." if dziala else "tunel i tak nie działa poprawnie.",
        "tak", "Tunel odtwarza się z tych samych plików ustawień; komputer właściciela łączy się z nim sam po kilkudziesięciu sekundach.", szczegoly,
    )


def _przygotuj_dodanie_klucza(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    try:
        klucz, _ = k.wspolpracownicy.dostep.sprawdz_nowy_klucz(cel["konto"], cel["klucz"])
    except BladDostepu as blad:
        raise BladAkcji("cel-niedozwolony", str(blad)) from blad
    ostrzezenia = [
        f"Każdy, kto ma pasujący klucz prywatny, będzie mógł zalogować się na konto {cel['konto']} bez hasła.",
        "Klucza nie ma we wzorcu dostępu, więc „Sprawdź dostęp” pokaże go jako obcy, dopóki nie zapamiętasz wzorca od nowa.",
    ]
    if not klucz.ogranicza_adres:
        ostrzezenia.append("Klucz nie ma opcji from=, więc działa z każdego adresu.")
    szczegoly = [
        ("Konto", cel["konto"]), ("Klucz", etykieta_klucza(klucz)), ("Odcisk", klucz.odcisk), ("Typ", klucz.typ),
        ("Opcje", ", ".join(klucz.nazwy_opcji) or "brak"),
    ]
    return OpisAkcji(
        f"Dodać klucz {etykieta_klucza(klucz)} do konta {cel['konto']}?", ostrzezenia,
        "wysokie", "klucz daje pełny dostęp do konta tym, którzy mają jego część prywatną.",
        "tak", "Klucz można usunąć w obszarze Dostęp („Usuń obcy klucz”), o ile nie należy do wzorca.", szczegoly,
    )


def _przygotuj_usuniecie_obcego_klucza(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    dostep = k.wspolpracownicy.dostep
    klucz = dostep.sprawdz_obcy_klucz(cel["konto"], cel["odcisk"])
    szczegoly = [
        ("Konto", cel["konto"]), ("Klucz", etykieta_klucza(klucz)), ("Odcisk", klucz.odcisk), ("Typ", klucz.typ),
        ("Opcje", ", ".join(klucz.nazwy_opcji) or "brak"),
    ]
    return OpisAkcji(
        f"Usunąć obcy klucz {etykieta_klucza(klucz)} z konta {cel['konto']}?",
        [
            "Klucz zniknie z pliku authorized_keys tego konta. Kto się nim logował, straci dostęp.",
            "Klucza nie ma we wzorcu, więc „Przywróć dostęp” go nie odtworzy.",
            *dostep.ostrzezenia_usuniecia_klucza(cel["konto"], cel["odcisk"]),
        ],
        "wysokie", "odcina każdego, kto loguje się tym kluczem; klucz mógł być potrzebny i po prostu nie trafił do wzorca.",
        "nie", "Klucza nie da się odzyskać z tej strony. Trzeba go dopisać do pliku od nowa.", szczegoly,
    )


PRZYGOTOWANIA = {
    ZAPAMIETAJ_WZORZEC: _przygotuj_wzorzec_dostepu, PRZYWROC: _przygotuj_przywrocenie_dostepu, PRZYWROC_KLUCZE: _przygotuj_przywrocenie_kluczy,
    URUCHOM_TUNEL: _przygotuj_tunel, USUN_OBCY_KLUCZ: _przygotuj_usuniecie_obcego_klucza, DODAJ_KLUCZ: _przygotuj_dodanie_klucza,
}


def przygotuj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    if akcja in ODCZYTU:
        raise BladAkcji("zle-zadanie", "To czynność tylko do odczytu: nie wymaga potwierdzenia.")
    try:
        return PRZYGOTOWANIA[akcja](k, u, cel)
    except BladBrakuWzorca as blad:
        raise BladAkcji("cel-niedozwolony", str(blad)) from blad


def wykonaj(k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    dostep = k.wspolpracownicy.dostep
    if akcja == SPRAWDZ:
        return {"komunikat": "Sprawdzono dostęp.", "szczegoly": dostep.sprawdz()}
    if akcja == ZAPAMIETAJ_WZORZEC:
        return dostep.zapamietaj()
    if akcja == PRZYWROC:
        return dostep.przywroc_wszystko()
    if akcja == PRZYWROC_KLUCZE:
        return _wynik_z_listy(dostep.przywroc_klucze(), "Klucze zgadzają się ze wzorcem. Nie było czego przywracać.", "Klucze przywrócone")
    if akcja == URUCHOM_TUNEL:
        return _wynik_z_listy(dostep.uruchom_tunel_ponownie(), "", "Tunel uruchomiony ponownie")
    if akcja == USUN_OBCY_KLUCZ:
        return {"komunikat": dostep.usun_obcy_klucz(cel["konto"], cel["odcisk"])}
    return {"komunikat": dostep.dodaj_klucz(cel["konto"], cel["klucz"]), "szczegoly": {"konto": cel["konto"]}}
