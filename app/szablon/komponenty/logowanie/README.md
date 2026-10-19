# logowanie

## Cel
Logowanie do programu: karta logowania, sesja, wylogowanie i wygaśnięcie sesji.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/config-dane.js`, `wspolne/config-zasoby-dane.js`, `wspolne/hooki-dane.js`, `wspolne/komunikacja.js`,
  `wspolne/konfiguracja-dane.js`, `wspolne/uruchomienie.js`, `komponenty/asystent`, `komponenty/dostep`, `komponenty/eksplorator`,
  `komponenty/odwiedziny`, `komponenty/okno-naprawy`, `komponenty/profil`, `komponenty/serwery-dodawanie`, `komponenty/strony`, `komponenty/telefon`,
  `komponenty/terminal`, `komponenty/wydania`, `komponenty/zlecenia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `wczytajSesje()`
  - `pokazLogowanie()`
  - `wylogujLokalnie(powod)`
  - `b64DoBufora(tekst)`
  - `buforDoB64(bufor)`
  - `nazwaUrzadzenia()`
  - `kluczeDostepuWPrzegladarce()`
  - `rysujLogowanie()`
  - `async zarejestrujUrzadzenie(sesja)`
  - `pochodzenieKlucza(u)`
  - `async uzyjBiletu()`
  - `zanotujAktywnosc()`
  - `sprawdzBezczynnosc()`
  - `przygotujPrzyciskWylogowania()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `logowanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `logowanie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `logowanie.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |
| `logowanie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
