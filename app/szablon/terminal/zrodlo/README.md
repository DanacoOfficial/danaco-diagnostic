# app/szablon/terminal/zrodlo

## Cel
Źródło pakietu terminala: opakowanie nad xterm.js (`wejscie.js`), przypięte wersje pakietów npm (`package.json`, `package-lock.json`) i budowa
esbuildem do `../terminal.js`. Wejście wystawia `utworz({ rodzic, przyDanych, przyRozmiarze, przyTytule })`, które buduje emulator w cieniu DOM
(jasny motyw zgodny ze stroną, polskie napisy dostępności, kopiowanie Ctrl+Shift+C i Ctrl+Insert, wklejanie Ctrl+Shift+V i Shift+Insert, dopasowanie
do okna) i zwraca obiekt z polem `element` i metodami `zapisz`, `fokus`, `dopasuj`, `rozmiar`, `kopiuj`, `wklej`, `wklejTekst`, `wyslij`,
`wylaczWejscie` i `zniszcz`.
Wersje: `@xterm/xterm` 6.0.0 (22.12.2025), `@xterm/addon-fit` 0.11.0, `@xterm/addon-unicode11` 0.9.0 (najnowsze stabilne, wszystkie starsze niż dwa tygodnie).

## Kto korzysta
Konto `danaco-official` przy zmianie terminala lub podniesieniu wersji xterm.js.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `wejscie.js` | kod terminala: motyw, klawisze kopiowania i wklejania, dopasowanie rozmiaru | danaco-official | tak |
| `styl-csp.js` | zastępnik elementu `style` xterm.js (arkusz konstruowany w cieniu DOM) | danaco-official | tak |
| `zbuduj.mjs` | budowa esbuildem z poprawkami polityki treści i zbieranie licencji | danaco-official | tak |
| `zbuduj.sh` | kopiuje źródło do katalogu w `$TMPDIR`, `npm ci`, buduje i sprząta; `node_modules` nigdy nie trafia do repozytorium | danaco-official | tak |
| `package.json`, `package-lock.json` | dokładne wersje pakietów | danaco-official | tak |

## Sprzątanie
`zbuduj.sh` usuwa swój katalog roboczy sam. Zmiana wersji pakietu: edycja `package.json`, `npm install --package-lock-only` w katalogu tymczasowym,
skopiowanie nowego `package-lock.json`, potem `zbuduj.sh` (budowa zgłosi błąd, jeśli poprawki polityki treści przestały pasować do nowej wersji).
