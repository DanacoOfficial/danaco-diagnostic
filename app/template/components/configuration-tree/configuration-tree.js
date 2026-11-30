// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { adresKonfiguracji } from "../../common/routes.js";
import { MAKS_WYNIKOW_SZUKANIA, budujDrzewo, dzieciPosortowane, liczbaPlikow, nazwaPliku, opisRodzajuZmiany, przodkowie, szukajSciezek } from "../../common/configuration-model.js";
import { odczytKonfiguracji, ponowOdczyt } from "../../common/configuration-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { section } from "../section/section.js";
import { resourceView } from "../resource-state/resource-state.js";
import { entryResource } from "../configuration-repository/config-repo-resource.js";

/* ---------- Drzewo plików repozytorium konfiguracji w sekcji (zwijanej na telefonie) ----------
   Rozwijane katalogi z liczbą plików, szukanie po fragmencie ścieżki, przełącznik „Tylko zmienione” (pliki z niezatwierdzonymi zmianami) i podświetlenie wybranego pliku.
   Stan rozwinięcia i szukania pamięta moduł (nie wchodzi do adresu, żeby nie mieszać się z filtrami list); lista plików ma stany `Resource`. */
const otwarteKatalogi = new Set();

const pamiecDrzewa = { serwer: null, sciezki: null, drzewo: null, ostatniaWybrana: null };

const filtr = { tekst: "", tylkoZmienione: false };

function drzewoDla(serwer, lista) {
  if (pamiecDrzewa.serwer !== serwer || pamiecDrzewa.sciezki !== lista) {
    Object.assign(pamiecDrzewa, { serwer, sciezki: lista, drzewo: budujDrzewo(lista.pliki) });
  }
  return pamiecDrzewa.drzewo;
}

function przelaczKatalog(sciezka) {
  if (otwarteKatalogi.has(sciezka)) otwarteKatalogi.delete(sciezka);
  else otwarteKatalogi.add(sciezka);
  odswiezWidok();
}

function odznakaZmiany(rodzaj) {
  if (!rodzaj) return null;
  const o = opisRodzajuZmiany(rodzaj);
  return h("span", { klasa: "configuration-tree-zmiana configuration-tree-zmiana-" + o.poziom, "data-config-tree": "change", opis: o.tekst + " (niezatwierdzone)", etykieta: o.tekst }, "●");
}

function pozycjaPliku(serwer, sciezka, wybrana, zmiany, pelnaSciezka) {
  return h("li", { klucz: "drzewo|plik|" + sciezka, klasa: "configuration-tree-pozycja" },
    h("a", { klasa: "configuration-tree-wiersz configuration-tree-plik", "data-config-tree": "file", href: adresKonfiguracji(serwer, sciezka), "aria-current": sciezka === wybrana ? "page" : null, opis: pelnaSciezka ? null : sciezka },
      ikona("plik"), h("span", { klasa: "configuration-tree-nazwa" }, pelnaSciezka ? sciezka : nazwaPliku(sciezka)), odznakaZmiany(zmiany.get(sciezka))));
}

function listaWezlow(serwer, wezel, wybrana, zmiany) {
  return h("ul", { klasa: "configuration-tree-lista", "data-config-tree": "list", klucz: "drzewo|lista|" + wezel.sciezka }, dzieciPosortowane(wezel).map((d) => {
    if (!d.katalog) return pozycjaPliku(serwer, d.sciezka, wybrana, zmiany, false);
    const jestOtwarty = otwarteKatalogi.has(d.sciezka);
    return h("li", { klucz: "drzewo|katalog|" + d.sciezka, klasa: "configuration-tree-pozycja" },
      h("button", { type: "button", klasa: "configuration-tree-wiersz configuration-tree-katalog", "data-config-tree": "folder", "aria-expanded": jestOtwarty ? "true" : "false", onclick: () => przelaczKatalog(d.sciezka), opis: d.sciezka },
        ikona("szewron", jestOtwarty ? "configuration-tree-szewron configuration-tree-szewron-otwarty" : "configuration-tree-szewron"), ikona("katalog"),
        h("span", { klasa: "configuration-tree-nazwa" }, d.nazwa), h("span", { klasa: "configuration-tree-liczba" }, String(liczbaPlikow(d)))),
      jestOtwarty ? listaWezlow(serwer, d, wybrana, zmiany) : null);
  }));
}

