"""Akcje na konfiguracji Code CLI w zakładce Danaco Config: zapis zmiany miejsca, cofnięcie zmiany, publikacja i wdrożenie na drugim serwerze.

Zapis, cofnięcie i publikacja działają wyłącznie na serwerze naprawczym (jedno miejsce zapisu historii konfiguracji); drugi serwer dostaje
zmianę akcją `wdroz-konfiguracje-miejsca` po publikacji. Każda akcja przechodzi okno potwierdzenia (opis, ryzyko, możliwość cofnięcia) i wpis w
dzienniku napraw. Treść zmiany nie jest częścią akcji: akcja wskazuje propozycję przygotowaną wcześniej podglądem (`config_zapis`).
"""

from collections.abc import Callable
from typing import Any

from . import config_accounts, config_hooks, config_polityka, config_zakres, config_zapis, config_zasoby, config_zmienne_danaco
from .config_git import blokada_zapisu, sprawdz_stan_repozytorium
from .kontekst import Kontekst
from .opis_akcji import OpisAkcji
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

ZAPISZ = "zapisz-konfiguracje-miejsca"
ZAPISZ_ZASOB = "zapisz-zasob-konfiguracji"
COFNIJ = "cofnij-zmiane-konfiguracji"
OPUBLIKUJ = "opublikuj-konfiguracje"
WDROZ = "wdroz-konfiguracje-miejsca"
WDROZ_POLITYKE = "wdroz-polityke-serwera"
ZASTOSUJ_ZMIENNE = "zastosuj-zmienne-danaco"
AKCJE = (ZAPISZ, ZAPISZ_ZASOB, COFNIJ, OPUBLIKUJ, WDROZ, WDROZ_POLITYKE, ZASTOSUJ_ZMIENNE)
AKCJE_SERWERA_ZAPISU = (ZAPISZ, ZAPISZ_ZASOB, COFNIJ, OPUBLIKUJ)
MAKS_ZMIAN_W_OKNIE = 12
MAKS_DLUGOSC_WARTOSCI = 80


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == OPUBLIKUJ:
        if cel not in ({}, None):
            raise BladAkcji("zle-zadanie", "Ta akcja nie przyjmuje parametrów.")
        return {}
    if akcja == COFNIJ:
        if not isinstance(cel, dict) or set(cel) != {"commit"}:
            raise BladAkcji("zle-zadanie", "Zmianę do cofnięcia trzeba wskazać skrótem zatwierdzenia (commit).")
        return {"commit": cel["commit"] if isinstance(cel["commit"], str) else ""}
    if akcja == ZAPISZ_ZASOB:
        if not isinstance(cel, dict) or set(cel) != {"zakres", "propozycja"} or not isinstance(cel["zakres"], str) or cel["zakres"].partition("/")[0] not in config_zakres.RODZAJE:
            raise BladAkcji("zle-zadanie", "Żądanie musi wskazać zakres zmiany (rodzaj/identyfikator) i przygotowaną propozycję.")
        config_zapis.sprawdz_identyfikator_propozycji(cel["propozycja"])
        if cel["zakres"].partition("/")[0] == "dostepy":
            raise BladAkcji("zle-zadanie", "Dostępy zapisuje akcja „zapisz-dostepy” (z kluczami i hasłem), nie ogólny zapis zasobu.")
        return dict(cel)
    if akcja in (WDROZ_POLITYKE, ZASTOSUJ_ZMIENNE):
        if not isinstance(cel, dict) or set(cel) != {"serwer"} or cel["serwer"] not in config_zakres.SERWERY:
            raise BladAkcji("zle-zadanie", "Żądanie musi wskazać serwer: danaco-server albo danaco-nexus.")
        return dict(cel)
    wymagane = {"miejsce", "propozycja"} if akcja == ZAPISZ else {"miejsce"}
    if not isinstance(cel, dict) or set(cel) != wymagane:
        raise BladAkcji("zle-zadanie", "Żądanie musi wskazać miejsce" + (" i przygotowaną propozycję zmiany." if akcja == ZAPISZ else "."))
    config_zapis.rozbierz_miejsce(cel["miejsce"])
    if akcja == ZAPISZ:
        config_zapis.sprawdz_identyfikator_propozycji(cel["propozycja"])
    return dict(cel)


