<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/template/editor/source

## Cel
Źródło pakietu edytora: opakowanie nad CodeMirror 6 (`input.js`), przypięte wersje pakietów npm (`package.json`, `package-lock.json`)
i budowa esbuildem do `../editor.js`. Wejście wystawia `utworz({ rodzic, tresc, nazwa, tylkoOdczyt, przyZapisie, przyZmianie })`, które
buduje pasek narzędzi, edytor w cieniu DOM (jego style trafiają do arkuszy konstruowanych, bo polityka treści strony nie przepuszcza
elementów `style`) i pasek stanu. Języki: Python, JavaScript, TypeScript, JSON, YAML, TOML, INI i conf, Bash, Caddyfile, Markdown, HTML,
CSS, SQL, XML, nginx, Dockerfile i jednostki systemd (dwa ostatnie z własnych prostych analizatorów w `input.js`).

## Kto korzysta
Konto `danaco-official` przy zmianie edytora lub podniesieniu wersji CodeMirror.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `input.js` | kod edytora: języki, motyw, polskie napisy, skróty klawiszowe | danaco-official | tak |
| `build.mjs` | budowa esbuildem i zbieranie licencji | danaco-official | tak |
| `build.sh` | kopiuje źródło do katalogu w `$TMPDIR`, `npm ci`, buduje i sprząta; `node_modules` nigdy nie trafia do repozytorium | danaco-official | tak |
| `package.json`, `package-lock.json` | dokładne wersje pakietów | danaco-official | tak |

## Sprzątanie
`build.sh` usuwa swój katalog roboczy sam. Zmiana wersji pakietu: edycja `package.json`, `npm install` w katalogu tymczasowym, skopiowanie nowego
`package-lock.json`, potem `build.sh`.
