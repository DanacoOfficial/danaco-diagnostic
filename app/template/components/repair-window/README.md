<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# okno-naprawy

## Cel
Okno potwierdzenia naprawy: ocena ryzyka, ostrzeżenia, hasło i wykonanie naprawy.
Kontekst okna (`otworzOknoAkcji`) ma pola: `serwer`, `akcja`, `cel`, `tytul`, `przycisk`, `fakty`, `coSieStanie`, `ryzyko`, `cofniecie`, `ostrzezenia` oraz opcjonalne
`tytulSukcesu` i `tytulBledu` (nagłówki wyniku), `poSukcesie(dane)` (wywoływane po udanym wykonaniu, np. unieważnienie danych widoku) i `nastepne(dane)` (lista kroków
`{tekst, opis, dziala}` pokazanych po sukcesie, np. wdrożenie zmiany na drugim serwerze; każdy krok przechodzi tę samą drogę przygotowania i potwierdzenia).

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/alert-actions/alert-actions.js`, `components/assistant/assistant.js`, `components/access/access.js`, `components/disks/disks.js`, `components/explorer/explorer.js`, `components/repair-history/repair-history.js`, `components/accounts/accounts.js`, `components/containers/containers.js`, `components/login/login.js`, `components/vms/vms.js`, `components/visits/visits.js`, `components/processes/processes.js`, `components/profile/profile.js`, `components/server-addition/server-addition.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/pages/pages.js`, `components/phone/phone.js`, `components/terminal/terminal.js`, `components/services/services.js`, `components/assistant-settings/assistant-settings.js`, `components/sites/sites.js`, `components/tasks/tasks.js`, `components/firewall/firewall.js`, `common/communication.js`.
- Publiczny interfejs (eksporty): `liczbaDzialajacych`, `kontekstZakonczProces`, `kontekstAkcjiUslugi`, `kontekstZatrzymajMaszyne`, `oknoAkcji`, `OKNO`, `KOMUNIKATY_BLEDOW`, `zadanieUslugi`, `bladZOdpowiedzi`, `otworzOknoAkcji`.
- Punkty styku: klasy z przedrostkiem `okno-naprawy-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repair-window.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `repair-window.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
