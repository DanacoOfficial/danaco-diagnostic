"""Zapis plików stanu, danych i sekretów (projekt architektury, rozdz. B.7): wyłącznie przez `rdzen/pliki.py` (`zapisz_atomowo`,
`zapisz_atomowo_w_katalogu`; plik tymczasowy, `fsync`, podmiana). Dwie zapadki, obie zamrożone z powodem przy każdym wpisie i tylko malejące:

1. bezpośrednie `write_text(`, `write_bytes(` i `open(…, "w")` poza tym modułem — część zapisów z natury nie jest podmianą pliku (plik jądra,
   dziennik pisany przez inny proces, plik tymczasowy w katalogu roboczym), reszta przejdzie na `zapisz_atomowo`;
2. własne kopie zapisu atomowego, czyli `os.fsync(` poza tym modułem — każda to powielenie jego logiki (A03-21).

Moduł jest rozpoznawany po dawnej nazwie (patrz `test_warstwy`); gdy rozbicie modułu przenosi zapis, wpis zmienia identyfikator na moduł
docelowy, a liczba zostaje."""

import ast
import collections
import unittest
import warnings

from .test_warstwy import wczytaj_narzedzie

# Identyfikator modułu → (liczba bezpośrednich zapisów plików, powód). „Zasadny”: zapis nie może być atomową podmianą pliku; „do zmiany”:
# przejdzie na `zapisz_atomowo` (waga niska, fala 3 — W21).
ZAPISY_ZAMROZONE: dict[str, tuple[int, str]] = {
    "__main__": (1, "do zmiany: plik wyjściowy polecenia `strona --do` (zapis strony zbiorczej wskazanym plikiem)"),
    "akcje": (1, "zasadny: zapis liczby `3` do pliku jądra (zrzut pamięci podręcznej); po rozbiciu centrum akcji (W13) w module akcji serwera"),
    "config_instrukcje": (2, "zasadny: pliki wejściowe generatora zasad w katalogu tymczasowym, usuwanym zaraz po wywołaniu generatora"),
    "config_zapis": (1, "zasadny: łata cofania w kopii roboczej (nakładka w katalogu tymczasowym), czytana przez `git apply`"),
    "domeny.aktualizacje.zadanie": (1, "zasadny: dziennik zadania instalacji pisany strumieniowo przez proces potomny (stdout i stderr)"),
    "domeny.pliki.pliki_krytyczne": (1, "zasadny: przepisanie ścieżek w kopii drzewa Caddy w katalogu tymczasowym, przed kontrolą `caddy validate`"),
    "dyski_szczegoly": (2, "zasadny: plik zamka `flock` i znacznik trwającego pomiaru katalogu (efemeryczne, zastępowane przy każdym pomiarze)"),
    "geolokalizacja": (2, "do zmiany: stan pobierania bazy (`.nowy` + `os.replace` bez `fsync`) i pobranie bazy MMDB strumieniowo do pliku obok"),
    "konta_bezpieczenstwo": (1, "zasadny: plik tymczasowy z hasłem dla `chpasswd` (0600, nadpisywany zerami i usuwany od razu)"),
    "strony": (1, "do zmiany: lista celów sąsiadów (`.tmp` + `os.replace` bez `fsync`)"),
    "strony_historia": (1, "do zmiany: historia dostępności stron (`.tmp` + `os.replace` bez `fsync`)"),
}
# Identyfikator modułu → (liczba wywołań `os.fsync(`, powód): własne kopie zapisu atomowego poza `rdzen/pliki.py`.
WLASNE_KOPIE_ZAMROZONE: dict[str, tuple[int, str]] = {
    "archiwum_zip": (1, "do zmiany: archiwum ZIP pisane strumieniem do pliku obok i podmieniane (W05)"),
    "asystent_ustawienia": (2, "do zmiany: ustawienia i instrukcja asystenta zapisywane na koncie asystenta z `fsync` pliku i katalogu (W10)"),
    "domeny.alarmy.wyciszenia_akcje": (1, "do W13: plik wyciszeń alarmów, zapis przeniesiony tu z `zbieracze/wyciszenia_alarmow.py` (W02); "
                                          "`zapisz_atomowo(model.plik(ustawienia), json, 0o600)`"),
    "geolokalizacja": (1, "do zmiany: pobrana baza MMDB synchronizowana przed zamianą (W09)"),
    "klucze_ssh": (2, "do zmiany: zapis pliku kluczy z zachowaniem właściciela, `fsync` pliku i katalogu (W06)"),
    "uprawnienia": (3, "zasadny: dziennik cofania uprawnień — dopisywanie z `fsync`, nie podmiana pliku (W05)"),
    "wspolne.sciezki": (2, "zasadny: zapis obok z podmianą zachowujący właściciela i prawa pliku (eksplorator plików)"),
}
MODUL_ZAPISU_ATOMOWEGO = "rdzen.pliki"
TRYBY_ZAPISU = set("wax+")


