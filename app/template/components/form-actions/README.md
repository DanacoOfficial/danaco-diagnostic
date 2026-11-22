<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# form-actions

## Cel
Pasek akcji formularza, przyklejony do dołu strony: po lewej licznik zmian („● 2 zmiany”), po prawej „Przywróć wartości” (obrys) i „Zastosuj” (granatowy). „Zastosuj” sprawdza wszystkie pola
(pierwsze błędne dostaje fokus i ogłoszenie dla czytnika), otwiera okno potwierdzenia z podglądem „było → będzie”, po potwierdzeniu woła zapis i zapisuje wartości jako bieżące.

## Kto korzysta
- Widok przykładowy `components/view-examples` (karta „Formularz”).
- Publiczny interfejs (eksporty): `formActions(form, options)`, `applyForm(form, options)` (też dla `Ctrl+Enter`); opcje: `onApply(zmienioneWartości, form)`, `target`, `confirmTitle`, `risk`, `reversible`, `successMessage`.
- Zależności: klocki `form` i `confirm`, model `common/form-model.js`.
- Punkty styku: klasy z przedrostkiem `form-actions-` należą wyłącznie do tego komponentu; selektory testów: `data-form-actions`, `data-akcja` (`restore`, `apply`), `data-zmiany` (liczba zmian).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `form-actions.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `form-actions.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
