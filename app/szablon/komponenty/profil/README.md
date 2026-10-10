# profil

## Cel
Profil właściciela: dane, zmiana hasła, urządzenia i powiadomienia.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js`, `komponenty/telefon/telefon.js`.
- Publiczny interfejs (eksporty): `komunikatProfilu`, `przyciskProfilu`, `dzialanieProfilu`, `widokProfil`.
- Punkty styku: klasy z przedrostkiem `profil-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `profil.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `profil.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
