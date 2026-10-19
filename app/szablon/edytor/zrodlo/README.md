# app/szablon/edytor/zrodlo

## Cel
Źródło pakietu edytora: opakowanie nad CodeMirror 6 (`wejscie.js`), przypięte wersje pakietów npm (`package.json`, `package-lock.json`)
i budowa esbuildem do `../edytor.js`. Wejście wystawia `utworz({ rodzic, tresc, nazwa, tylkoOdczyt, przyZapisie, przyZmianie })`, które
buduje pasek narzędzi, edytor w cieniu DOM (jego style trafiają do arkuszy konstruowanych, bo polityka treści strony nie przepuszcza
elementów `style`) i pasek stanu. Języki: Python, JavaScript, TypeScript, JSON, YAML, TOML, INI i conf, Bash, Caddyfile, Markdown, HTML,
CSS, SQL, XML, nginx, Dockerfile i jednostki systemd (dwa ostatnie z własnych prostych analizatorów w `wejscie.js`).

## Kto korzysta
Konto `danaco-official` przy zmianie edytora lub podniesieniu wersji CodeMirror.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `wejscie.js` | kod edytora: języki, motyw, polskie napisy, skróty klawiszowe | danaco-official | tak |
| `zbuduj.mjs` | budowa esbuildem i zbieranie licencji | danaco-official | tak |
| `zbuduj.sh` | kopiuje źródło do katalogu w `$TMPDIR`, `npm ci`, buduje i sprząta; `node_modules` nigdy nie trafia do repozytorium | danaco-official | tak |
| `package.json`, `package-lock.json` | dokładne wersje pakietów | danaco-official | tak |

## Sprzątanie
`zbuduj.sh` usuwa swój katalog roboczy sam. Zmiana wersji pakietu: edycja `package.json`, `npm install` w katalogu tymczasowym, skopiowanie nowego
`package-lock.json`, potem `zbuduj.sh`.
