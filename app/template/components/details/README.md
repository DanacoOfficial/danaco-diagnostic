<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# szczegoly

## Cel
Strony szczegółów (proces, usługa, kontener, maszyna, sesja, alarm, grupa pamięci) i panel szczegółów. Jeden opis rodzaju (`szczegol*`: fakty, akcje, sekcje, powiązania) daje i stronę pod dotychczasowym adresem
(`#/serwer/<serwer>/<obszar>/<id>`), i panel obok listy (`?panel=<id>`, klocek `detail-panel`) z odnośnikiem „Otwórz jako stronę”. Strona ma „W skrócie” jako `fact-list`, sekcje jako `section`, procesy usługi, kontenera i grupy
otwierają panel procesu obok strony.

## Kto korzysta
- Program główny (`details.js`): pomoce wspólne `faktySzczegolow`, `sekcjaSzczegolow`, `zapamietajWidziany`, `zniknal`, `szkieletSzczegolow`, `alarmyElementu` (używają ich Zadania, Usługi, Kontenery, Maszyny, Sesje, Aktualizacje, Witryny i widoki Danaco Config),
  adres strony szczegółów (`szczegolyAdres`), wejścia widoków (`widokProces` … `widokGrupa`, wołane z `common/views.js`) i `danePanelu(rodzaj, serwer, element)`.
- Pakiet na żądanie „szczegoly” (`details-views.js`): opisy rodzajów, strony i dane panelu (`szczegolyDanePanelu`); do czasu załadowania strona pokazuje nagłówek i komunikat, a panel — „Wczytuję szczegóły…”. Wymaga połączenia z usługą diagnostyki.
- Listy (Usługi, Procesy, Kontenery, Maszyny, Zadania, Sesje, Alarmy) używają panelu tak: `detailPanel({ key, items, getId: (e) => <identyfikator wiersza>, render: (e) => danePanelu(rodzaj, serwer, e) })`; wiersz otwiera panel przez `openDetailPanel(id)`.
  Element maszyny to `{ strefa (obiekt strefy), maszyna }`, pozostałe rodzaje — obiekty ze stanu serwera (proces, usługa, kontener, sesja, alarm, grupa pamięci).
- Czynności panelu to te same przyciski co na stronie (okno potwierdzenia, blokada napraw), uruchamiane z panelu.
- Punkty styku: klasy z przedrostkiem `szczegoly-` należą wyłącznie do tego komponentu; selektory testów: `data-section` (`fakty`, `powiazane`, sekcje rodzaju), `data-fact`, `data-detail-panel`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `details.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `details.js` | moduł ES komponentu (program główny): pomoce wspólne, adresy, wejścia do pakietu | administrator | tak |
| `details-views.js` | opisy rodzajów, strony i dane panelu (pakiet na żądanie „szczegoly”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