def _tryb_zapisu(wywolanie: ast.Call) -> bool:
    """Czy `open(...)` / `Path.open(...)` otwiera do zapisu (tryb tekstowy podany literałem)."""
    funkcja = wywolanie.func
    numer = 1 if isinstance(funkcja, ast.Name) else 0
    tryb = None
    if len(wywolanie.args) > numer and isinstance(wywolanie.args[numer], ast.Constant):
        tryb = wywolanie.args[numer].value
    for slowo in wywolanie.keywords:
        if slowo.arg == "mode" and isinstance(slowo.value, ast.Constant):
            tryb = slowo.value.value
    return isinstance(tryb, str) and bool(TRYBY_ZAPISU & set(tryb))


def zapisy_w_zrodle(zrodlo: str) -> int:
    liczba = 0
    for wezel in ast.walk(ast.parse(zrodlo)):
        if not isinstance(wezel, ast.Call):
            continue
        funkcja = wezel.func
        if isinstance(funkcja, ast.Attribute) and funkcja.attr in ("write_text", "write_bytes"):
            liczba += 1
        elif (isinstance(funkcja, ast.Name) and funkcja.id == "open") or (isinstance(funkcja, ast.Attribute) and funkcja.attr == "open"):
            liczba += _tryb_zapisu(wezel)
    return liczba


def synchronizacje_w_zrodle(zrodlo: str) -> int:
    """Liczba wywołań `os.fsync(...)` (i `<moduł>.fsync(...)`): znak własnej kopii zapisu atomowego."""
    return sum(1 for wezel in ast.walk(ast.parse(zrodlo))
               if isinstance(wezel, ast.Call) and isinstance(wezel.func, ast.Attribute) and wezel.func.attr == "fsync")


def liczby_w_pakiecie(licz) -> collections.Counter[str]:
    """Identyfikator modułu → wynik `licz(źródło)` dla modułów pakietu poza aliasami i poza `rdzen/pliki.py`."""
    g = wczytaj_narzedzie()
    moduly = g.wczytaj_moduly()
    ident = g.identyfikatory(moduly)
    wynik: collections.Counter[str] = collections.Counter()
    for nazwa, modul in moduly.items():
        if modul.alias_dla or nazwa == MODUL_ZAPISU_ATOMOWEGO:
            continue
        wynik[ident[nazwa]] += licz(modul.sciezka.read_text(encoding="utf-8"))
    return wynik


def ponad_limit(obecne: collections.Counter[str], zamrozone: dict[str, tuple[int, str]]) -> list[str]:
    return sorted(f"{m}: {n} (dopuszczalnie {zamrozone.get(m, (0, ''))[0]})" for m, n in obecne.items() if n > zamrozone.get(m, (0, ""))[0])


def ponizej_limitu(obecne: collections.Counter[str], zamrozone: dict[str, tuple[int, str]]) -> list[str]:
    """Wpisy z limitem wyższym niż stan faktyczny (zapisów mniej niż zamrożono albo moduł zniknął): do zaostrzenia."""
    return sorted(f"{m}: zamrożone {n}, jest {obecne.get(m, 0)}" for m, (n, _) in zamrozone.items() if obecne.get(m, 0) < n)


