# nowa-wersja

## Cel
Wykrywanie nowej wersji programu i przeładowanie strony.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/komunikacja.js`, `wspolne/pakiet-na-zadanie.js`, `wspolne/uruchomienie.js`, `komponenty/config-code-cli`,
  `komponenty/config-edycja`, `komponenty/config-instrukcja`, `komponenty/config-mcp`, `komponenty/config-nowe-miejsce`,
  `komponenty/config-podagenci`, `komponenty/config-polityka`, `komponenty/config-zmienne-danaco`, `komponenty/dostepy`, `komponenty/hooki`,
  `komponenty/konfiguracja-edycja`, `komponenty/konta-modelu`, `komponenty/pasek-wierzch`, `komponenty/telefon`, `komponenty/zlecenia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `AKTUALIZACJA`
  - `wersjaStrony()` — Wersja tej strony (wstawiona przy składaniu) albo null, gdy nieznana; porównują ją z wersją usługi pakiety na żądanie.
  - `zarejestrujBlokadePrzeladowania(blokada)`
  - `zglosNowaWersje(wersja)` — Pakiet na żądanie przyniósł inną wersję programu niż ta strona: strona prosi o odświeżenie tą samą drogą co wykrycie nowej wersji.
  - `async sprawdzWersjeProgramu(poPowrocie)` — Wersję programu porównuje z tą, którą zwraca usługa ze strony, z której pochodzi ta strona (lekka trasa /api/zdrowie).
  - `przygotujSprawdzanieWersji()`
<!-- koniec -->
- Blokady przeładowania: komponent z formularzem rejestruje przez `zarejestrujBlokadePrzeladowania(fn)` funkcję zwracającą prawdę, gdy ma niezapisane zmiany; samoczynne przeładowanie na nową wersję programu czeka wtedy, aż zmiany zostaną zapisane albo odrzucone, a próba przeładowania powtarza się co 5 s. Rejestrują się tak formularze Danaco Config (`config-edycja`, `config-code-cli`, `config-instrukcja`, `config-mcp`, `config-polityka`, `config-podagenci`, `config-zmienne-danaco`, `config-nowe-miejsce`, `hooki`), repozytorium konfiguracji (`konfiguracja-edycja`) oraz ekrany `dostepy`, `konta-modelu` i `zlecenia`. Komponent z pakietu na żądanie rejestruje się przy wczytaniu modułu; komponent z programu głównego
  (`konfiguracja-edycja`) dopiero przy pierwszym użyciu stanu formularza, bo jego moduł leży w cyklu importów z `nowa-wersja.js` i rejestr jeszcze nie istnieje, gdy moduł się wykonuje (pilnuje tego `testy/jednostkowe/interfejs/test_blokady_przeladowania.py`).
- Punkty styku: klasy z przedrostkiem `nowa-wersja-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `nowa-wersja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
