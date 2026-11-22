<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# resource-state

## Cel
Jeden render stanów zasobu z danymi (`Resource`, `common/resource-model.js`) dla wszystkich widoków: wczytywanie (szkielet bloku o docelowej wysokości), odświeżanie (stare dane + pasek postępu),
błąd („Nie udało się pobrać <czego>: <powód>.” + „Spróbuj ponownie”, stare dane z napisem „dane sprzed N min”), brak danych (ikona + „Brak <czego>” + przycisk następnego kroku),
brak połączenia (bez własnego komunikatu: tylko baner globalny). Zastępuje `ladowanie`, `bladPobierania`, `pustyKomunikat` i cztery osobne implementacje zasobu; stare komponenty współistnieją do przebudowy widoków na klocki.

## Kto korzysta
- Moduły importujące: widok przykładowy `komponenty/wzorce/wzorce.js` (pakiet na żądanie „wzorce”) oraz klocki `section`.
- Publiczny interfejs (eksporty): `resourceView(resource, options)`; opcje: `key`, `what`, `emptyWhat`, `height`, `render`, `nextStep`, `onRetry`.
- Model stanów i pobieranie: `common/resource-model.js` (`createResource`, `loadResource`, `bindResource`, `dataAge`), teksty: `MESSAGES` w `common/labels.js`.
- Punkty styku: klasy z przedrostkiem `resource-state-` należą wyłącznie do tego komponentu; stan zasobu jest w atrybucie `data-stan-zasobu` (selektory testów), wysokość szkieletu w `data-wysokosc` (80–480 px).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `resource-state.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `resource-state.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
