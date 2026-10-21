# preview-browser

## Cel
Strona „Przeglądarka” (`#/przegladarka`, parametry `?url=`, `?projekt=`, `?kandydat=`): szybki podgląd produkcji projektu i stagingu każdego kandydata bez wychodzenia z Diagnostic. Lista po lewej: projekty → produkcja, staging i kandydaci z rejestrów wydań (wersja, data, stan) oraz pozostałe witryny Caddy; po prawej podgląd. Tryby: ramka przez wewnętrzne proxy Diagnostic (hasło basic-auth dokłada serwer), zrzut z przeglądarki bezgłowej na danaco-nexus (400 albo 1366 px) i „Otwórz w nowej karcie”. Pasek: poprzedni/następny adres z historii, przeładowanie, adres z podpowiedziami historii, szerokość urządzenia (telefon, tablet, laptop, pełna), kod odpowiedzi, czas serwera i czas ładowania w przeglądarce. Porównanie obok siebie: produkcja i kandydat w dwóch ramkach, przewijanie razem (opcjonalne).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `preview-browser` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `wspolne/widoki.js` woła `previewBrowserView(t)` przez `wspolne/pakiet-na-zadanie.js` (trasa `preview-browser` w `wspolne/route-registry.js`, temat „Serwery”, grupa „Łączność”). Arkusz stylów idzie z pakietem.
- Publiczny interfejs (eksporty): `previewBrowserView(t)`.
- Dane: `GET /api/preview-browser/targets`, `POST /api/preview-browser/ticket`, `/probe`, `/screenshot`; treść podglądu `GET /api/preview-browser/frame/<ticket>/<path>` (ścieżka ramki, bez nagłówka Authorization, bo ramka go nie wyśle; autoryzuje bilet w adresie). Strona niczego nie zmienia na serwerach, więc nie używa okna potwierdzenia.
- Bezpieczeństwo po stronie przeglądarki: ramka ma `sandbox="allow-scripts allow-forms allow-popups"` (bez `allow-same-origin`), `referrerpolicy="no-referrer"`; polityka treści strony ma `frame-src` z adresami usługi; zrzut wraca jako `data:` (`img-src` ma `data:`).
- Punkty styku: klasy z przedrostkiem `preview-browser-` należą wyłącznie do tego komponentu; z innych komponentów strona używa tylko funkcji (`plakietka`, `komunikat`, `pustyKomunikat`) i klas pól formularza (`pole`, `pole-etykieta`, `pole-wejscie`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `preview-browser.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `preview-browser.js` | moduł ES komponentu: widok, stan podglądu, ładowanie paneli, komunikaty z ramek | administrator | tak |
| `preview-browser-api.js` | klient API `/api/preview-browser/…` z wymiennym transportem i mapowaniem błędów | administrator | tak |
| `preview-browser-model.js` | dane widoków bez DOM: drzewo projektów, wybór z adresu, normalizacja adresu, historia, kody odpowiedzi, komunikaty ramki (testy w `testy/modele_js/preview-browser-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Historia paska adresu (najwyżej 20 adresów bez biletów i poświadczeń) leży w pamięci lokalnej przeglądarki pod kluczem `danaco-preview-browser-history`.
