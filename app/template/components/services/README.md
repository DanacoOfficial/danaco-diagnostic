<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# uslugi

## Cel
Obszar „Usługi”: usługi systemowe, ich projekty, ważność i dziennik usługi.

## Kto korzysta
- Moduły importujące: `components/alert-actions/alert-actions.js`, `components/assistant/assistant.js`, `components/logs/logs.js`, `components/repair-window/repair-window.js`, `components/processes/processes.js`, `components/tutorial/tutorial.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/details/details.js`, `components/tasks/tasks.js`, `common/areas-registry.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `WAZNOSCI`, `nazwaProjektu`, `plakietkaWaznosci`, `komorkaProjektu`, `wymiaryProjektuIWaznosci`, `zgodneZWymiarami`, `STANY_SESJI_CLAUDE`, `plakietkaStanuSesji`, `STANY_USLUG`, `uslugi`, `problemUslugi`, `DZIALANIA_USLUG`, `KOLEJNOSC_DZIALAN_USLUG`, `ETYKIETY_PLIKU_USLUGI` i inne.
- Punkty styku: klasy z przedrostkiem `uslugi-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `services.js` | moduł ES komponentu | administrator | tak |
| `area-list.js` | wspólny składnik list obszarów (lista z filtrami + data-table, zbiorcze potwierdzenie, zasób z wpisu odczytu) | administrator | tak |
| `services-view.js` | widok obszaru „Usługi” (pakiet „obszary”): lista z grupami jednostek o tym samym wzorcu nazwy | administrator | tak |
| `services.css` | style list obszarów | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
