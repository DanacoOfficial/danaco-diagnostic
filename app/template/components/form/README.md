<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# form

## Cel
Jeden formularz dla widoków, według wzoru Konfiguracji drukarki: sekcje w jednej kolumnie (do 720 px), pole 40 px, etykieta zwykłym pismem, podpowiedź i błąd pod polem, przełączniki, listy wyboru,
sekcje „Zaawansowane” zwijane, walidacja przy opuszczeniu pola, znacznik zmienionego pola, `Ctrl+Enter` = „Zastosuj” i ochrona przed utratą niezapisanych zmian (zmiana strony pyta w oknie potwierdzenia, zamknięcie karty w oknie przeglądarki).
Zastępuje `pole`, formularze Konfiguracji drukarki, Config i Poczty (współistnieją do przebudowy widoków na klocki). Pasek akcji (licznik zmian, „Przywróć wartości”, „Zastosuj”) to osobny klocek `form-actions`.

## Kto korzysta
- Widok przykładowy `components/view-examples` (karta „Formularz”) i klocek `form-actions`.
- Publiczny interfejs (eksporty): `formView(form, options)`, `focusFirstInvalid(form)`.
- Stan i walidacja bez DOM: `common/form-model.js` (`ensureForm`, `createForm`, `changeCount`, `formChangeRows`, `validateForm`…); rejestr ochrony zmian: `common/leave-guard.js`; komunikaty błędów: `MESSAGES` w `common/labels.js`.
- Kliknięcie tuż po wpisaniu: opuszczenie pola przerysowuje formularz tylko wtedy, gdy zmienił się błąd pod polem (`touchChangesView` w `form-model.js`), a `odswiezWidok` czeka na zwolnienie przycisku myszy (`common/redraw-deferral.js`), więc przycisk „Zastosuj” nie ucieka spod wskaźnika w połowie kliknięcia.
- Punkty styku: klasy z przedrostkiem `form-` należą wyłącznie do tego komponentu (pasek akcji ma własne `form-actions-`); selektory testów: `data-form`, `data-pole`, `data-zmienione`, `data-sekcja`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `form.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `form.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
