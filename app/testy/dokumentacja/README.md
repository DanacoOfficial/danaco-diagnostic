# app/testy/dokumentacja

## Cel
Testy zgodności dokumentacji z repozytorium: podział README korzenia na dokumenty bez utraty treści, tabele w dokumentach równe wynikowi
generatora z plików kontraktu i odsyłacze między dokumentami wskazujące istniejące pliki i nagłówki.

## Kto korzysta
Wykonawcy zmieniający dokumenty w `dokumentacja/`, `README.md` korzenia albo pliki kontraktu `app/testy/kontraktowe/kontrakt/`; uruchomienie:
`cd app && /usr/bin/python3 -m unittest testy.dokumentacja -q`. Narzędzia, które testy ładują po ścieżce pliku, leżą w `narzedzia/dokumentacja/`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | opis pakietu, `load_tests` (samo `python3 -m unittest testy.dokumentacja` uruchamia wszystkie testy katalogu) i `wczytaj_narzedzie` (ładowanie skryptów z `narzedzia/dokumentacja/` po ścieżce pliku) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `readme-przed-podzialem.sha256` | skrót treści dawnego `README.md` (wiersze bez nagłówków i pustych, po zwinięciu białych znaków, posortowane) i zatwierdzenie, z którego tekst pochodzi | administrator | tak |
| `test_tabele_kontraktu.py` | tabele w dokumentach równe wynikowi `tabela_tras.py`, opisy obejmujące cały kontrakt, trasy opisane ręcznie istniejące w kontrakcie | administrator | tak |
| `test_odsylacze.py` | odsyłacze względne `[…](ścieżka#kotwica)` w dokumentach Markdown (poza `docs/`) wskazują istniejący plik albo katalog i istniejący nagłówek (kotwice jak na GitHubie; bloki kodu i odsyłacze z adresem pomijane) | administrator | tak |
| `test_wykazy_readme.py` | tabela „Wykaz” README pakietu dokumentacji zgodna z zawartością katalogu, kolumna „Kto tworzy” z „administrator” (nie „admin”), mapa dokumentów w README korzenia obejmująca każdy dokument | administrator | tak |
| `test_tabele_markdown.py` | kształt tabel Markdown w dokumentach pakietu dokumentacji: każdy wiersz ma tyle komórek co nagłówek (liczenie jak na GitHubie: `\|` w tekście komórki trzeba poprzedzić ukośnikiem) | administrator | tak |
| `test_podzial_readme.py` | podział README po nagłówkach: mapa obejmuje każdy nagłówek dawnego README raz, suma treści dokumentów równa skrótowi, pliki z mapy istnieją, `README.md` ma najwyżej 150 wierszy | administrator | tak |

## Sprzątanie
Testy niczego nie zapisują poza katalogami tymczasowymi usuwanymi po teście. Bez repozytorium git (kopia samego kodu) testy odczytujące dawne
README z gita są pomijane.
