# config-hooks

## Cel
Karta „Hooki” w zakładce Danaco Config (hooki to skrypty uruchamiane przez Code CLI przy zdarzeniach; nazwa pojęcia zostaje, bo tak nazywa je dokumentacja Code CLI, a plik reguł to `hook-rules.json`). Na górze, tylko do odczytu: zainstalowane hooki polityki zarządzanej i miejsc wybranego serwera (zdarzenie, dopasowanie, polecenie,
limit, źródło, stan pominięcia w miejscu, opis po polsku) z przejściem do edytora polityki albo miejsca oraz wywołania hooków z 24 godzin według transkryptów. Niżej „Własne reguły”:
reguły hooków jako dane w pliku `hook-rules.json` (repozytorium `danaco-config`). Lista reguł z przełącznikami
(włączona / tylko dziennik / wyłączona, znacznik „auto” dla reguł wyłączonych samoczynnie), formularz reguły w siedmiu sekcjach (tożsamość, warunek, zwolnienie,
warunki dodatkowe I/LUB, zakres z liczbą dotkniętych miejsc, akcja ze stanem, zabezpieczenia), podgląd JSON i różnic, próba na zdarzeniu przykładowym i na
transkryptach z 24 godzin, dziennik trafień reguły oraz wyłącznik awaryjny. Zapis idzie istniejącym potokiem zmian spoza miejsca (podgląd → okno potwierdzenia →
zatwierdzenie → publikacja → wdrożenie na pozostałych serwerach); zmiana reguły krytycznej (guard) wymaga w oknie ponownego hasła Danaco Official. Stałe zabezpieczenia w kodzie
hooków są pokazane tylko do odczytu.

## Kto korzysta
- Moduły importujące: `komponenty/zakladka-config` importuje tylko `config-hooks-ladowanie.js` (wpis `hooki` w `TRESCI_KART`); właściwy komponent ładuje się na żądanie (budżet bajtów strony głównej).
- Publiczny interfejs (eksporty): `trescKartyRegul(raport)` (ładowanie) i `trescRegul(raport)` (pakiet `hooki`). Dawna nazwa `hooksCardContent` zostaje jako cienkie opakowanie, bo importuje ją `zakladka-config.js` (pakiet W07); po zmianie tego importu można ją usunąć.
- Nazwy w kodzie są polskie z przedrostkiem `reguly` (stan `stanRegul`, stałe `REGULY_*`); angielskie zostały tylko pola JSON z kontraktu (`engine`, `state`, `pattern`, `kill_switch` itd.).
- Dane: `wspolne/config-hooks-data.js` — `GET /api/danaco-config/hooki` (oraz `/scope`, `/journal`, `/notifications`, `/trial-24h?id=`, `/zainstalowane`), szablony reguł `REGULY_SZABLONY` (stan „Tylko dziennik”), `POST /api/danaco-config/hooki/validate|trial|trial-24h`,
  `POST /api/danaco-config/podglad-zasobu` (rodzaj `hook-rules`), akcje `zapisz-zasob-konfiguracji`, `rules-kill-switch`, `rule-resume`.
- Przejście do polityki serwera: `zadaniePodkartyZasobow` z `wspolne/config-model.js` (karta „Instrukcje i polityka” otwiera podkartę „Polityka serwera”).
- Punkty styku: klasy z przedrostkiem `config-hooks-` należą wyłącznie do tego komponentu; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-hooks.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu); jest w `index.html` (arkusze są częścią strony; kod komponentu nie) | administrator | tak |
| `config-hooks.js` | moduł ES komponentu (`trescRegul`); nie jest w stronie głównej: usługa składa go z `wspolne/config-hooks-data.js` w pakiet `hooki` | administrator | tak |
| `config-hooks-ladowanie.js` | ładowanie karty tym samym mechanizmem co Wydania, Koszty i Danaco Config (`wspolne/pakiet-na-zadanie.js`, `GET /api/pakiet?nazwa=hooki`); sam jest w pakiecie `config` | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
