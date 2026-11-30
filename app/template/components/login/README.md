<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# logowanie

## Cel
Logowanie do programu: karta logowania, sesja, wylogowanie i wygaśnięcie sesji. Pola i formularze karty używają klas klocka `form` (`form`, `form-field`, `form-label`, `form-control`, `form-error`); ekran logowania zostaje poza szkieletem strony (działa przed zalogowaniem), więc nie używa `confirm` ani `Resource`.

## Kto korzysta
- Moduły importujące: `components/assistant/assistant.js`, `components/access/access.js`, `components/explorer/explorer.js`, `components/visits/visits.js`, `components/repair-window/repair-window.js`, `components/profile/profile.js`, `components/server-addition/server-addition.js`, `components/pages/pages.js`, `components/phone/phone.js`, `components/terminal/terminal.js`, `common/communication.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `wczytajSesje`, `pokazLogowanie`, `wylogujLokalnie`, `b64DoBufora`, `buforDoB64`, `nazwaUrzadzenia`, `kluczeDostepuWPrzegladarce`, `rysujLogowanie`, `zarejestrujUrzadzenie`, `pochodzenieKlucza`, `uzyjBiletu`, `zanotujAktywnosc`, `sprawdzBezczynnosc`, `przygotujPrzyciskWylogowania`.
- Punkty styku: klasy z przedrostkiem `logowanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `login.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `login.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |
| `login.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
