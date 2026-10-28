import { h, ikona } from "../../common/dom-tree.js";
import { ilosc } from "../../common/formatting.js";
import { adresKonfiguracji } from "../../common/routes.js";
import { MAKS_WYNIKOW_SZUKANIA, budujDrzewo, dzieciPosortowane, liczbaPlikow, nazwaPliku, opisRodzajuZmiany, przodkowie, sciezkaWzgledna, szukajSciezek } from "../../common/configuration-model.js";
import { odczytKonfiguracji, ponowOdczyt } from "../../common/configuration-data.js";
import { bladPobierania, ladowanie } from "../../common/elements-config.js";
import { odswiezWidok } from "../../common/view-rendering.js";

const otwarteKatalogi = new Set();

const pamiecDrzewa = { serwer: null, sciezki: null, drzewo: null, ostatniaWybrana: null };

const filtr = { tekst: "" };

const nowyPlik = { otwarty: false, tekst: "", blad: null };

/* Nowy plik: ścieżka w istniejącym katalogu repozytorium; samo utworzenie to zapis z karty edycji (zatwierdzenie z opisem), więc tu tylko sprawdzenie ścieżki i przejście. */
function przejdzDoNowegoPliku(serwer, pliki) {
  const sciezka = nowyPlik.tekst.trim();
  const rodzic = sciezkaWzgledna(sciezka) ? przodkowie(sciezka).pop() : null;
  if (!sciezkaWzgledna(sciezka)) nowyPlik.blad = "Podaj ścieżkę względną w repozytorium, np. katalog/plik.conf: bez ukośnika na początku i bez „..”.";
  else if (pliki.includes(sciezka)) nowyPlik.blad = "Taki plik już jest w repozytorium.";
  else if (rodzic && !pliki.some((p) => p.startsWith(rodzic + "/"))) nowyPlik.blad = "Katalog „" + rodzic + "” nie istnieje w repozytorium. Wybierz istniejący katalog.";
  else {
    Object.assign(nowyPlik, { otwarty: false, tekst: "", blad: null });
    location.hash = adresKonfiguracji(serwer, sciezka, { karta: "edycja" });
    return;
  }
  odswiezWidok();
}

function wierszNowegoPliku(serwer, pliki) {
  const przycisk = h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "drzewo|nowy", "aria-expanded": nowyPlik.otwarty ? "true" : "false",
    opis: "Tworzy nowy plik w istniejącym katalogu repozytorium. Plik powstaje dopiero po zapisie z opisem zatwierdzenia.", onclick: () => { nowyPlik.otwarty = !nowyPlik.otwarty; nowyPlik.blad = null; odswiezWidok(); } }, "Nowy plik");
  if (!nowyPlik.otwarty) return h("div", { klasa: "configuration-tree-nowy", klucz: "drzewo|nowy-wiersz" }, przycisk);
  return h("form", { klasa: "configuration-tree-nowy", klucz: "drzewo|nowy-wiersz", novalidate: true, onsubmit: (e) => { e.preventDefault(); przejdzDoNowegoPliku(serwer, pliki); } },
    przycisk,
    h("input", { type: "text", klasa: "configuration-tree-pole configuration-tree-pole-nowe", klucz: "drzewo|nowy-pole", wartosc: nowyPlik.tekst, placeholder: "katalog/nazwa-pliku", "aria-label": "Ścieżka nowego pliku w repozytorium",
      autocomplete: "off", spellcheck: "false", oninput: (e) => { nowyPlik.tekst = e.target.value; } }),
    h("button", { type: "submit", klasa: "button window-przycisk button-maly", klucz: "drzewo|nowy-dalej", opis: "Otwiera pusty edytor nowego pliku; niczego jeszcze nie zapisuje." }, "Dalej"),
    nowyPlik.blad ? h("p", { klasa: "field-blad configuration-tree-nowy-blad", rola: "alert", klucz: "drzewo|nowy-blad" }, nowyPlik.blad) : null);
}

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
  return h("span", { klasa: "configuration-tree-zmiana configuration-tree-zmiana-" + o.poziom, opis: o.tekst + " (niezatwierdzone)", etykieta: o.tekst }, "●");
}

function pozycjaPliku(serwer, sciezka, wybrana, zmiany, pelnaSciezka) {
  return h("li", { klucz: "drzewo|plik|" + sciezka, klasa: "configuration-tree-pozycja" },
    h("a", { klasa: "configuration-tree-wiersz configuration-tree-plik", href: adresKonfiguracji(serwer, sciezka), "aria-current": sciezka === wybrana ? "page" : null, opis: pelnaSciezka ? null : sciezka },
      ikona("plik"), h("span", { klasa: "configuration-tree-nazwa" }, pelnaSciezka ? sciezka : nazwaPliku(sciezka)), odznakaZmiany(zmiany.get(sciezka))));
}

