# config-hooks

## Cel
Karta „Hooki” w zakładce Danaco Config: reguły hooków jako dane w pliku `hook-rules.json` (repozytorium `danaco-config`). Lista reguł z przełącznikami
(włączona / tylko dziennik / wyłączona, znacznik „auto” dla reguł wyłączonych samoczynnie), formularz reguły w siedmiu sekcjach (tożsamość, warunek, zwolnienie,
warunki dodatkowe I/LUB, zakres z liczbą dotkniętych miejsc, akcja ze stanem, zabezpieczenia), podgląd JSON i różnic, próba na zdarzeniu przykładowym i na
transkryptach z 24 godzin, dziennik trafień reguły oraz wyłącznik awaryjny. Zapis idzie istniejącym potokiem zmian spoza miejsca (podgląd → okno potwierdzenia →
zatwierdzenie → publikacja → wdrożenie na drugim serwerze); zmiana reguły krytycznej (guard) wymaga w oknie ponownego hasła Danaco Official. Stałe zabezpieczenia w kodzie
hooków są pokazane tylko do odczytu.

## Kto korzysta
- Moduły importujące: `komponenty/zakladka-config` importuje tylko `config-hooks-ladowanie.js` (wpis `hooki` w `TRESCI_KART`); właściwy komponent ładuje się na żądanie (budżet bajtów strony głównej).
- Publiczny interfejs (eksporty): `hooksCardContent(raport)` (ładowanie) i `hooksContent(raport)` (pakiet).
- Dane: `wspolne/config-hooks-data.js` — `GET /api/danaco-config/hooki` (oraz `/scope`, `/journal`, `/notifications`, `/trial-24h?id=`), `POST /api/danaco-config/hooki/validate|trial|trial-24h`,
  `POST /api/danaco-config/podglad-zasobu` (rodzaj `hook-rules`), akcje `zapisz-zasob-konfiguracji`, `rules-kill-switch`, `rule-resume`.
- Punkty styku: klasy z przedrostkiem `config-hooks-` należą wyłącznie do tego komponentu; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-hooks.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu); nie jest w `index.html`: wchodzi do pakietu ładowanego na żądanie | administrator | tak |
| `config-hooks.js` | moduł ES komponentu (`hooksContent`); nie jest w stronie głównej: usługa składa go z `wspolne/config-hooks-data.js` i arkuszem w pakiet `/config-hooks.js` | administrator | tak |
| `config-hooks-ladowanie.js` | jedyny element w stronie głównej: pobiera pakiet przy pierwszym wejściu na kartę, wykonuje go jako skrypt ze skrótem w polityce treści i dostarcza mu obiekt `api` (funkcje strony) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