def ostrzez_o_luzie(nazwa: str, obecne: collections.Counter[str], zamrozone: dict[str, tuple[int, str]]) -> None:
    luzne = ponizej_limitu(obecne, zamrozone)
    if luzne:  # mniej jest dozwolone; ostrzeżenie przypomina o zaostrzeniu limitu albo usunięciu wpisu
        warnings.warn(f"{nazwa} z limitem wyższym niż stan faktyczny (zaostrz albo usuń wpis): " + "; ".join(luzne), stacklevel=2)


class TestZapisuAtomowego(unittest.TestCase):
    def test_bezposrednie_zapisy_plikow_poza_modulem_zapisu_atomowego_nie_przybywaja(self) -> None:
        obecne = liczby_w_pakiecie(zapisy_w_zrodle)
        nowe = ponad_limit(obecne, ZAPISY_ZAMROZONE)
        self.assertEqual(nowe, [], "Zapis pliku poza `rdzen/pliki.py`: użyj `zapisz_atomowo` albo `zapisz_atomowo_w_katalogu`:\n" + "\n".join(nowe))
        ostrzez_o_luzie("ZAPISY_ZAMROZONE", obecne, ZAPISY_ZAMROZONE)

    def test_wlasne_kopie_zapisu_atomowego_poza_modulem_zapisu_nie_przybywaja(self) -> None:
        obecne = liczby_w_pakiecie(synchronizacje_w_zrodle)
        nowe = ponad_limit(obecne, WLASNE_KOPIE_ZAMROZONE)
        self.assertEqual(nowe, [], "Własna kopia zapisu atomowego (`os.fsync`) poza `rdzen/pliki.py`: użyj `zapisz_atomowo`:\n" + "\n".join(nowe))
        ostrzez_o_luzie("WLASNE_KOPIE_ZAMROZONE", obecne, WLASNE_KOPIE_ZAMROZONE)

    def test_kazdy_zamrozony_wpis_ma_dodatnia_liczbe_i_powod(self) -> None:
        for nazwa, lista in (("ZAPISY_ZAMROZONE", ZAPISY_ZAMROZONE), ("WLASNE_KOPIE_ZAMROZONE", WLASNE_KOPIE_ZAMROZONE)):
            for modul, (liczba, powod) in lista.items():
                with self.subTest(lista=nazwa, modul=modul):
                    self.assertGreater(liczba, 0)
                    self.assertRegex(powod, r"^(zasadny|do zmiany|do W\d\d)", "powód zaczyna się od: zasadny, do zmiany albo do W<nn>")

    def test_wykrywanie_zapisow(self) -> None:
        self.assertEqual(zapisy_w_zrodle("p.write_text('x')\np.write_bytes(b'x')\nopen(p, 'w')\nopen(p, mode='ab')\np.open('w')\n"), 5)
        self.assertEqual(zapisy_w_zrodle("open(p)\nopen(p, 'r')\nopen(p, 'rb')\np.open('r')\np.read_text()\nopen(p, tryb)\n"), 0)

    def test_wpisy_ponad_stan_faktyczny_sa_wskazywane_do_zaostrzenia(self) -> None:
        zamrozone = {"a": (2, "zasadny: x"), "b": (1, "do zmiany: y"), "c": (3, "do W13: z")}
        obecne = collections.Counter({"a": 2, "b": 0, "d": 5})
        self.assertEqual(ponizej_limitu(obecne, zamrozone), ["b: zamrożone 1, jest 0", "c: zamrożone 3, jest 0"])
        self.assertEqual(ponad_limit(obecne, zamrozone), ["d: 5 (dopuszczalnie 0)"])

    def test_wykrywanie_wlasnych_kopii_zapisu_atomowego(self) -> None:
        self.assertEqual(synchronizacje_w_zrodle("os.fsync(f.fileno())\nos.fsync(katalog)\nf.flush()\nos.replace(a, b)\n"), 2)
        self.assertEqual(synchronizacje_w_zrodle("zapisz_atomowo(plik, tresc)\nos.sync()\n"), 0)


if __name__ == "__main__":
    unittest.main()
