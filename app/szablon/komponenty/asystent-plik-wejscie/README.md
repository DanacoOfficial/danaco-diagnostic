# asystent-plik-wejscie

## Cel
Ukryte pole wyboru plików dla załączników rozmowy z asystentem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript i bez klas CSS: znacznik ma tylko `id="asystent-plik-wejscie"`. Obsługuje go `komponenty/asystent/asystent-widok.js`
  (ustawia `accept` z listy dozwolonych rozszerzeń, otwiera wybór plików z menu „+” i wysyła wybrane pliki do rozmowy).
- Punkty styku: identyfikator `asystent-plik-wejscie` należy do komponentu `asystent`; inne komponenty go nie używają.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `asystent-plik-wejscie.html` | stały znacznik `<input type="file" id="asystent-plik-wejscie" multiple hidden>` wstawiany do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
