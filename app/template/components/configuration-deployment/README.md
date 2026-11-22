<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# konfiguracja-wdrozenie

## Cel
Plan, testy i wdrożenie katalogów repozytorium konfiguracji w `data-table` (zaznaczanie z działaniami zbiorczymi, wiersz rozwijany `?row=` z wynikiem narzędzia, kolumna „Działania”). „Sprawdź plan” uruchamia narzędzie wdrożenia w trybie `sprawdz` (porównuje zatwierdzone pliki z wdrożonymi, niczego nie zmienia); plan jest ważny, dopóki repozytorium ma to samo zatwierdzenie i te same niezatwierdzone zmiany. „Wdróż…” sprawdza plan od nowa i pokazuje go w oknie `confirm` (ryzyko wysokie, czerwony przycisk), dopiero potwierdzenie wdraża. „Uruchom testy…” (z wyborem pojedynczych testów) też pyta o potwierdzenie. Niezatwierdzone zmiany objęte wdrożeniem są zgłaszane. Karta Wdrożenie pliku pokazuje tylko katalog tego pliku. Wdrożenie katalogu `danaco-mcp-config` uruchamia `danaco-mcp-wdroz` bez argumentu (`config_deployment.py`).
Eksportuje też widoki wyników dla edycji i historii.

## Kto korzysta
- Moduły importujące: `components/configuration-repository`, `components/configuration-file`, `components/configuration-editing`, `components/configuration-history`.
- Publiczny interfejs (eksporty): `widokWdrozen(serwer, stan, opcje)`, `wynikWdrozenia(wynik, klucz)`, `wynikTestow(testy, klucz)`.
- Dane: `POST /api/konfiguracja/wdroz` i `testy` przez `common/configuration-data.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-wdrozenie-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-deployment.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-deployment.js` | moduł ES komponentu | administrator | tak |
| `config-deploy-model.js` | klucz stanu repozytorium, ważność planu, plakietki bez DOM (testy w node) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
