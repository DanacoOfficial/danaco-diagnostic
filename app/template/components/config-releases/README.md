<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-releases

## Cel
Widok „Wydania” (`#/wydania`): wydanie panelu z panelu w pięciu krokach — Kontrola, Przygotowanie, Podgląd (commity od produkcji, różnice, ryzyko, zrzuty ekranu i wynik staging), Wydanie (z postępem zadania) i Po wydaniu (kontrola produkcji i pamięci obu usług, powrót automatyczny). „Cofnij” przywraca poprzednią wersję jednym przyciskiem, a „Wypchnij main” wysyła commity na GitHub osobno i tylko po potwierdzeniu. Historia wydań ma przycisk „Cofnij tu”. Wydania działają tylko na danaco-server (projekt leży tylko tam); na nexusie widok jest informacją.

Klocki: `resource-state`, `section` + `fact-list` (kroki: Kontrola, Podgląd, Po wydaniu), `data-table` + `filter-list` (historia wydań z „Cofnij tu”), `confirm` (wydanie, cofnięcie, wypchnięcie); akcja główna i „Więcej ▾” w szkielecie strony.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `common/views.js` i `common/view-rendering.js` wołają go przez `common/on-demand-package.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną. Nazwy najwyższego poziomu muszą być unikalne w całej stronie i w pakiecie (stąd przyrostki „Wydan”).
- Publiczny interfejs (eksporty): `widokWydania()`, `pobierzWydania(t)`.
- Dane: `GET /api/releases/state`, `/preview?version=`, `/screenshot?version=&name=`, `/progress?id=`, `POST /api/releases/check`; akcje `release-prepare`, `release-run`, `release-rollback`, `push-main` przez okno potwierdzenia komponentu `okno-naprawy`.
- Punkty styku: klasy z przedrostkiem `config-releases-` należą wyłącznie do tego komponentu. Instalacja restartuje usługę panelu, więc widok odpytuje postęp co 2 s i znosi chwilowy brak odpowiedzi (zadanie działa poza usługą).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-releases.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-releases.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
