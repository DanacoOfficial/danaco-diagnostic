# dane

## Cel
Trwałe dane usługi `danaco-diagnostic`, które muszą przetrwać restart i wydanie programu: historia dostępności sprawdzanych stron
i usług firmy (ostatnie 30 dni) oraz ostatnia znana lista celów drugiego serwera. Odrębny katalog, bo `app/` jest podmieniany przy
każdym wydaniu, a `logs/` jest dziennikiem napraw.

## Kto korzysta
- Usługa `danaco-diagnostic.service` — czyta i zapisuje oba pliki po każdym cyklu sprawdzania stron (domyślnie co 2 minuty).
- Strona diagnostyki — pokazuje z nich dostępność z 24 godzin, 7 i 30 dni, przerwy i wykres czasu odpowiedzi (przez stan serwera).
- Właściciel — nie edytuje plików; usunięcie `strony-historia.json` zeruje historię dostępności.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `strony-historia.json` | dla każdego celu i drogi sprawdzania (`zewnatrz`, `lokalnie`): liczniki prób i prób udanych w każdej godzinie z 30 dni, przerwy z czasem trwania, ostatnie czasy odpowiedzi, stan potwierdzania awarii | usługa | tak (zapis atomowy co 10 min i od razu po zmianie stanu celu, wpisy starsze niż 30 dni usuwa usługa) |
| `strony-cele-sasiadow.json` | ostatnia lista celów drugiego serwera (potrzebna zaraz po restarcie, zanim usługa pobierze jego stan) | usługa | tak (odnawiana przy każdej zmianie listy) |

## Sprzątanie
Usługa sama usuwa z historii godziny starsze niż 30 dni oraz cele, które zniknęły z konfiguracji i nie mają już prób z ostatnich
30 dni. Pliki zajmują razem rzędu megabajta. Nic nie wymaga ręcznego sprzątania; po zdjęciu serwera ze strony katalog zostaje
razem z katalogiem wyjścia.
