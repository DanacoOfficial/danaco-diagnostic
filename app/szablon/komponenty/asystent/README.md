# asystent

## Cel
Asystent AI: panel boczny, pływający pasek z polem pytania, dyktowaniem i rozmową głosową, rozmowa z modelem i jego propozycje napraw.
`asystent.js` trzyma stan rozmowy (`ASYST`), łączność z usługą (`/api/asystent/*`), tryby widoku i mowę; `asystent-widok.js` buduje widoki
(panel, pasek, okno głosowe), menu „+”, załączniki, dyktowanie do pola, przeciąganie i zmianę szerokości panelu.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/komunikacja.js`, `wspolne/uruchomienie.js`, `komponenty/naglowek`, `komponenty/nowa-wersja`,
  `komponenty/pasek-wierzch`, `komponenty/ustawienia-asystenta`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `asystent-widok.js`:
    - `asystAnulujDyktowanie()`
    - `asystRysujZalaczniki()`
    - `asystZamknijMenu()`
    - `asystUstawSzerokosc(szerokosc, zapisz)`
    - `asystBudujPanel()`
    - `asystBudujOkno()`
    - `asystSledzZmianyKontekstu()` — Podgląd kontekstu odświeża się po zmianie widoku, zaznaczenia i otwartych okien; zaznaczenie jest zapamiętywane, bo wpisanie pytania kasuje je na stronie.
  - `asystent.js`:
    - `ASYST_KROK_PRZESUNIECIA`
    - `ASYST_LIMITY`
    - `ASYST_SZEROKOSC`
    - `ASYST_DYKTOWANIE_MIN_B`
    - `ASYST_ZALACZNIKI`
    - `ASYST_PARAMETR_ROZMOWY`
    - `ASYST_BLEDY`
    - `ASYST`
    - `asystZapiszUstawienia()`
    - `zamaskujTekst(tekst)`
    - `asystSkroc(tekst, maks)`
    - `asystPlanujKontekst()` — Zmiany widoku, zaznaczenia i okien przychodzą seriami, więc odświeżenie jest odroczone i łączone.
    - `async asystZadanie(sciezka, cialo, opcje)`
    - `async asystBlad(odp)`
    - `async asystPobierzStan()`
    - `asystZapamietajRozmowe(rozmowa)`
    - `asystWiadomoscZHistorii(d)`
    - `asystPobierzStanGdyPotrzebny()` — Adres usługi jest znany dopiero po pierwszym połączeniu, a odmowa stanu nie ma blokować ponownej próby.
    - `asystDostepny()`
    - `asystWidok()` — Okno głosowe bez rozpoznawania mowy nie ma sensu, więc takiemu serwerowi zostaje panel boczny.
    - `asystUstawWidocznosc()`
    - `asystZmienWidok(widok, fokus)`
    - `asystPrzelaczTryb()`
    - `asystZwinPasek(zwiniety, fokus)`
    - `asystPrzelaczSzczegolyPaska()`
    - `asystPrzelaczZapisDuzy()` — „Powiększ zapis”: okno głosowe szersze, a zapis rozmowy zajmuje większą część ekranu (do czytania odpowiedzi).
    - `asystRysujSzczegolyPaska()`
    - `asystPelnaSzerokosc()` — Na telefonie okno głosowe i rozwinięty pasek stoją u dołu ekranu na całą szerokość i nie dają się przesuwać.
    - `asystUmiescOkno()`
    - `asystPolozenieBiezace()`
    - `asystPrzesunOkno(p, zapisz)`
    - `asystPrzypnijWRogu()`
    - `asystRysujRozmowe()`
    - `asystRysujTranskrypcje()` — Okno głosowe pokazuje tę samą rozmowę co panel czatu (ostatnie 40 wiadomości).
    - `asystMoznaWyslac(tresc)` — Czy pytanie można teraz wysłać; gdy nie, wyjaśnia dlaczego (pole z tekstem zostaje wtedy nietknięte).
    - `async asystWyslij(pytanie, opcje)`
    - `async asystZatrzymajOdpowiedz()`
    - `asystNowaRozmowa()`
    - `asystBladMikrofonu(blad)`
    - `asystMikrofonMozliwy()`
    - `asystTypNagrania()`
    - `asystTekstFazy(faza)` — Wyciszonemu mikrofonowi nie da się przerwać głosem, więc stan czytania tego nie obiecuje.
    - `asystRysujSterowanie()` — Stan przycisków: rozmowa głosowa (pasek, pigułka, okno), dyktowanie, wysyłanie i zatrzymanie.
    - `asystOdswiezPrzyciskWyslij()`
    - `async asystWczytajGlosy()`
    - `asystWybranyGlos()`
    - `asystRysujWyborGlosu()`
    - `asystZapamietajGlos(glos)`
    - `asystPrzerwijMowe()`
    - `asystZakonczRozmoweGlosowa()`
    - `asystPrzelaczWyciszenie()`
    - `async asystRozpoznaj(nagranie, kontroler)`
    - `async asystPrzelaczRozmoweGlosowa()` — Przycisk rozmowy głosowej: przy czytaniu przerywa je i wraca do słuchania, w trakcie rozmowy ją kończy, poza nią zaczyna (i pokazuje okno głosowe).
    - `asystSkrotyKlawiatury(e)`
    - `asystPrzerwijCzytanie()` — Przerwanie czytania odpowiedzi (Esc, przycisk paska na wierzchu, pauza w systemowych kontrolkach multimediów): rozmowa trwa i mikrofon słucha dalej.
    - `asystZacznijZAdresuGdyGotowy()`
    - `asystZacznijPoGescie()`
    - `async asystZatrzymajRozmowe()` — Przycisk „Zatrzymaj” okna: przerywa odpowiedź i czytanie, rozmowa trwa i mikrofon słucha dalej.
    - `asystUruchom()`
<!-- koniec -->
- Znacznik `<input type="file" id="asystent-plik-wejscie">` z komponentu `asystent-plik-wejscie` obsługuje `asystent-widok.js` (załączniki).
- Punkty styku: klasy z przedrostkiem `asystent-` należą wyłącznie do tego komponentu (oba moduły, arkusz `asystent.css`); inne komponenty dostają zmiany
  wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach. Stałe rozmowy głosowej wspólne z oknem ustawień leżą w `wspolne/asystent-stale.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `asystent.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `asystent.js` | moduł ES: stan rozmowy, łączność z usługą, tryby widoku, mowa (rozmowa głosowa, czytanie odpowiedzi) | administrator | tak |
| `asystent-widok.js` | moduł ES: budowa panelu, paska i okna głosowego, menu „+”, załączniki, dyktowanie do pola, przeciąganie, szerokość panelu, śledzenie kontekstu ekranu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
