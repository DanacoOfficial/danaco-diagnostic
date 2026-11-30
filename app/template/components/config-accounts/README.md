<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-accounts

## Cel
Widok „Konta modelu” (`#/konta-modelu`): tabela kont modelu ze stanu limitów publikowanego przez bramę API (`/run/danaco-api-gateway/timeout-accounts.json`: stan i zużycie 5 h / tydzień, odnowienia, skrócony identyfikator organizacji z grupą kont tej samej organizacji, etykieta `@domena` albo adres, liczba pracujących agentów w tle, maska tokenu: prefiks, 4 ostatnie znaki i długość), pełne tworzenie nowego tokenu z panelu przez logowanie OAuth (akcje `model-account-oauth-start` — adres logowania Anthropic z PKCE, i `model-account-oauth-finish` — kod wklejony po zalogowaniu jako sekret żądania; wymianę kodu na token, kontrolę API przez bramę, zapis w magazynie bramy i lustro na drugim serwerze robi pomocnik roota `danaco-official-accounts`, a wynik to raport per magazyn: ścieżka i zapis), pole etykiety konta (zapis w `labels.json` przez rodzaj `timeout-accounts`), alternatywnie wymiana tokenu wklejonego przez Danaco Official (akcja `model-account-token-set`, sekret żądania poza celem, kontrola jednym zapytaniem API, to samo lustro) oraz pomiar kont na żądanie przez bramę (`model-account-check`). Pełnego tokenu widok nie pokazuje: magazyn tokenów bramy (`root:danaco-api-gateway 0600`) jest dla panelu nieczytelny, a odsłonięcia tokenu (dawna akcja `model-account-reveal`) nie ma. Reguł przełączania kont w widoku nie ma: rotacja jest w bramie (nieskończona, każde żądanie 1..N); w repozytorium konfiguracji (`danaco-server-config/api-gateway/timeout-accounts`) zostają tylko `config.json` (`max_state_age_s`) i `labels.json`, a zapis idzie przez okno potwierdzenia z hasłem (rodzaj `timeout-accounts` w `zapisz-zasob-konfiguracji`; edycja reguł jest odrzucana).

Klocki: `resource-state`, `data-table` + `filter-list` (lista kont), `detail-panel` (szczegóły konta, `?panel=`), `section` + `fact-list` (reguły i token), `confirm` („Zmierz teraz”, usuwanie); akcje z hasłem (`model-account-reveal`, `oauth-finish`, `token-set`, zapis reguł) zostają w dawnym oknie akcji, bo `confirm` nie ma pola hasła.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `common/views.js` i `common/on-demand-package.js` wołają go po wejściu na trasę. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną. Wejście: wyszukiwarka („Konta modelu”) i odnośnik w karcie Koszty › Konta.
- Publiczny interfejs (eksporty): `widokKontModelu(t)`, `pobierzKontaModelu(t)`.
- Dane: `GET /api/model-accounts` (bez tokenów), `POST /api/danaco-config/podglad-zasobu` (rodzaj `timeout-accounts`), akcje `model-account-token-set`, `model-account-oauth-start`, `model-account-oauth-finish`, `model-account-check`, `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-accounts-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-accounts.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-accounts.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Pełny token nigdy nie trafia do strony. Kod logowania i identyfikator przebiegu żyją w pamięci strony do zakończenia; weryfikator PKCE nigdy nie opuszcza panelu (przebieg wygasa po 15 minutach).
