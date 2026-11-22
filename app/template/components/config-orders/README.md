<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-orders

## Cel
Widok „Centrum zleceń” (`#/zlecenia`): podgląd i sterowanie kolejką zespołu agentów. Karty w adresie (`?karta=`): Zlecenia (zespoły z eksportu `work-orders`, a bez eksportu agenci jednej sesji; warunki stopu, role, przebieg), Agenci (wszyscy agenci w tle trzech kont, wiadomość i zatrzymanie), Decyzje (sprawy z `work-decisions` — tylko pokaz i „Pokaż w sesji”) i Nowe zlecenie (zapis do kolejki zespołu). „Zatrzymaj wszystko” to wyłącznik awaryjny w menu „Więcej”. Widok odświeża się co 5 s, dopóki jest otwarty (ciche odświeżanie nie przerywa wpisywania ani rozwiniętych wierszy). Na nexusie ten sam widok czyta stan nexusa (akcje tylko tam, gdzie działa kolejka zespołu).
Użyte klocki: `resource-state` (stan odczytu), `data-table` + `filter-list` (listy zleceń i agentów, wiersz rozwijany z rolami i przebiegiem, akcje zbiorcze), `detail-panel` (zespół i agent, `?panel=`), `confirm` (wszystkie akcje, także seria), `form` + `form-actions` (nowe zlecenie), `page-tabs`.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `common/views.js` i `common/view-rendering.js` wołają go przez `common/on-demand-package.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną. Nazwy najwyższego poziomu muszą być unikalne w całej stronie i w pakiecie (stąd przyrostki „Zlec”).
- Publiczny interfejs (eksporty): `widokZlecen()`, `pobierzZlecenia(t)`.
- Dane: `GET /api/orders/list`, `/details?id=`, `/agents`, `/decisions`, `/trace?id=<konto:sesja>&nr=&since=`; akcje `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents` przez okno `confirm` (`potwierdzAkcje` z `confirm-adapter`: przygotowanie → potwierdzenie → wykonanie).
- Punkty styku: klasy z przedrostkiem `config-orders-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-orders.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-orders.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
