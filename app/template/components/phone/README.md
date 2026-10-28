# telefon

## Cel
Instalacja aplikacji na telefonie i powiadomienia z przeglądarki.

## Kto korzysta
- Moduły importujące: `components/new-version/new-version.js`, `components/profile/profile.js`, `components/notifications-proposal/notifications-proposal.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `skryptPowiadomienPrzegladarki`, `powiadomieniaWPrzegladarce`, `uruchomionoJakoAplikacje`, `zarejestrujSkryptPowiadomien`, `przygotujInstalacjeAplikacji`, `pobierzTelefon`, `wlaczPowiadomienia`, `blokTelefon`.
- Punkty styku: klasy z przedrostkiem `telefon-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `phone.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `phone.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
