import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, tablica } from "../../wspolne/formatowanie.js";
import { rozbierzRozniceZunifikowane } from "../../wspolne/roznice-model.js";
import { pobierzZasob, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { kontekstCofnieciaZasobu } from "../../wspolne/config-zasoby-akcje.js";
import { bladPobierania, ladowanie, uwagaOPrzycieciu } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { widokRoznic } from "../roznice/roznice.js";

/* ---------- Historia zmian instrukcji, bloków, narzędzi Danaco, polityki serwera i nowych miejsc: kto zmienił, co, kiedy, różnice i cofnięcie ---------- */
const SCIEZKA_HISTORII_ZASOBOW = "/api/danaco-config/historia-zasobow?limit=60";
const AUTORZY = { wlasciciel: "właściciel", agent: "agent", "poza-panelem": "poza panelem" };
const rozwinieteZasoby = new Set();
// Filtr historii po rodzaju zmiany (przedrostek zakresu zatwierdzenia, np. „hook-rules/hooki”); „wszystkie” pokazuje całość.
const RODZAJE_HISTORII = [["wszystkie", "Wszystkie"], ["hook-rules", "Reguły hooków"], ["instrukcja", "Instrukcje"], ["blok", "Bloki wspólne"], ["mcp", "Narzędzia Danaco"],
  ["polityka-serwera", "Polityka serwera"], ["podagenci", "Podagenci"], ["limits", "Limity pracy"], ["model-accounts", "Konta modelu"], ["dostepy", "Dostępy"], ["zmienne-danaco", "Zmienne Danaco"], ["nowe-miejsce", "Nowe miejsca"]];
const filtrHistorii = { rodzaj: "wszystkie" };

export function ustawRodzajHistorii(rodzaj) {
  filtrHistorii.rodzaj = RODZAJE_HISTORII.some(([id]) => id === rodzaj) ? rodzaj : "wszystkie";
}

function pasujeRodzaj(z) {
  return filtrHistorii.rodzaj === "wszystkie" || String(z.zakres || "").split("/")[0] === filtrHistorii.rodzaj;
}

function przyciskiRodzajow(zmiany) {
  return h("div", { klasa: "config-historia-zasobow-rodzaje", rola: "group", "aria-label": "Rodzaj zmian w historii", klucz: "historia-zasobow|rodzaje" },
    RODZAJE_HISTORII.map(([id, tekst]) => {
      const liczba = id === "wszystkie" ? zmiany.length : zmiany.filter((z) => String(z.zakres || "").split("/")[0] === id).length;
      if (!liczba && id !== "wszystkie" && filtrHistorii.rodzaj !== id) return null;
      return h("button", {
        type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", filtrHistorii.rodzaj === id ? null : "przycisk-obrys"], klucz: "historia-zasobow|rodzaj|" + id,
        "aria-pressed": filtrHistorii.rodzaj === id ? "true" : "false", opis: "Pokazuje tylko zmiany: " + tekst.toLowerCase() + ".",
        onclick: () => { filtrHistorii.rodzaj = id; odswiezWidok(); },
      }, tekst + " (" + liczba + ")");
    }));
}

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
  const pliki = rozbierzRozniceZunifikowane(wpis.dane.roznice);
  return [h("div", { klasa: "config-historia-zasobow-roznice", klucz: "historia-zasobow|roznice|" + commit },
    pliki.length ? pliki.map((p) => h("div", { klucz: "historia-zasobow|plik|" + commit + "|" + p.plik },
      h("p", { klasa: "mono config-historia-zasobow-plik" }, p.plik),
      widokRoznic({ klucz: "historia-zasobow-" + commit + "-" + p.plik, etykieta: "Różnice w pliku " + p.plik, wiersze: p.wiersze })))
      : pustyKomunikat("Zatwierdzenie nie ma różnic tekstowych do pokazania.", "info")),
  uwagaOPrzycieciu(wpis.dane.przyciete, "historia-zasobow|przyciete|" + commit)];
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
  const wszystkie = tablica(wpis.dane.zmiany);
  const zmiany = wszystkie.filter(pasujeRodzaj);
  return [blok({ klucz: "config-historia-zasobow", tytul: "Historia zmian instrukcji, narzędzi, polityki, reguł hooków i nowych miejsc", klasaTytulu: "k-tytul-karty", podtytul: "Zmiany miejsc są w osobnej karcie „Historia zmian”. Cofnięcie jest nowym zatwierdzeniem i przechodzi te same kontrole co zapis (walidacja, złożenie miejsc, hasło dla straży krytycznych)." },
    przyciskiRodzajow(wszystkie),
    zmiany.length ? h("ul", { klasa: "config-historia-zasobow-lista", klucz: "historia-zasobow|lista" }, zmiany.map((z) => wiersz(z, raport.serwer_zapisu))) : komunikat("info", "Nie ma jeszcze zapisanych zmian tego rodzaju.", null))];
}
