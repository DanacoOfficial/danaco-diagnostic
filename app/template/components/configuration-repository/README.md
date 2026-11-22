<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# repozytorium-konfiguracji

## Cel
Podgląd i edycja repozytorium konfiguracji `/<serwer>/danaco-config` (`#/serwer/<serwer>/konfiguracja[/<ścieżka pliku>]`) na szkielecie strony: Wstecz, okruszki, świeżość z ⟳, akcja główna z „Więcej ▾” i karty `page-tabs` w adresie (`?karta=`).
Po lewej drzewo plików (sekcja zwijana na telefonie), po prawej: bez pliku karty **Przegląd** (stan, niezatwierdzone zmiany), **Historia** i **Wdrożenie** repozytorium; z plikiem karty **Treść**, **Różnice**, **Historia**, **Wdrożenie** i **Edycja** (`konfiguracja-plik`).
Akcja główna: „Nowy plik” (bez pliku) albo „Edytuj” (plik); „Więcej ▾”: „Strona Git” (`#/git/danaco-config?katalog=<katalog repozytorium>`: strona Git szuka klonu po ścieżce), „Nowy plik”, „Usuń plik…”. Wszystkie czynności idą przez okno `confirm`, stany ładowania i błędu rysuje `Resource` (`resourceView`).

## Kto korzysta
- Widok jest w pakiecie na żądanie „konfiguracja” (`GET /api/pakiet?nazwa=konfiguracja`; trasa `config-repository` w rejestrze tras) razem z komponentami `konfiguracja-*` oraz modułami `common/configuration-model.js` i `common/configuration-data.js`; program główny ma tylko wpis rejestru. Klocki (`section`, `data-table`, `filter-list`, `confirm`, `form`, `form-actions`, `fact-list`, `resource-state`) są z programu głównego.
- Publiczny interfejs (eksporty): `widokKonfiguracji(t)`; `config-repo-resource.js`: `entryResource`, `readConfigRepo`, `configRowId`, `CONFIG_REPO_LABELS`.
- Dane: `POST /api/konfiguracja/*` przez `common/configuration-data.js`; logika bez DOM: `common/configuration-model.js`.
- Punkty styku: klasy z przedrostkiem `repozytorium-konfiguracji-` należą wyłącznie do tego komponentu; treść rysują `konfiguracja-drzewo`, `konfiguracja-plik`, `konfiguracja-historia`, `konfiguracja-edycja`, `konfiguracja-wdrozenie` i `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-repository.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-repository.js` | moduł ES komponentu: szkielet, karty repozytorium, nowy plik | administrator | tak |
| `config-repo-resource.js` | wpis pamięci odczytów jako `Resource`, odczyt na żądanie, etykiety | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
