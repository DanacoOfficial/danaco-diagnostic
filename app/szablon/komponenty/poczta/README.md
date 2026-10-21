# poczta

## Cel
Obszar „Poczta”: domeny, konta, skrzynki, wiadomości i przekazywanie.

## Kto korzysta
- Moduł jest w pakiecie na żądanie „poczta” (`GET /api/pakiet?nazwa=poczta`; rejestr tras: `mail`, `mail-account`, `mail-domain`, `mailbox`), nie w programie głównym strony (etap B0: odzyskanie miejsca w budżecie bajtów). Adres `adresPoczty` leży w `wspolne/trasy.js`, a przycisk „Kopiuj” `przyciskKopiuj` w `komponenty/przycisk/przycisk.js`.
- Publiczny interfejs (eksporty): `widokPoczta`, `widokKontaPoczty`, `widokDomenyPoczty`, `widokSkrzynki`.
- Punkty styku: klasy z przedrostkiem `poczta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `poczta.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `poczta.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
