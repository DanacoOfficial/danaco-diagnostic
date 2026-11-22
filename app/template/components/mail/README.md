<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# poczta

## Cel
Obszar „Poczta” (temat Biuro): domeny, konta, skrzynki, wiadomości i przekazywanie. Widoki składają się na wspólnych klockach widoków: listy to `data-table` z `filter-list`
(stan, domena, rozmiar, szukaj; stan w adresie), zaznaczanie z działaniami zbiorczymi jednym oknem `confirm`, formularze to `form` z paskiem `form-actions`, stany ładowania i błędu to `Resource`,
foldery skrzynki to karty (`page-tabs`), wiadomość otwiera się w `detail-panel`, a Wstecz, okruszki, świeżość i akcje (główna + „Więcej”) daje szkielet strony.

## Kto korzysta
- Moduł jest w pakiecie na żądanie „poczta” (`GET /api/pakiet?nazwa=poczta`; rejestr tras: `mail`, `mail-account`, `mail-domain`, `mailbox`), nie w programie głównym strony. Adres `adresPoczty` leży w `common/routes.js`, a przycisk „Kopiuj” `przyciskKopiuj` w `components/button/button.js`. Klocki widoków są w programie głównym, więc pakiet ich nie powiela.
- Publiczny interfejs (eksporty `mail.js`): `widokPoczta`, `widokKontaPoczty`, `widokDomenyPoczty`, `widokSkrzynki`.
- Adresy (bez zmian): `#/poczta` z kartami w `?karta=` (`konta` domyślna, `domeny`, `przekazywanie`), `#/poczta/konto/<id>` (karty `ustawienia`, `aliasy`), `#/poczta/domena/<id>`, `#/poczta/skrzynka/<konto>[/<folder>[/<wiadomość>]]` (panel wiadomości w `?panel=`, szukanie w `?q=`).
- Stan widoku po „?”: `q`, `f` (filtry `stan`, `domena`, `rozmiar`, `konta`, `rodzaj`, `zalacznik`), `sort`, `row`, `panel`, `karta`. Formularze tworzenia (konto, domena, reguła, adres docelowy) otwiera akcja ze szkieletu; ich stan trzyma `app.poczta.mail`.
- Stan Poczty leży w `app.poczta.mail` (tworzony przy pierwszym użyciu), więc wylogowanie, które podmienia `app.poczta`, usuwa też dane skrzynek i jednorazowe hasła.
- Punkty styku: klasy z przedrostkiem `poczta-` należą wyłącznie do tego komponentu; selektory testów: `data-table` (`mail-accounts`, `mail-domains`, `mail-rules`, `mail-targets`, `mail-zones`, `mail-aliases`, `mail-dns`, `mail-messages`), `data-akcja` (`mail-bulk-*`, `mail-toggle-account`, `mail-reveal`, `mail-form-close`, `mail-message-mode`, `mail-newer`, `mail-older`, `mail-password-done`), `data-form` (`mail-new-<rodzaj>-<numer>`, `mail-settings-<id>`, `mail-alias-<id>`), `data-mail-password`.
- Czynności tylko istniejące (`konto-utworz`, `konto-haslo`, `konto-limit`, `konto-wlacz`, `konto-usun`, `alias-dodaj`, `alias-usun`, `domena-dodaj`, `domena-usun`, `cloudflare/…`); zbiorcze wykonują je po kolei jednym oknem, pomijają konto administracyjne i domeny z kontami i wymieniają pominięte w oknie.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `mail.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `mail.js` | wejście pakietu: widok Poczty z kartami i akcjami szkieletu; eksporty widoków konta, domeny i skrzynki | administrator | tak |
| `mail-model.js` | logika bez DOM: wiersze i wymiary filtrów, plany działań zbiorczych, adresy, opisy pól formularzy (testy: `tests/js_models/mail-model.test.mjs`) | administrator | tak |
| `mail-api.js` | zapytania do usługi i zasoby `Resource` (przegląd, Cloudflare, DNS, foldery, lista wiadomości, wiadomość), seria zmian z ponowieniem | administrator | tak |
| `mail-forms.js` | formularze tworzenia na `form`, jednorazowe hasło, przełącznik „Pokaż hasło” | administrator | tak |
| `mail-actions.js` | czynności z oknem potwierdzenia (pojedyncze i zbiorcze) | administrator | tak |
| `mail-accounts.js`, `mail-domains.js`, `mail-forwarding.js` | karty „Konta”, „Domeny” i „Przekazywanie” | administrator | tak |
| `mail-account-page.js`, `mail-domain-page.js`, `mail-mailbox.js` | strona konta, strona domeny z rekordami DNS, skrzynka z wiadomościami | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
