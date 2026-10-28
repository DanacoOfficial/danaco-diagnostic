# konfiguracja-edycja

## Cel
Edycja pliku repozytorium konfiguracji z zatwierdzeniem w historii: pole treści, opis zatwierdzenia (wymagany), sprawdzenie zmiany (kontrola składni, ocena ryzyka, różnice), opcjonalne testy katalogu i wdrożenie po zapisie, potwierdzenie ryzyka samym przyciskiem zapisu (lista ryzyk w oknie, bez pola do zaznaczenia i bez blokady; „Zapisz mimo błędu składni” to osobny przycisk) oraz przycisk „Usuń plik” z oknem skutków (trasa `POST /api/konfiguracja/usun`) (plik dowiązany do systemu, plik krytyczny, wzorzec sekretu, niezatwierdzone zmiany). Zapis zatwierdza tylko edytowany plik, a przy niezaliczonych testach plik wraca do poprzedniej treści.

## Kto korzysta
- Moduły importujące: `components/configuration-file`.
- Publiczny interfejs (eksporty): `edytorPliku(serwer, sciezka, plik)`.
- Dane: `POST /api/konfiguracja/sprawdz` i `zapisz` przez `common/configuration-data.js`; różnice rysuje `roznice`, wyniki testów i wdrożenia — `konfiguracja-wdrozenie`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-edycja-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-editing.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-editing.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