def _pokaz(wartosc: Any) -> str:
    if wartosc is None:
        return "(brak)"
    if isinstance(wartosc, bool):
        return "tak" if wartosc else "nie"
    tekst = ", ".join(str(w) for w in wartosc) if isinstance(wartosc, list) else str(wartosc)
    if not tekst:
        return "(pusto)"
    return tekst if len(tekst) <= MAKS_DLUGOSC_WARTOSCI else tekst[: MAKS_DLUGOSC_WARTOSCI - 1] + "…"


def _tylko_serwer_zapisu(ustawienia: Ustawienia) -> None:
    if not ustawienia.serwer_wydaje_polecenia:
        raise BladAkcji("cel-niedozwolony", f"Konfigurację zmienia się tylko na serwerze {ustawienia.serwer_akcji}, który prowadzi jej historię; drugi serwer pobiera zmiany akcją „wdroż”.")


def _zmiana_pola(roznica: dict[str, Any]) -> str:
    """Wiersz okna potwierdzenia „było → będzie”; zmiana poziomu pozycji (miejsce, polityka) jest w nim wymieniona, bo sama wartość może się nie zmieniać."""
    poziom_bylo, poziom_jest = roznica.get("poziom_bylo"), roznica.get("poziom_jest")
    ze_zmiana_poziomu = poziom_bylo is not None and poziom_jest is not None and poziom_bylo != poziom_jest
    return f"{_pokaz(roznica['bylo'])}{f' (poziom: {poziom_bylo})' if ze_zmiana_poziomu else ''} → {_pokaz(roznica['jest'])}{f' (poziom: {poziom_jest})' if ze_zmiana_poziomu else ''}"


def _zapis_zasobu_wymaga_hasla(ustawienia: Ustawienia, rodzaj: str, propozycja: Callable[[], dict[str, Any]]) -> bool:
    """Jedno wyliczenie „wymaga hasła” dla zapisu zasobu (okno potwierdzenia i wykonanie): zawsze dla reguł kont modelu, dla reguł hooków — gdy propozycja
    dotyka straży krytycznej (`criticality: guard`); propozycję wczytuje się tylko wtedy, gdy decyduje o wyniku."""
    if rodzaj == config_accounts.RODZAJ:
        return True
    return rodzaj == config_hooks.RODZAJ and config_hooks.proposal_requires_password(ustawienia, propozycja())


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    """Zapis i cofnięcie zmiany reguł hooków dotykającej straży krytycznej (`criticality: guard`) wymagają ponownego hasła Danaco Official;
    zapis i cofnięcie reguł kont modelu (`model-accounts`) — zawsze."""
    if akcja == ZAPISZ_ZASOB:
        rodzaj = str(cel.get("zakres", "")).partition("/")[0]
        return _zapis_zasobu_wymaga_hasla(ustawienia, rodzaj, lambda: config_zasoby.wczytaj_propozycje(ustawienia, cel["propozycja"]))
    if akcja == COFNIJ and config_zasoby.zakres_zatwierdzenia(ustawienia, cel["commit"]) in (f"{config_accounts.RODZAJ}/{config_accounts.IDENTYFIKATOR}", "dostepy/dostepy"):
        return True
    if akcja == COFNIJ and config_zasoby.zakres_zatwierdzenia(ustawienia, cel["commit"]) == f"{config_hooks.RODZAJ}/{config_hooks.IDENTYFIKATOR}":
        return config_hooks.commit_requires_password(ustawienia, cel["commit"])
    return False


