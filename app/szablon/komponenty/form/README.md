# form

## Cel
Jeden formularz dla widoków (etap B3), według wzoru Konfiguracji drukarki: sekcje w jednej kolumnie (do 720 px), pole 40 px, etykieta zwykłym pismem, podpowiedź i błąd pod polem, przełączniki, listy wyboru,
sekcje „Zaawansowane” zwijane, walidacja przy opuszczeniu pola, znacznik zmienionego pola, `Ctrl+Enter` = „Zastosuj” i ochrona przed utratą niezapisanych zmian (zmiana strony pyta w oknie potwierdzenia, zamknięcie karty w oknie przeglądarki).
Zastępuje `pole`, formularze Konfiguracji drukarki, Config i Poczty (współistnieją do przebudowy widoków, etap C). Pasek akcji (licznik zmian, „Przywróć wartości”, „Zastosuj”) to osobny klocek `form-actions`.

## Kto korzysta
- Widok przykładowy `komponenty/view-examples` (karta „Formularz”) i klocek `form-actions`.
- Publiczny interfejs (eksporty): `formView(form, options)`, `focusFirstInvalid(form)`.
- Stan i walidacja bez DOM: `wspolne/form-model.js` (`ensureForm`, `createForm`, `changeCount`, `formChangeRows`, `validateForm`…); rejestr ochrony zmian: `wspolne/leave-guard.js`; komunikaty błędów: `MESSAGES` w `wspolne/labels.js`.
- Kliknięcie tuż po wpisaniu (D-1.1): opuszczenie pola przerysowuje formularz tylko wtedy, gdy zmienił się błąd pod polem (`touchChangesView` w `form-model.js`), a `odswiezWidok` czeka na zwolnienie przycisku myszy (`wspolne/odroczenie-rysowania.js`), więc przycisk „Zastosuj” nie ucieka spod wskaźnika w połowie kliknięcia.
- Punkty styku: klasy z przedrostkiem `form-` należą wyłącznie do tego komponentu (pasek akcji ma własne `form-actions-`); selektory testów: `data-form`, `data-pole`, `data-zmienione`, `data-sekcja`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `form.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `form.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
