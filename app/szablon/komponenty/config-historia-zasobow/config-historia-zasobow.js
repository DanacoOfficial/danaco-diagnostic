import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { kontekstCofnieciaZasobu } from "../../wspolne/config-zasoby-akcje.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Historia zmian instrukcji, bloków, narzędzi MCP, polityki serwera i nowych miejsc: kto zmienił, co, kiedy, różnice i cofnięcie ---------- */
const SCIEZKA_HISTORII_ZASOBOW = "/api/danaco-config/historia-zasobow?limit=60";
const AUTORZY = { wlasciciel: "właściciel", agent: "agent", "poza-panelem": "poza panelem" };
const rozwinieteZasoby = new Set();

function przelaczHistorie(commit) {
  if (rozwinieteZasoby.has(commit)) rozwinieteZasoby.delete(commit);
  else rozwinieteZasoby.add(commit);
  odswiezWidok();
}

function roznice(commit) {
  const sciezka = "/api/danaco-config/zmiana-zasobu?commit=" + encodeURIComponent(commit);
  const wpis = wpisZasobu(sciezka);
  pobierzZasob(sciezka, false);
  if (!wpis.dane) return wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(sciezka, true), "historia-zasobow|blad|" + commit) : ladowanie("Wczytuję różnice…", "historia-zasobow|ladowanie|" + commit);
  return [h("pre", { klasa: "config-historia-zasobow-roznice", tabindex: "0", "aria-label": "Różnice zmiany " + commit, klucz: "historia-zasobow|roznice|" + commit }, wpis.dane.roznice || ""),
    wpis.dane.przyciete ? h("p", { klasa: "przyciszone" }, "Różnice zostały przycięte do 64 KB.") : null];
}

function wiersz(z, serwerZapisu) {
  const otwarty = rozwinieteZasoby.has(z.pelny);
  return h("li", { klasa: "config-historia-zasobow-zmiana", klucz: "historia-zasobow|zmiana|" + z.pelny },
    h("div", { klasa: "config-historia-zasobow-naglowek" },
      h("code", null, z.commit), h("span", { klasa: "config-historia-zasobow-temat" }, z.temat), h("span", { klasa: "przyciszone" }, dataGodzina(z.czas)),
      plakietka("neutralna", AUTORZY[z.autor] || z.autor, null), z.zakres ? plakietka("info", z.zakres, null) : plakietka("neutralna", "poza panelem", "Zmiana zrobiona poza panelem.", null),
      z.cofniete ? plakietka("neutralna", "cofnięta", null) : null),
    h("p", { klasa: "przyciszone config-historia-zasobow-pliki" }, tablica(z.pliki).join(", ")),
    h("div", { klasa: "config-historia-zasobow-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", "aria-expanded": otwarty ? "true" : "false", opis: "Pokazuje albo ukrywa różnice plików tej zmiany.", onclick: () => przelaczHistorie(z.pelny) }, otwarty ? "Ukryj różnice" : "Pokaż różnice"),
      z.mozna_cofnac ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: serwerZapisu ? null : true, opis: "Otwiera okno potwierdzenia cofnięcia tej zmiany.",
        onclick: () => otworzOknoAkcji(kontekstCofnieciaZasobu(serwerZapisu, z)) }, "Cofnij…") : h("span", { klasa: "przyciszone" }, z.powod_blokady || "")),
    otwarty ? roznice(z.pelny) : null);
}

export function trescHistoriiZasobow(raport) {
  const wpis = wpisZasobu(SCIEZKA_HISTORII_ZASOBOW);
  pobierzZasob(SCIEZKA_HISTORII_ZASOBOW, false);
  if (!wpis.dane) return [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(SCIEZKA_HISTORII_ZASOBOW, true), "historia-zasobow|blad") : ladowanie("Wczytuję historię zmian…", "historia-zasobow|ladowanie")];
  const zmiany = tablica(wpis.dane.zmiany);
  return [blok({ klucz: "config-historia-zasobow", tytul: "Historia zmian instrukcji, narzędzi, polityki i nowych miejsc", klasaTytulu: "k-tytul-karty", podtytul: "Zmiany miejsc są w osobnej karcie „Historia zmian”. Cofnięcie jest nowym zatwierdzeniem i przechodzi te same kontrole co zapis." },
    zmiany.length ? h("ul", { klasa: "config-historia-zasobow-lista", klucz: "historia-zasobow|lista" }, zmiany.map((z) => wiersz(z, raport.serwer_zapisu))) : komunikat("info", "Nie ma jeszcze zapisanych zmian tego rodzaju.", null))];
}