def _opis_zapisu_zasobu(ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    propozycja = config_zasoby.wczytaj_propozycje(ustawienia, cel["propozycja"])
    if config_zasoby.zakres(propozycja["rodzaj"], propozycja["zakres_id"]) != cel["zakres"]:
        raise BladAkcji("zle-zadanie", "Propozycja dotyczy innej zmiany niż w żądaniu.")
    if config_zakres.wersja_plikow(ustawienia, sorted(propozycja["pliki"])) != propozycja["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Pliki tej zmiany zmieniły się od przygotowania podglądu. Przygotuj podgląd ponownie.")
    etykieta = config_zasoby.ETYKIETY_RODZAJOW[propozycja["rodzaj"]]
    zmiany = [(r["etykieta"], _zmiana_pola(r)) for r in propozycja["roznice"][:MAKS_ZMIAN_W_OKNIE]]
    ostrzezenia = ["Zmiana zostanie zatwierdzona w repozytorium konfiguracji (z autorem zmiany) i od razu sprawdzona prawdziwym złożeniem dotkniętych miejsc; działa od następnego uruchomienia miejsca.",
                   "Jeśli złożenie któregokolwiek miejsca się nie powiedzie, cała zmiana zostanie cofnięta, a poprzednia działająca konfiguracja zostaje.",
                   "Drugi serwer dostaje zmianę po wysłaniu do repozytorium zdalnego, osobnym krokiem „wdroż”.", *propozycja.get("uwagi", [])]
    return OpisAkcji(
        f"Zapisać zmianę: {etykieta.lower()} {propozycja['zakres_id']}?", ostrzezenia, propozycja["ryzyko"]["poziom"], propozycja["ryzyko"]["powod"], "nie" if propozycja["rodzaj"] == "nowe-miejsce" else "tak",
        "Zakładka Danaco Config › Historia zmian: przycisk „Cofnij” przy tej zmianie." if propozycja["rodzaj"] != "nowe-miejsce"
        else "Założenia miejsca panel nie cofa (usuwanie plików wymaga osobnej zgody właściciela).",
        [("Zakres", f"{etykieta}: {propozycja['zakres_id']}"), ("Autor zmiany", config_zapis.ETYKIETY_AUTOROW[propozycja["autor"]]), ("Pliki", ", ".join(propozycja["pliki"])[:300]), *zmiany],
        wymaga_hasla=_zapis_zasobu_wymaga_hasla(ustawienia, propozycja["rodzaj"], lambda: propozycja),
    )


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    serwer = ustawienia.serwer
    if akcja in AKCJE_SERWERA_ZAPISU:
        _tylko_serwer_zapisu(ustawienia)
    if akcja == ZAPISZ:
        propozycja = config_zapis.wczytaj_propozycje(ustawienia, cel["propozycja"])
        projekt, miejsce = config_zapis.rozbierz_miejsce(propozycja["miejsce"])
        if propozycja["miejsce"] != cel["miejsce"]:
            raise BladAkcji("zle-zadanie", "Propozycja dotyczy innego miejsca niż w żądaniu.")
        if config_zapis.wersja_miejsca(ustawienia, projekt, miejsce) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Konfiguracja miejsca zmieniła się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        zmiany = [(r["etykieta"], _zmiana_pola(r)) for r in propozycja["roznice_pol"][:MAKS_ZMIAN_W_OKNIE]]
        zmiany += [(f"Treść: {r['etykieta']}", f"{r['znaki_bylo']} → {r['znaki_jest']} znaków") for r in propozycja["roznice_tresci"]]
        ryzyko = config_zapis.ryzyko_zmiany(propozycja["roznice_pol"])
        return OpisAkcji(
            f"Zapisać zmianę konfiguracji miejsca {cel['miejsce']}?",
            ["Zmiana zostanie zatwierdzona w repozytorium konfiguracji (z autorem zmiany) i od razu złożona z próbą Code CLI; działa od następnego uruchomienia miejsca.",
             "Jeśli próba Code CLI się nie powiedzie, zmiana zostanie cofnięta, a poprzednia działająca konfiguracja zostaje.",
             "Drugi serwer dostaje zmianę po publikacji, osobnym krokiem „wdroż”."],
            ryzyko["poziom"], ryzyko["powod"], "tak", "Zakładka Danaco Config › Historia zmian: przycisk „Cofnij” przy tej zmianie.",
            [("Miejsce", cel["miejsce"]), ("Autor zmiany", config_zapis.ETYKIETY_AUTOROW[propozycja["autor"]]), *zmiany],
        )
    if akcja == ZAPISZ_ZASOB:
        return _opis_zapisu_zasobu(ustawienia, cel)
    if akcja == WDROZ_POLITYKE:
        return OpisAkcji(
            f"Wdrożyć politykę serwera {cel['serwer']} do /etc/claude-code?",
            ["Wdrożona zostanie zatwierdzona polityka z repozytorium konfiguracji: skrypt najpierw sprawdza ją (składnia, manifest hooków, wartości tajne), potem zapisuje i porównuje z repozytorium.",
             "Polityka obowiązuje w każdej sesji każdego konta na tym serwerze, ale dopiero w sesjach uruchomionych po wdrożeniu."],
            "wysokie", "polityka dotyczy wszystkich sesji na serwerze; błąd mógłby zablokować także sesje naprawcze, dlatego zmiana przeszła wdrożenie próbne przed zapisem.", "tak",
            "Cofnięcie zmiany polityki w historii zmian i ponowne wdrożenie.",
            [("Serwer", cel["serwer"]), ("Plik", config_polityka.sciezka_polityki(cel["serwer"]))],
        )
    if akcja == ZASTOSUJ_ZMIENNE:
        return OpisAkcji(
            f"Zastosować zmienne Danaco na serwerze {cel['serwer']}?",
            ["Serwer pobierze zatwierdzone zmiany konfiguracji (tylko dopisywanie, bez scalania) i uruchomi danaco-code-cli apply-variables: harmonogram i włączenie "
             "automatu wersji, przejęcie kopii aplikacji, składanie po zmianie oraz ponowne uruchomienie jednostek wskazanych w polu „wykonanie” zmienionych zmiennych.",
             *([f"Polecenie trafi na serwer {cel['serwer']} kanałem panelu z serwera {serwer}; brak połączenia da alarm."] if cel["serwer"] != serwer else []),
             "Ponowne uruchomienie jednostki (np. proxy kont modelu) może przerwać zapytania w toku; sesje je ponowią."],
            "srednie", "apply-variables przełącza jednostki systemd i może ponownie uruchomić proxy kont modelu na kilka sekund.", "tak",
            "Cofnięcie zmiany zmiennych w historii zmian (zastosuje się samo).",
            [("Serwer", cel["serwer"]), ("Rejestr", config_zmienne_danaco.PLIK_ZMIENNYCH), ("Zasady wydań", config_zmienne_danaco.PLIK_ZASAD)],
        )
    if akcja == COFNIJ and config_zasoby.zakres_zatwierdzenia(ustawienia, cel["commit"]) is not None:
        opis = config_zasoby.opis_cofniecia(ustawienia, cel["commit"])
        return OpisAkcji(
            f"Cofnąć zmianę {opis['commit']} ({config_zasoby.ETYKIETY_RODZAJOW[opis['rodzaj']].lower()} {opis['zakres']})?",
            ["Pliki wrócą do stanu sprzed tej zmiany (nikt ich potem nie zmieniał), a dotknięte miejsca zostaną złożone z próbą Code CLI; gdy próba się nie powiedzie, cofnięcie samo się wycofa.",
             "Cofnięcie jest nowym zatwierdzeniem w historii; samej zmiany nie usuwa z historii."],
            "srednie" if opis["rodzaj"] != "polityka-serwera" else "wysokie", "cofnięcie zmienia działanie dotkniętych miejsc od następnego uruchomienia.", "tak",
            "Zapisz zmianę ponownie z żądaną treścią.",
            [("Cofana zmiana", f"{opis['commit']}: {opis['temat']}"), ("Pliki", ", ".join(p.rsplit('/', 1)[-1] for p in opis["pliki"])), ("Miejsca", ", ".join(opis["miejsca"]) or "brak")],
            wymaga_hasla=wymaga_hasla(ustawienia, COFNIJ, cel),
        )
    if akcja == COFNIJ:
        opis = config_zapis.opis_cofniecia(ustawienia, cel["commit"])
        usuwane = ", ".join(opis["usunie_pliki"])
        return OpisAkcji(
            f"Cofnąć zmianę {opis['commit']} w miejscu {opis['miejsce']}?",
            ["Pliki miejsca wrócą do stanu sprzed tej zmiany (późniejsze zmiany innych pól zostają), a konfiguracja zostanie złożona z próbą Code CLI.",
             *([f"Ta zmiana utworzyła plik {usuwane}, więc cofnięcie go usunie; jego treść zostaje w historii zmian."] if usuwane else []),
             "Cofnięcie jest nowym zatwierdzeniem w historii; samej zmiany nie usuwa z historii."],
            "srednie", "cofnięcie zmienia działanie miejsca od następnego uruchomienia.", "tak", "Zapisz konfigurację ponownie z żądanymi wartościami.",
            [("Miejsce", opis["miejsce"]), ("Cofana zmiana", f"{opis['commit']}: {opis['temat']}"), ("Pliki", ", ".join(p.rsplit("/", 1)[-1] for p in opis["pliki"])),
             *([("Plik do usunięcia", usuwane)] if usuwane else [])],
        )
    if akcja == OPUBLIKUJ:
        return OpisAkcji(
            f"Wypchnąć konfigurację z serwera {serwer} do repozytorium zdalnego?",
            ["Zatwierdzenia konfiguracji, które jeszcze nie trafiły do repozytorium zdalnego, zostaną wypchnięte; drugi serwer pobierze je akcją „wdroż”."],
            "niskie", "wypchnięcie tylko dodaje zatwierdzenia do repozytorium zdalnego (bez nadpisywania historii).", "nie",
            "Zatwierdzenia wypchniętego do repozytorium zdalnego nie da się wycofać z niego bez ingerencji; cofa się je nową zmianą.", [("Serwer", serwer)],
        )
    return OpisAkcji(
        f"Pobrać konfigurację i złożyć miejsce {cel['miejsce']} na serwerze {serwer}?",
        ["Serwer pobierze zatwierdzenia konfiguracji z repozytorium zdalnego (tylko dopisywanie, bez scalania) i złoży miejsce z próbą Code CLI.",
         "Jeśli złożenie się nie powiedzie, poprzednia działająca konfiguracja złożona zostaje."],
        "niskie", "pobranie dopisuje zatwierdzenia, a poprzednia konfiguracja złożona wraca przy błędzie próby.", "tak",
        "Cofnięcie zmiany w historii konfiguracji i ponowne wdrożenie.", [("Serwer", serwer), ("Miejsce", cel["miejsce"])],
    )


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja in AKCJE_SERWERA_ZAPISU:
        _tylko_serwer_zapisu(ustawienia)
    if akcja == ZAPISZ:
        return config_zapis.zapisz(k, ustawienia, cel)
    if akcja == ZAPISZ_ZASOB:
        return config_zasoby.zapisz(k, ustawienia, cel)
    if akcja == WDROZ_POLITYKE:
        if cel["serwer"] != ustawienia.serwer:
            raise BladAkcji("cel-niedozwolony", f"Politykę serwera {cel['serwer']} wdraża usługa działająca na tamtym serwerze.")
        with blokada_zapisu(ustawienia):
            sprawdz_stan_repozytorium(ustawienia, "", sciezki=[config_polityka.sciezka_polityki(cel["serwer"])])
            return config_polityka.wdroz_polityke(k, ustawienia, cel["serwer"])
    if akcja == ZASTOSUJ_ZMIENNE:
        if cel["serwer"] == ustawienia.serwer:
            return config_zmienne_danaco.zastosuj(k, ustawienia)
        # Drugi serwer: polecenie idzie kanałem panelu do usługi tamtego serwera, a wynik (także brak połączenia, alarm) zostaje zapisany tutaj.
        wpis = config_zmienne_danaco.zastosuj_na_serwerze(k, ustawienia, cel["serwer"])
        if wpis["stan"] != "ok":
            raise BladAkcji("blad-wykonania", wpis["komunikat"])
        return {"komunikat": wpis["komunikat"], "wiersze": wpis.get("wiersze", []), "szczegoly": {"serwer": cel["serwer"]}}
    if akcja == COFNIJ:
        if config_zasoby.zakres_zatwierdzenia(ustawienia, cel["commit"]) is not None:
            return config_zasoby.cofnij(k, ustawienia, cel)
        return config_zapis.cofnij(k, ustawienia, cel)
    if akcja == OPUBLIKUJ:
        with blokada_zapisu(ustawienia):
            return config_zapis.opublikuj_akcja(ustawienia)
    return config_zapis.wdroz(k, ustawienia, cel)
