# config-code-cli

## Cel
Sekcja „Code CLI” na stronie miejsca Code CLI (`#/danaco-config/miejsce/<projekt>/<miejsce>`): każda pozycja katalogu Code CLI
(`danaco-code-cli-config/opcje/code-cli.json`; podawana przez zaplecze w kluczu `code_cli`
odpowiedzi katalogu opcji) z trzema liniami prostego opisu
(„Co to robi”, „Co polecam”, „Dlaczego”), nazwą techniczną, wartością bieżącą i startową, kontrolką według `typ` (`logiczny` — przełącznik,
`wybor` — lista, `liczba` — pole liczby z `min`/`max`, `tekst` — pole, `json` — pole wielowierszowe z kontrolą składni w przeglądarce),
przyciskami „Wartość startowa” i „Usuń”. Pozycje zabronione, wyliczane, nieedytowalne i z miejsc w dawnym układzie mają kontrolkę zablokowaną z powodem.
Grupy (`grupa`, z polskim tytułem `tytul` z pola `grupy` katalogu) są zwijane; wyszukiwarka przeszukuje nazwę i prosty opis; filtr „Wszystkie / Zmienione / Do decyzji”; pozycje z decyzją
`nie_dotyczy` i `ustawia_silnik` (wartości pola `decyzja` katalogu) są widoczne domyślnie (przełącznik „Pokaż ukryte” jest włączony); wyłączenie go chowa je. Podsumowanie pokazuje, ile pozycji katalogu można ustawić w miejscu, a ile ma blokadę z powodem.

Pozycje `skille` i `polecenia` (pole `lista_wyboru` z zaplecza, nazwy z katalogu `danaco-code-cli-config/skills/` i z list `polecenia` w `skille.json` miejsc) mają pola zaznaczenia
z listy `opcje` zamiast surowego JSON; zapis idzie jako lista nazw (kolejność zaznaczania zostaje), a zaplecze odrzuca nazwy spoza katalogu skilli.

Pozycja wyliczana przez składanie z innego pola (`zrodlo_id`, `zrodlo_nazwa` z zaplecza) ma przycisk „Przejdź do pola”, który otwiera grupę pola źródłowego i przewija do niego.
Pozycje z treścią mającą własne okno edycji (serwery MCP, programy, instrukcja miejsca) mają podpowiedź, gdzie ją można też zmienić. Pozycja z flagą `wielowierszowy`
(np. dopisek właściciela do instrukcji) dostaje pole wielowierszowe.

Zmiany są zbierane jako `{ "code-cli:<id>": wartość }` (`null` = usuń klucz; `liczba` jako liczba, `logiczny` jako `true`/`false`, `json` jako tekst,
który zaplecze parsuje) i wysyłane tą samą drogą co formularz `config-edycja`: `przygotujPodglad` (`POST /api/danaco-config/podglad`, pole `pola`),
potem okno potwierdzenia `kontekstZapisu` (akcja `zapisz-konfiguracje-miejsca`). Podgląd pokazuje ryzyko (niskie, średnie, wysokie), wartości „było → będzie” (z poziomem, gdy się zmienia) i różnice
złożonych plików.

Pozycja z odpowiednikiem w polityce zarządzanej miejsca (pola `plik_polityki`, `sciezka_polityki`; ustawienia i zmienne) pokazuje poziom („miejsce” albo „polityka”, odczytany z
`pliki["polityka.json"]` lub z pola `poziom` zaplecza) i przełącznik „Na poziomie polityki”. Wybór poziomu innego niż bieżący jest zmianą (także bez nowej wartości) i idzie do zaplecza
w polu `poziomy` żądania podglądu (`{"code-cli:<id>": "miejsce" | "polityka"}`); powrót do bieżącego poziomu znosi zmianę.

## Kto korzysta
- Moduły importujące: `komponenty/config-miejsce/config-miejsce.js`.
- Publiczny interfejs (eksporty): `sekcjaCodeCli(dane, katalog, serwerZapisu)` — `dane` to odpowiedź `GET /api/danaco-config/miejsce`
  (`id`, `wersja`, `pliki`, `uklad`), `katalog` to odpowiedź `GET /api/danaco-config/katalog` (klucz `code_cli`).
- Dane: katalog `code_cli` jako lista pozycji albo obiekt `{pozycje, grupy}`; pozycja: `id`, `rodzaj`, `nazwa`, `plik`, `sciezka`, `typ`,
  `wartosci` albo `opcje`, `min`, `max`, `grupa`, `decyzja`, `co_robi`, `polecam`, `dlaczego`, `start` (`{wlasciciel, aplikacje}` albo wartość),
  `zabronione`, `wyliczana`, `edytowalna`/`edytowalne`, `powod`, `zakazane_wartosci`, opcjonalnie `wartosc`. Wartość bieżąca pochodzi z `pliki[plik]`
  po `sciezka` (narzędzia: obecność `nazwa` na liście `wbudowane`); bez `pliki` — z pola `wartosc` pozycji, a kontrolki są zablokowane.
- Punkty styku: klasy z przedrostkiem `config-code-cli-` należą wyłącznie do tego komponentu; filtr i wyszukiwarka — komponent `filtry`
  (klucz filtra `config-code-cli`), różnice — `roznice`, okno potwierdzenia — `okno-naprawy`, etykiety ryzyka — `ETYKIETY_RYZYKA` ze `wspolne/dla-obszarow.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-code-cli.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-code-cli.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
