<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# connectivity

## Cel
Strony „Tunel SSH” (`#/serwer/<serwer>/tunel`, karty `?karta=`: Tunel WireGuard, Tunele SSH, Klucze SSH, Komputer, Test połączeń) i „Terminale” (`#/terminale`, karty `?karta=`: Terminale, tmux i screen).
Tunel: interfejs WireGuard (MTU, port, podsieć 10.77.0.0/24), peery ze stanem uzgodnienia, transferem i opóźnieniem, jednostki `*tunnel*` i `*autossh*` z przekierowaniami i kluczami, procesy ssh z przekierowaniami,
klucze SSH połączeń (ścieżki, odciski, prawa — nigdy treść), komputer właściciela i jego porty (tylko odczyt, bez zmian portproxy), test połączeń z istniejącego modułu Połączenia, restart jednostki tunelu
(akcja `restart-uslugi`) i tunelu WireGuard (akcja `uruchom-ponownie-tunel`) przez okno potwierdzenia, historia restartów z dziennika akcji i werdykt z osobnego odczytu po restarcie.
Terminale: lista terminali Diagnostic z obu serwerów (pamięć usługi i jednostki systemd) na `data-table` z `filter-list` (`?q=`, `?f=serwer.<nazwa>`, `?f=cel.<nazwa>`), sortowaniem kolumn (`?sort=`), panelem szczegółów (`detail-panel`, `?panel=`), zamknięciem pojedynczym i zbiorczym (jedno okno `confirm`) akcją `close-terminal`,
nowy terminal przez istniejącą trasę `#/serwer/<serwer>/terminal`, wykaz sesji tmux i screen kont (tylko odczyt).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `connectivity` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `common/views.js` woła `tunnelView(t)` i `terminalsView(t)` przez `common/on-demand-package.js` (trasy `ssh-tunnel` i `terminals` w `common/route-registry.js`). Arkusz idzie z pakietem.
- Publiczny interfejs (eksporty): `tunnelView(t)`, `terminalsView(t)`.
- Dane: `POST /api/connectivity/tunnel` i `/api/connectivity/terminals` (`{serwer}`), `GET /api/akcje/dziennik?akcja=uruchom-ponownie-tunel&serwer=…` (historia restartów), `POST /api/polaczenia/testuj` (przez `connections-loading.js`). Zmiany wyłącznie akcjami `restart-uslugi`, `uruchom-ponownie-tunel`, `close-terminal` przez `okno-naprawy` i zbiorczo przez okno `confirm` (`alerts/area-bulk.js`). Wczytywanie i błąd odczytów to `Resource` (`alerts/area-entry.js`), sekcje to `section`, fakty to `fact-list`.
- Punkty styku: klasy z przedrostkiem `connectivity-`; nazwy najwyższego poziomu w pakiecie z przedrostkiem `connectivity`, `tunnel`, `terminals`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `connectivity.js` | widoki obu stron, zasoby odczytów, konteksty akcji | danaco-official | tak |
| `connectivity-api.js` | klient API z wymiennym transportem i mapowaniem błędów | danaco-official | tak |
| `connectivity-model.js` | dane widoków bez DOM: stany, filtr, sortowanie, werdykt po restarcie (testy w `tests/js_models/connectivity-model.test.mjs`) | danaco-official | tak |
| `connectivity.css` | arkusz stylów komponentu | danaco-official | tak |

## Sprzątanie
Nic nie przyrasta; odczyty żyją w pamięci karty przeglądarki.
