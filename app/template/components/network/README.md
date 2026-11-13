# siec

## Cel
Obszar „Sieć”: interfejsy, drogi i role.

## Kto korzysta
- Moduły importujące: `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruSiec`, `trescSiec`.
- Punkty styku: klasy z przedrostkiem `siec-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `network.js` | moduł ES komponentu | administrator | tak |
| `network-view.js` | widok obszaru „Sieć” (pakiet „obszary”): połączenia, sąsiedzi, tunel, monitoring | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
