<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# profil

## Cel
Profil właściciela na wspólnych klockach, w pakiecie na żądanie „profile” (`profile.js`): karty `?karta=` Konto (wygląd, hasło, adres e-mail jako `form` + `form-actions`, „Zastosuj” z oknem potwierdzenia i podglądem „było → będzie”), Urządzenia (klucze logowania i zalogowane urządzenia jako `data-table` z zaznaczaniem i jednym oknem `confirm` na czynność zbiorczą) i Powiadomienia (sekcja z `components/phone/phone-view.js`). Odczyt profilu to zasób `Resource`. Hasła nie zostają w pamięci formularza po zapisie.
Wielkość tekstu (`appearance.js`) zostaje w programie głównym, bo zapamiętaną wielkość trzeba zastosować przy starcie strony.

## Kto korzysta
- Moduły importujące: pakiet „profile” z rejestru tras (`lazyPackage`); `appearance.js` ładuje `index.html`.
- Publiczny interfejs (eksporty): `profileView` (`profile.js`); `WIELKOSCI_TEKSTU`, `wielkoscTekstu`, `zastosujWielkoscTekstu` (`appearance.js`).
- Selektory testów: `data-widok="profile"`, `data-form="profile-…"`, `data-form-actions`, `data-table` (`profil-klucze`, `profil-sesje`), `data-akcja` (`key-add`, `keys-remove-selected`, `sessions-logout-selected`, `table-action`).
- Punkty styku: klasy z przedrostkiem `profil-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `profile.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `profile.js` | widok profilu (pakiet „profile”) | administrator | tak |
| `appearance.js` | wielkość tekstu strony (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
