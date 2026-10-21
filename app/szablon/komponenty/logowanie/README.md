# logowanie

## Cel
Logowanie do programu: karta logowania, sesja, wylogowanie i wygaśnięcie sesji. Etap C8: pola i formularze karty używają klas klocka `form` (`form`, `form-field`, `form-label`, `form-control`, `form-error`); ekran logowania zostaje poza szkieletem strony (działa przed zalogowaniem), więc nie używa `confirm` ani `Resource`.

## Kto korzysta
- Moduły importujące: `komponenty/asystent/asystent.js`, `komponenty/dostep/dostep.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/profil/profil.js`, `komponenty/serwery-dodawanie/serwery-dodawanie.js`, `komponenty/strony/strony.js`, `komponenty/telefon/telefon.js`, `komponenty/terminal/terminal.js`, `wspolne/komunikacja.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `wczytajSesje`, `pokazLogowanie`, `wylogujLokalnie`, `b64DoBufora`, `buforDoB64`, `nazwaUrzadzenia`, `kluczeDostepuWPrzegladarce`, `rysujLogowanie`, `zarejestrujUrzadzenie`, `pochodzenieKlucza`, `uzyjBiletu`, `zanotujAktywnosc`, `sprawdzBezczynnosc`, `przygotujPrzyciskWylogowania`.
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
