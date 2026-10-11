# config-silnik

## Cel
Sekcja „Silnik” na stronie miejsca Code CLI (`#/danaco-config/miejsce/<projekt>/<miejsce>`): każda pozycja katalogu silnika
(`danaco-code-cli-config/opcje/silnik.json`, podawana przez zaplecze w kluczu `silnik` odpowiedzi katalogu opcji) z trzema liniami prostego opisu
(„Co to robi”, „Co polecam”, „Dlaczego”), nazwą techniczną, wartością bieżącą i startową, kontrolką według `typ` (`logiczny` — przełącznik,
`wybor` — lista, `liczba` — pole liczby z `min`/`max`, `tekst` — pole, `json` — pole wielowierszowe z kontrolą składni w przeglądarce),
przyciskami „Wartość startowa” i „Usuń”. Pozycje zabronione, wyliczane, nieedytowalne i z miejsc w dawnym układzie mają kontrolkę zablokowaną z powodem.
Grupy (`grupa`) są zwijane; wyszukiwarka przeszukuje nazwę i prosty opis; filtr „Wszystkie / Zmienione / Do decyzji”; pozycje z decyzją
`nie_dotyczy` i `ustawia_silnik` są ukryte, dopóki przełącznik „Pokaż ukryte” ich nie pokaże.

Zmiany są zbierane jako `{ "silnik:<id>": wartość }` (`null` = usuń klucz; `liczba` jako liczba, `logiczny` jako `true`/`false`, `json` jako tekst,
który zaplecze parsuje) i wysyłane tą samą drogą co formularz `config-edycja`: `przygotujPodglad` (`POST /api/danaco-config/podglad`, pole `pola`),
potem okno potwierdzenia `kontekstZapisu` (akcja `zapisz-konfiguracje-miejsca`).

## Kto korzysta
- Moduły importujące: `komponenty/config-miejsce/config-miejsce.js`.
- Publiczny interfejs (eksporty): `sekcjaSilnika(dane, katalog, serwerZapisu)` — `dane` to odpowiedź `GET /api/danaco-config/miejsce`
  (`id`, `wersja`, `pliki`, `uklad`), `katalog` to odpowiedź `GET /api/danaco-config/katalog` (klucz `silnik`).
- Dane: katalog `silnik` jako lista pozycji albo obiekt `{pozycje, grupy}`; pozycja: `id`, `rodzaj`, `nazwa`, `plik`, `sciezka`, `typ`,
  `wartosci` albo `opcje`, `min`, `max`, `grupa`, `decyzja`, `co_robi`, `polecam`, `dlaczego`, `start` (`{wlasciciel, aplikacje}` albo wartość),
  `zabronione`, `wyliczana`, `edytowalna`/`edytowalne`, `powod`, `zakazane_wartosci`, opcjonalnie `wartosc`. Wartość bieżąca pochodzi z `pliki[plik]`
  po `sciezka` (narzędzia: obecność `nazwa` na liście `wbudowane`); bez `pliki` — z pola `wartosc` pozycji, a kontrolki są zablokowane.
- Punkty styku: klasy z przedrostkiem `config-silnik-` należą wyłącznie do tego komponentu; filtr i wyszukiwarka — komponent `filtry`
  (klucz filtra `config-silnik`), różnice — `roznice`, okno potwierdzenia — `okno-naprawy`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-silnik.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-silnik.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
