# config-tools-preview

## Cel
Podgląd zmiany w pakiecie narzędzi (Koszty i limity, Konta modelu): to ta sama logika co w `config-preview`, z nazwami z przyrostkiem „Narz” (`stanPodgladuNarz`, `synchronizujPodgladNarz`, `pewnyPodgladNarz`, `wyczyscPodgladNarz`, `blokPodgladuNarz`), bo nazwy funkcji najwyższego poziomu są jedyne w całej stronie. Osobna kopia pozwala trzymać kod poza programem głównym (moduł używany przez dwa pakiety trafia do programu głównego).

## Kto korzysta
- Moduły importujące: `config-costs` (formularz limitów z podglądem liczonym samym) i `config-accounts` (podgląd zmiany etykiety i reguł kont), oba w pakiecie `narzedzia`. Arkusz klas `config-podglad-zasobu-*` jest w komponencie `config-podglad-zasobu`.
- Publiczny interfejs (eksporty): `stanPodgladuNarz`, `wyczyscPodgladNarz`, `synchronizujPodgladNarz`, `pewnyPodgladNarz`, `blokPodgladuNarz`.
- Dane: odpowiedź podglądu przekazana przez wołającego (`pobierz`).
- Punkty styku: zmiany w `config-preview` przenosi się tu ręcznie; zgłoszenie do koordynatora: wspólny moduł podglądu dla dwóch pakietów wymaga zmiany składania (`danaco_diagnostic`), poza zakresem etapu C2.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-tools-preview.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
