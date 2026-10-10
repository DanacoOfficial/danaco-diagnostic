# data/kontrole

## Cel
Punkt przyjmowania wyników od strażników aplikacji działających na tym serwerze (np. strażnik e-kancelaria.app). Strażnik
sprawdza to, czego `danaco-diagnostic` nie widzi z zewnątrz (usługi na pętli zwrotnej, kolejkę zadań, próbny bieg), sam
potwierdza awarię kilkoma kolejnymi próbami i zapisuje tu wynik. Usługa czyta katalog przy każdej próbce (co 10 s):
kontrola w stanie `blad` daje alarm krytyczny (e-mail i powiadomienie push z serwera naprawczego), `uwaga` — ostrzeżenie,
a wynik starszy niż jego `waznosc_s` albo nieczytelny — alarm krytyczny o braku wyniku.

## Kto korzysta
- Strażnicy aplikacji (root): zapisują atomowo (plik tymczasowy i zmiana nazwy) plik `<źródło>.json`.
- Usługa `danaco-diagnostic.service` (root): tylko czyta (`app/danaco_diagnostic/kontrole_zewnetrzne.py`).

Format pliku (wersja 1): `{"wersja": 1, "zrodlo": "<nazwa pliku bez .json>", "nazwa": "<nazwa aplikacji>",
"zmierzono": "RRRR-MM-DDTGG:MM:SSZ", "waznosc_s": 60–86400, "kontrole": [{"klucz": "a-z0-9._-", "nazwa", "stan":
"ok"|"uwaga"|"blad", "tekst" (wymagany poza "ok"), "rada", "od"}]}`. Nazwa pliku: małe litery, cyfry i myślniki, `.json`.
Plik musi należeć do roota, mieć prawa bez zapisu dla grupy i innych (np. 0644) i najwyżej 64 KiB; dowiązania są odrzucane.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | instalator | tak |
| `e-kancelaria.json` | wynik strażnika e-kancelaria.app (`ekancelaria-alarm-szybki.timer`, co minutę, tylko na danaco-server) | strażnik e-kancelarii | nie (nadpisywany co minutę) |
| `danaco-config.json` | wynik strażnika zgodności konfiguracji obu serwerów (`danaco-config-zgodnosc.timer`, co 30 min, tylko na danaco-nexus) | `danaco-config-zgodnosc` | nie (nadpisywany co 30 min) |
| `zajetosc-dysku.json` | raport zajętości dysków i pamięci podręcznych z progami (`danaco-zajetosc-raport.timer`, co 6 h, oba serwery) | `danaco-zajetosc raport` | nie (nadpisywany co 6 h) |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Plik strażnika, którego już nie ma, usuwa się ręcznie przez `rm` (kosz): dopóki
leży, jego nieświeży wynik daje alarm krytyczny o braku wyniku.
