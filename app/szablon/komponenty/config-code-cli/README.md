# config-code-cli

## Cel
Sekcja „Code CLI” na stronie miejsca Code CLI (`#/danaco-config/miejsce/<projekt>/<miejsce>`): każda pozycja katalogu Code CLI
(`danaco-code-cli-config/opcje/code-cli.json`; podawana przez zaplecze w kluczu `code_cli` odpowiedzi katalogu opcji) jako zwarty formularz do przejścia
z góry na dół. Układ: z lewej menu (widoki „Wymaga uwagi” — pozycje do decyzji i z wartością inną niż zalecana, „Ustawione w tym miejscu”, „Niezapisane zmiany”,
„Wszystkie pozycje”, potem tematy katalogu (`tematy`, np. „Model, wysiłek i myślenie”, „Uprawnienia, piaskownica i bezpieczeństwo”) w kolejności z katalogu, z liczbą
pozycji i liczbą pozycji wymagających uwagi; pozycja bez pola `temat` stoi w swojej grupie za tematami); z prawej pozycje wybranego widoku. Pozycja z blokadą
nie ma przycisków zmiany — pod wierszem stoi powód.
Domyślny widok: „Wymaga uwagi”, gdy coś jej wymaga, inaczej „Ustawione w tym miejscu”; wyszukiwarka (nazwa, opisy) pokazuje trafienia ze wszystkich tematów.

Wiersz pozycji: opis po polsku (`co_robi`) i nazwa techniczna, kontrolka według `typ` (`logiczny` — przełącznik, `wybor` — lista z opisem skutku przy każdej
opcji, `liczba` — pole z `min`/`max`, `tekst` — pole, `json` — pole wielowierszowe z kontrolą składni), wartość zalecana dla rodzaju miejsca z przyciskami
„Ustaw zalecaną” i „Usuń”. Pod wierszem zawsze widoczne objaśnienie z katalogu: „U nas” (`dla_nas`), skutek wybranej wartości (`skutki`: `true`/`false`,
klucze wartości wyboru, `wiecej`/`mniej`, `ustawione`/`puste`) i zalecenie (`polecam`, `dlaczego`). Nad listą akcje grupowe dla pokazanych pozycji:
„Ustaw zalecane”, „Włącz wszystkie”, „Wyłącz wszystkie” (z liczbą pozycji). Pozycje zabronione, wyliczane, nieedytowalne i z miejsc w dawnym układzie mają
kontrolkę zablokowaną z powodem. Pozycje z decyzją `nie_dotyczy` i `ustawia_silnik` są domyślnie schowane, chyba że mają wartość albo zmianę; przełącznik je pokazuje.
Pasek z liczbą zmian, podglądem i zapisem jest przyklejony do dołu ekranu. Podsumowanie pokazuje, ile pozycji można ustawić, a ile ma blokadę z powodem.

Pozycje `skille` i `polecenia` (pole `lista_wyboru` z zaplecza, nazwy z katalogu `danaco-code-cli-config/skills/` i z list `polecenia` w `skille.json` miejsc) mają pola zaznaczenia
z listy `opcje` zamiast surowego JSON; zapis idzie jako lista nazw (kolejność zaznaczania zostaje), a zaplecze odrzuca nazwy spoza katalogu skilli.

Pozycja wyliczana przez składanie z innego pola (`zrodlo_id`, `zrodlo_nazwa` z zaplecza) ma przycisk „Przejdź do pola”, który wybiera w menu grupę pola źródłowego i przewija do niego.
Pozycje z treścią mającą własne okno edycji (narzędzia Danaco, programy, instrukcja miejsca) mają podpowiedź, gdzie ją można też zmienić. Pozycja z flagą `wielowierszowy`
(np. dopisek właściciela do instrukcji) dostaje pole wielowierszowe.

Zmiany są zbierane jako `{ "code-cli:<id>": wartość }` (`null` = usuń klucz; `liczba` jako liczba, `logiczny` jako `true`/`false`, `json` jako tekst,
który zaplecze parsuje) i wysyłane tą samą drogą co formularz `config-edycja`: `przygotujPodglad` (`POST /api/danaco-config/podglad`, pole `pola`),
potem okno potwierdzenia `kontekstZapisu` (akcja `zapisz-konfiguracje-miejsca`). Podgląd pokazuje ryzyko (niskie, średnie, wysokie), wartości „było → będzie” (z poziomem, gdy się zmienia) i różnice
złożonych plików.

Pozycja z odpowiednikiem w polityce zarządzanej miejsca (pola `plik_polityki`, `sciezka_polityki`; ustawienia i zmienne) pokazuje poziom („miejsce” albo „polityka”, odczytany z
`pliki["polityka.json"]` lub z pola `poziom` zaplecza) i przełącznik „Na poziomie polityki”. Wybór poziomu innego niż bieżący jest zmianą (także bez nowej wartości) i idzie do zaplecza
w polu `poziomy` żądania podglądu (`{"code-cli:<id>": "miejsce" | "polityka"}`); powrót do bieżącego poziomu znosi zmianę.

Niezapisane zmiany są szkicem w przeglądarce (klucz `config-szkic|<miejsce>`), który przeżywa odświeżenie strony. Szkic zapisany dla innej wersji miejsca nie wraca do formularza sam:
trafia pod klucz z wersją (`config-szkic-wersja|<miejsce>|<wersja>`), a nad formularzem pojawia się komunikat „Szkic z poprzedniej wersji miejsca” z przyciskami „Pokaż szkic”
(wracają tylko zmiany, które nadal pasują do miejsca) i „Odrzuć szkic”. Rodzaj kontrolki pozycji JSON (przełącznik, pole, lista) jest ustalany od nowa przy każdej zmianie miejsca
lub jego wersji.

## Kto korzysta
- Moduły importujące: `komponenty/config-miejsce/config-miejsce.js`.
- Publiczny interfejs (eksporty): `sekcjaCodeCli(dane, katalog, serwerZapisu)` — `dane` to odpowiedź `GET /api/danaco-config/miejsce`
  (`id`, `wersja`, `pliki`, `uklad`), `katalog` to odpowiedź `GET /api/danaco-config/katalog` (klucz `code_cli`).
- Dane: katalog `code_cli` jako lista pozycji albo obiekt `{pozycje, grupy, tematy}` (`tematy`: `[{id, tytul}]` w kolejności menu); pozycja: `id`, `rodzaj`, `nazwa`, `plik`, `sciezka`, `typ`,
  `wartosci` albo `opcje`, `min`, `max`, `grupa`, `temat`, `decyzja`, `co_robi`, `polecam`, `dlaczego`, `start` (`{wlasciciel, aplikacje}` albo wartość),
  `zabronione`, `wyliczana`, `edytowalna`/`edytowalne`, `powod`, `zakazane_wartosci`, opcjonalnie `wartosc`. Wartość bieżąca pochodzi z `pliki[plik]`
  po `sciezka` (narzędzia: obecność `nazwa` na liście `wbudowane`); bez `pliki` — z pola `wartosc` pozycji, a kontrolki są zablokowane.
- Punkty styku: klasy z przedrostkiem `config-code-cli-` należą wyłącznie do tego komponentu; filtr i wyszukiwarka — komponent `filtry`
  (klucz filtra `config-code-cli`), różnice — `roznice`, okno potwierdzenia — `okno-naprawy`, plakietka ryzyka — `plakietkaRyzyka` ze `wspolne/elementy-config.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-code-cli.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-code-cli.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