function listaWezlow(serwer, wezel, wybrana, zmiany) {
  return h("ul", { klasa: "configuration-tree-lista", klucz: "drzewo|lista|" + wezel.sciezka }, dzieciPosortowane(wezel).map((d) => {
    if (!d.katalog) return pozycjaPliku(serwer, d.sciezka, wybrana, zmiany, false);
    const jestOtwarty = otwarteKatalogi.has(d.sciezka);
    return h("li", { klucz: "drzewo|katalog|" + d.sciezka, klasa: "configuration-tree-pozycja" },
      h("button", { type: "button", klasa: "configuration-tree-wiersz configuration-tree-katalog", "aria-expanded": jestOtwarty ? "true" : "false", onclick: () => przelaczKatalog(d.sciezka), opis: d.sciezka },
        ikona("szewron", jestOtwarty ? "configuration-tree-szewron configuration-tree-szewron-otwarty" : "configuration-tree-szewron"), ikona("katalog"),
        h("span", { klasa: "configuration-tree-nazwa" }, d.nazwa), h("span", { klasa: "configuration-tree-liczba" }, String(liczbaPlikow(d)))),
      jestOtwarty ? listaWezlow(serwer, d, wybrana, zmiany) : null);
  }));
}

function wynikiSzukania(serwer, lista, wybrana, zmiany) {
  const { wyniki, razem } = szukajSciezek(lista.pliki, filtr.tekst);
  if (!razem) return h("p", { klasa: "configuration-tree-pusto", klucz: "drzewo|brak-wynikow" }, "Żaden plik nie pasuje do wyszukiwania.");
  return [
    h("p", { klasa: "k-maly", klucz: "drzewo|liczba-wynikow", "aria-live": "polite" }, razem > MAKS_WYNIKOW_SZUKANIA ? "Pokazano " + MAKS_WYNIKOW_SZUKANIA + " z " + razem + " pasujących plików. Zawęź wyszukiwanie." : ilosc(razem, "pasujący plik", "pasujące pliki", "pasujących plików") + "."),
    h("ul", { klasa: "configuration-tree-lista", klucz: "drzewo|wyniki" }, wyniki.map((s) => pozycjaPliku(serwer, s, wybrana, zmiany, true))),
  ];
}

/* Drzewo plików repozytorium z wyszukiwaniem; wskazany plik rozwija swoje katalogi tylko przy zmianie wyboru, żeby nie blokować zwijania. */
export function drzewoPlikow(serwer, wybrana, zmianyStanu) {
  const wpis = odczytKonfiguracji(serwer, "pliki", { rewizja: "robocza" }, { maxWiekMs: 60000 });
  const zmiany = new Map((zmianyStanu || []).map((z) => [z.sciezka, z.rodzaj]));
  let tresc;
  if (!wpis.dane) {
    tresc = wpis.blad ? bladPobierania(wpis.blad, () => ponowOdczyt(serwer, "pliki", { rewizja: "robocza" }), "drzewo|blad") : ladowanie("Wczytuję listę plików…", "drzewo|ladowanie");
  } else {
    const drzewo = drzewoDla(serwer, wpis.dane);
    if (wybrana && pamiecDrzewa.ostatniaWybrana !== serwer + "|" + wybrana) {
      pamiecDrzewa.ostatniaWybrana = serwer + "|" + wybrana;
      for (const s of przodkowie(wybrana)) otwarteKatalogi.add(s);
    }
    tresc = [
      wpis.dane.obcieto ? h("p", { klasa: "k-maly", klucz: "drzewo|obcieto" }, "Lista plików jest obcięta do " + wpis.dane.pliki.length + " pozycji. Użyj wyszukiwania.") : null,
      filtr.tekst.trim() ? wynikiSzukania(serwer, wpis.dane, wybrana, zmiany) : listaWezlow(serwer, drzewo, wybrana, zmiany),
    ];
  }
  return h("nav", { klasa: "configuration-tree", "aria-label": "Pliki repozytorium", klucz: "drzewo" },
    h("div", { klasa: "configuration-tree-naglowek" }, h("h2", { klasa: "k-etykieta" }, "Pliki"), wpis.dane ? h("span", { klasa: "k-maly" }, ilosc(wpis.dane.pliki.length, "plik", "pliki", "plików")) : null),
    h("div", { klasa: "configuration-tree-szukaj", klucz: "drzewo|szukaj" }, ikona("lupa"),
      h("input", { type: "search", klasa: "configuration-tree-pole", klucz: "drzewo|pole", placeholder: "Szukaj pliku", "aria-label": "Szukaj pliku w repozytorium", autocomplete: "off", wartosc: filtr.tekst, oninput: (e) => { filtr.tekst = e.target.value; odswiezWidok(); } })),
    wpis.dane ? wierszNowegoPliku(serwer, wpis.dane.pliki) : null,
    h("div", { klasa: "configuration-tree-tresc", klucz: "drzewo|tresc" }, tresc));
}
