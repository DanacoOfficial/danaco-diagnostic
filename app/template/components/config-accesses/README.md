<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# config-dostepy

## Cel
Ekran „Dostępy” (`#/dostepy`): terminal panelu (ten serwer i drugi, konto terminala, konsole bash/PowerShell/node i inne z modelu, konsola domyślna),
asystent panelu (konto, pełne uprawnienia bez `/haslo`, dostęp do drugiego serwera i do komputera właściciela) oraz konto techniczne każdego automatu
(połączenia serwer↔serwer kontami z grupy `danaco-runtime`). Wszystko polami wyboru; nazwy kont, kluczy i konsol pochodzą z modelu dostępów w danaco-config
(`danaco-server-config/diagnostic/access.json`, `accesses.py`), a bez modelu z wartości startowych programu (`diagnostic-config/access.json`).
Podgląd (rodzaj `dostepy` w `podglad-zasobu`) liczy się sam chwilę po każdej zmianie pola i pokazuje skutki w plikach konfiguracji w pasku zmian
przypiętym na dole. Jeden przycisk „Zastosuj…” (akcja `zastosuj-dostepy`, jedno hasło Danaco Official) zapisuje zmianę i wdraża ją po kolei na serwerach;
postęp (etapy i kroki) ekran pokazuje na bieżąco, odpytując odczyt, i sam wraca do nowego stanu po zakończeniu. Rozwinięte sekcje zostają rozwinięte po przerysowaniu.
Użyte klocki: `resource-state`, `section`, `data-table` (konta komputera, klucze SSH), `confirm` z wyjątkiem „Zastosuj…” (wymaga hasła, więc idzie dawnym oknem akcji — zgłoszenie do klocka `confirm`).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`); `common/views.js` i `common/on-demand-package.js`
  wołają go po wejściu na trasę. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną. Wejście: menu Narzędzia („Dostępy”) i wyszukiwarka.
- Publiczny interfejs (eksporty): `widokDostepow(t)`, `pobierzDostepy(t)`.
- Dane: `GET /api/dostepy` (bez kluczy prywatnych; polecenia kont technicznych, stan pc-access.tsv, wiersze do dopisania na komputerze), `POST /api/danaco-config/podglad-zasobu` (rodzaj `dostepy`, pola `zmiany` i `polecenia`), akcja `zastosuj-dostepy` (pole `zadanie` odczytu to jej postęp).
- Punkty styku: klasy z przedrostkiem `config-dostepy-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-accesses.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-accesses.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Propozycja zmiany (podgląd) wygasa po 30 minutach w katalogu danych Danaco Config usługi.
