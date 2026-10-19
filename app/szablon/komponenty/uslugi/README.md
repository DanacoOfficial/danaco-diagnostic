# uslugi

## Cel
Obszar „Usługi”: usługi systemowe, ich projekty, ważność i dziennik usługi.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `komponenty/alarmy-dzialania`, `komponenty/asystent`,
  `komponenty/centrum-napraw`, `komponenty/dzienniki`, `komponenty/okno-naprawy`, `komponenty/procesy`, `komponenty/samouczek`,
  `komponenty/sesje-claude`, `komponenty/szczegoly`, `komponenty/zadania`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `WAZNOSCI`
  - `nazwaProjektu(idProjektu)`
  - `plakietkaWaznosci(w)`
  - `komorkaProjektu(idProjektu)`
  - `wymiaryProjektuIWaznosci(lista)` — Przyciski filtra „projekt” i „ważność” z liczbą pozycji; pozycja bez projektu albo oceny ma wartość „brak”.
  - `zgodneZWymiarami(x, f)`
  - `STANY_SESJI_CLAUDE`
  - `plakietkaStanuSesji(stan, bezczynnaOd)`
  - `STANY_USLUG`
  - `uslugi(st)`
  - `problemUslugi(u)`
  - `DZIALANIA_USLUG`
  - `KOLEJNOSC_DZIALAN_USLUG`
  - `ETYKIETY_PLIKU_USLUGI`
  - `akcjeUslugi(u)`
  - `blokadyUslugi(u)`
  - `ryzykoUslugi(u, akcja)`
  - `przyciskDzialaniaUslugi(u, akcja, ctx, opcje)`
  - `ocenaObszaruUslugi(ctx)`
  - `trescUslugi(ctx)`
  - `sekcjaNiewczytanejUslugi(u)` — Karta usługi: wyjaśnienie dla niewczytanej, wyzwalacze z przejściem do zadania, dziennik z odczytu „dziennik” z filtrem jednostki.
  - `zadanieTimera(st, timer)`
  - `wyzwalaczeUslugi(serwer, st, u)`
  - `powiazaniaUslugi(serwer, st, u)`
  - `sekcjaDziennikaUslugi(ctx, u)`
  - `pobierzDziennikiUslugGdyPotrzebne(t)` — Wywoływane po każdym narysowaniu widoku: dziennik pobierany przy wejściu na kartę usługi (i przy powrocie do niej), nie przy odświeżaniu stanu.
  - `uslugaZadania(serwer, st, z)` — Karta zadania: usługa uruchamiana przez timer jako przejście do jej strony (gdy jest na liście usług) i do jej dziennika.
  - `powiazaniaZadania(serwer, st, z)`
  - `jednostkaDziennikaZAdresu(ctx, f)` — Dzienniki: `?jednostka=` ustawia pole jednostki i pobiera wpisy; wysłany formularz zapisuje jednostkę w adresie, więc link prowadzi do tego samego widoku.
  - `zapamietajJednostkeDziennika(serwer, f)`
  - `zrodloWpisuDziennika(serwer, st, x)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `uslugi-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uslugi.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
