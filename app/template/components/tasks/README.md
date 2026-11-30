<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# zadania

## Cel
Obszar „Zadania”: zadania zaplanowane (timery systemd), przebiegi i dzienniki.

## Kto korzysta
- Moduły importujące: `components/alarm/alarm.js`, `components/alert-actions/alert-actions.js`, `components/assistant/assistant.js`, `components/repair-history/repair-history.js`, `components/trash/trash.js`, `components/dashboard/dashboard.js`, `components/services/services.js`, `common/areas-registry.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `zadaniaZStanu`, `nazwaZadania`, `adresZadania`, `ocenaObszaruZadania`, `sekcjaZadanDostepna`, `liczbaZadanZBledem`, `trescZadania`, `kontekstUruchomZadanie`, `kontekstZmianyZadania`, `pobierzSzczegolyZadania`, `widokZadanie`.
- Punkty styku: klasy z przedrostkiem `zadania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tasks.js` | moduł ES komponentu | administrator | tak |
| `tasks-view.js` | widok obszaru „Zadania” (pakiet „obszary”): jedna lista zadań, uruchom/włącz/wyłącz zbiorczo | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