function wynikiSzukania(serwer, sciezki, wybrana, zmiany) {
  const { wyniki, razem } = filtr.tekst.trim() ? szukajSciezek(sciezki, filtr.tekst) : { wyniki: sciezki.slice(0, MAKS_WYNIKOW_SZUKANIA), razem: sciezki.length };
  if (!razem) return h("p", { klasa: "configuration-tree-pusto", klucz: "drzewo|brak-wynikow" }, "Żaden plik nie pasuje do wyszukiwania.");
  return [
    h("p", { klasa: "k-maly", klucz: "drzewo|liczba-wynikow", "aria-live": "polite" }, razem > MAKS_WYNIKOW_SZUKANIA ? "Pokazano " + MAKS_WYNIKOW_SZUKANIA + " z " + razem + " pasujących plików. Zawęź wyszukiwanie." : ilosc(razem, "pasujący plik", "pasujące pliki", "pasujących plików") + "."),
    h("ul", { klasa: "configuration-tree-lista", "data-config-tree": "list", klucz: "drzewo|wyniki" }, wyniki.map((s) => pozycjaPliku(serwer, s, wybrana, zmiany, true))),
  ];
}

function zawartoscDrzewa(serwer, lista, wybrana, zmiany) {
  const drzewo = drzewoDla(serwer, lista);
  if (wybrana && pamiecDrzewa.ostatniaWybrana !== serwer + "|" + wybrana) {
    pamiecDrzewa.ostatniaWybrana = serwer + "|" + wybrana;
    for (const s of przodkowie(wybrana)) otwarteKatalogi.add(s);
  }
  const zmienione = [...zmiany.keys()];
  const szukanie = filtr.tekst.trim() !== "" || filtr.tylkoZmienione;
  const sciezki = filtr.tylkoZmienione ? zmienione : lista.pliki;
  return [
    h("div", { klasa: "configuration-tree-szukaj", klucz: "drzewo|szukaj" }, ikona("lupa"),
      h("input", { type: "search", klasa: "configuration-tree-pole", klucz: "drzewo|pole", placeholder: "Szukaj pliku", "aria-label": "Szukaj pliku w repozytorium", autocomplete: "off", "data-akcja": "tree-search", wartosc: filtr.tekst,
        oninput: (e) => { filtr.tekst = e.target.value; odswiezWidok(); } })),
    zmienione.length || filtr.tylkoZmienione ? h("button", { type: "button", klasa: "configuration-tree-przelacznik", klucz: "drzewo|zmienione", "data-akcja": "tree-changed", "aria-pressed": filtr.tylkoZmienione ? "true" : "false",
      opis: "Pokazuje tylko pliki z niezatwierdzonymi zmianami.", onclick: () => { filtr.tylkoZmienione = !filtr.tylkoZmienione; odswiezWidok(); } }, "Tylko zmienione (" + zmienione.length + ")") : null,
    lista.obcieto ? h("p", { klasa: "k-maly", klucz: "drzewo|obcieto" }, "Lista plików jest obcięta do " + lista.pliki.length + " pozycji. Użyj wyszukiwania.") : null,
    h("div", { klasa: "configuration-tree-tresc", klucz: "drzewo|tresc" }, szukanie ? wynikiSzukania(serwer, sciezki, wybrana, zmiany) : listaWezlow(serwer, drzewo, wybrana, zmiany)),
  ];
}

/* Drzewo plików z wyszukiwaniem; wskazany plik rozwija swoje katalogi tylko przy zmianie wyboru, żeby nie blokować zwijania. opcje: { collapsed (sekcja zwinięta domyślnie) }. */
export function drzewoPlikow(serwer, wybrana, zmianyStanu, opcje) {
  const wpis = odczytKonfiguracji(serwer, "pliki", { rewizja: "robocza" }, { maxWiekMs: 60000 });
  const zmiany = new Map(tablica(zmianyStanu).map((z) => [z.sciezka, z.rodzaj]));
  const zasob = entryResource(wpis, () => ponowOdczyt(serwer, "pliki", { rewizja: "robocza" }), (dane) => !tablica(dane.pliki).length);
  return h("nav", { klasa: "configuration-tree", "data-config-tree": "tree", "aria-label": "Pliki repozytorium", klucz: "drzewo" },
    section({ key: "config-repo-tree", title: "Pliki", subtitle: wpis.dane ? ilosc(wpis.dane.pliki.length, "plik", "pliki", "plików") : null, collapsible: true, collapsed: !!(opcje && opcje.collapsed) },
      resourceView(zasob, { key: "config-repo-tree", what: "listę plików", emptyWhat: "plików w repozytorium", height: 320, render: (lista) => zawartoscDrzewa(serwer, lista, wybrana, zmiany) })));
}
