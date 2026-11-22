<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# cloud

## Cel
Strona „Chmura” (`#/chmura`, `#/chmura/<dostawca>`): przegląd usług chmurowych firmy z realnych danych dostawców. Karty przeglądu: Przegląd (kafle OVH, Cloudflare, Hugging Face i magazynów sieciowych), Alarmy, Koszty (rachunki OVH, plany Cloudflare, uczciwa uwaga o tym, czego API nie podaje), Limity (zapytania do API i czasy pamięci podręcznej). Strony dostawców: OVH (serwery dedykowane i VPS, domeny, udziały NAS-HA i Veeam z zajętością, rachunki), Cloudflare (strefy, rekordy DNS i certyfikaty tylko do odczytu, workery, ruch i zablokowane żądania), Hugging Face (zasobniki S3, przeglądanie obiektów, pobranie, wysłanie pliku i usunięcie z hasłem), Magazyny sieciowe (udziały z progami 85 % / 90 %, zdalne rclone i szybkość transferów, kopie zapasowe).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `cloud` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `common/views.js` woła `cloudView(t)` i `cloudProviderView(t)` przez `common/on-demand-package.js`. Trasy i temat „Pliki i chmura” są w `common/route-registry.js`.
- Publiczny interfejs (eksporty): `cloudView`, `cloudProviderView`.
- Dane: `GET /api/cloud/ovh`, `/cloudflare`, `/cloudflare/strefa?id=`, `/huggingface`, `/obiekty?zasobnik=&prefiks=&token=`, `/magazyny`, `/limity` (z `?odswiez=1` usługa pyta dostawcę od nowa w granicach limitu zapytań), `POST /api/cloud/obiekt/pobierz` i `GET /api/cloud/obiekt/plik?t=`. Zmiany wyłącznie oknem potwierdzenia (`okno-naprawy`): akcje `cloud.object.upload` i `cloud.object.delete` (hasło przy usunięciu, brak kosza w chmurze). Klucze dostawców czyta tylko usługa; przeglądarka ich nie widzi.
- Punkty styku: klasy z przedrostkiem `cloud-` należą wyłącznie do tego komponentu; z innych komponentów strona używa `blok`, `tabela`, `miernik`, `plakietka`, `komunikat`, `otworzOknoAkcji` i klas pól formularza.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `cloud.css` | arkusz stylów komponentu | administrator | tak |
| `cloud.js` | moduł ES: widoki przeglądu i dostawców, stan odczytów, akcje | administrator | tak |
| `cloud-api.js` | klient API `/api/cloud/…` z wymiennym transportem, nazwy i cele akcji, opis błędu przez wspólny `describeServiceError` (`common/service-error.js`) | administrator | tak |
| `cloud-model.js` | dane widoków bez DOM: tony, odnowienia, formaty, kafelki, alarmy, koszty, limity, panel obiektów (testy: `testy/modele_js/cloud-*.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odczyty i zaznaczenia żyją tylko w pamięci karty przeglądarki.
