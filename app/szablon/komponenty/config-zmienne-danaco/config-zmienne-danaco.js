import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { komunikat } from "../komunikat/komunikat.js";

/* ---------- Okno „Zmienne Danaco”: rejestr DANACO_CODE_CLI_* / DANACO_CODE_SESSIONS_* i zamrożenie wersji; każda zmienna z nazwą, opisem, skutkiem i wartością domyślną ---------- */
const SCIEZKA_ZMIENNYCH = "/api/danaco-config/zmienne-danaco";
const stanZmiennych = { baza: null, numer: 0, poczatek: null, biezace: null, autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0, filtr: "" };

function tekstWartosciZmiennej(w) {
  if (w === null || w === undefined) return "";
  return Array.isArray(w) ? w.join(", ") : String(w);
}

function przygotujZmienne(dane) {
  if (stanZmiennych.baza === dane.baza && stanZmiennych.poczatek) return;
  const poczatek = {};
  for (const z of tablica(dane.zmienne)) poczatek[z.nazwa] = { domyslna: !z.jawna, tekst: tekstWartosciZmiennej(z.jawna ? z.wartosc : z.domyslna) };
  Object.assign(stanZmiennych, { baza: dane.baza, numer: stanZmiennych.numer + 1, poczatek, biezace: JSON.parse(JSON.stringify(poczatek)), podglad: null, trwa: false, blad: null });
}

function zmianaZmiennych() {
  Object.assign(stanZmiennych, { podglad: null, blad: null });
  odswiezWidok();
}

/* Wartość do wysłania: null = domyślna; liczba, lista (pozycje po przecinku; liczby, gdy domyślna jest listą liczb) albo tekst. Złą wartość odrzuci usługa przy podglądzie. */
function wartoscZmiennejDoWyslania(z, b) {
  if (b.domyslna) return null;
  const t = b.tekst.trim();
  if (z.typ === "wersja") return t === "" ? null : t;
  if (z.typ === "liczba") return t !== "" && Number.isFinite(Number(t)) ? Number(t) : t;
  if (z.typ === "lista") {
    const liczbowa = Array.isArray(z.domyslna) && z.domyslna.length && typeof z.domyslna[0] === "number";
    const pozycje = t === "" ? [] : t.split(",").map((x) => x.trim()).filter((x) => x !== "");
    return liczbowa ? pozycje.map((x) => (Number.isFinite(Number(x)) ? Number(x) : x)) : pozycje;
  }
  return t;
}

function zmienioneZmienne(dane) {
  const wynik = {};
  for (const z of tablica(dane.zmienne)) {
    const a = stanZmiennych.poczatek[z.nazwa];
    const b = stanZmiennych.biezace[z.nazwa];
    if (!a || !b) continue;
    if (a.domyslna !== b.domyslna || (!b.domyslna && a.tekst.trim() !== b.tekst.trim())) wynik[z.nazwa] = wartoscZmiennejDoWyslania(z, b);
  }
  return wynik;
}

async function podgladZmiennych(dane) {
  Object.assign(stanZmiennych, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "zmienne-danaco", baza: dane.baza, autor: stanZmiennych.autor, zmienne: zmienioneZmienne(dane) });
  stanZmiennych.trwa = false;
  if (odp.ok) {
    stanZmiennych.podglad = odp.dane;
    stanZmiennych.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanZmiennych.blad = odp;
  }
  odswiezWidok();
}

function poleWartosciZmiennej(z) {
  const b = stanZmiennych.biezace[z.nazwa];
  const id = "zmienna-" + z.nazwa;
  const typPola = z.typ === "liczba" ? "number" : "text";
  return h("div", { klasa: "config-zmienne-danaco-wartosc", klucz: "zmienne|wartosc|" + z.nazwa + "|" + stanZmiennych.numer },
    h("input", { type: typPola, id, "aria-label": "Wartość " + z.nazwa, step: z.typ === "liczba" ? "any" : null, disabled: b.domyslna && z.typ !== "wersja" ? true : null,
      placeholder: z.typ === "wersja" ? "bez zamrożenia" : z.typ === "lista" ? "pozycje po przecinku" : null, wartosc: b.tekst,
      oninput: (e) => { b.tekst = e.target.value; if (z.typ === "wersja") b.domyslna = e.target.value.trim() === ""; Object.assign(stanZmiennych, { podglad: null, blad: null }); } }),
    z.typ === "wersja" ? null : h("label", { klasa: "config-zmienne-danaco-domyslna" },
      h("input", { type: "checkbox", checked: b.domyslna ? true : null, onchange: (e) => {
        b.domyslna = e.target.checked;
        if (b.domyslna) b.tekst = tekstWartosciZmiennej(z.domyslna);
        zmianaZmiennych();
      } }), " domyślna"));
}

function wierszZmiennej(z) {
  return h("tr", { klucz: "zmienne|wiersz|" + z.nazwa },
    h("th", { scope: "row" }, h("code", null, z.nazwa), h("div", { klasa: "przyciszone k-maly" }, z.program + " · " + z.typ)),
    h("td", null, h("div", null, z.opis), z.skutek ? h("div", { klasa: "przyciszone k-maly" }, "Skutek: " + z.skutek) : null),
    h("td", null, h("code", null, tekstWartosciZmiennej(z.domyslna) || "brak")),
    h("td", null, poleWartosciZmiennej(z)));
}

function tabelaZmiennych(dane) {
  const f = stanZmiennych.filtr.trim().toLowerCase();
  const lista = tablica(dane.zmienne).filter((z) => !f || (z.nazwa + " " + z.program + " " + z.opis).toLowerCase().includes(f));
  return blok({ klucz: "config-zmienne-danaco-tabela", tytul: "Zmienne (" + lista.length + ")", klasaTytulu: "k-tytul-karty",
    podtytul: "Pole „domyślna” zostawia wartość wbudowaną w program. Typ wartości sprawdza usługa przy podglądzie." },
    h("div", { klasa: "pole config-zmienne-danaco-filtr" },
      h("label", { for: "zmienne-filtr" }, "Szukaj"),
      h("input", { type: "search", id: "zmienne-filtr", wartosc: stanZmiennych.filtr, oninput: (e) => { stanZmiennych.filtr = e.target.value; odswiezWidok(); } })),
    h("table", { klasa: "config-zmienne-danaco-tabela", klucz: "zmienne|tabelaZmiennych|" + stanZmiennych.numer },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Zmienna"), h("th", { scope: "col" }, "Opis i skutek"), h("th", { scope: "col" }, "Domyślna"), h("th", { scope: "col" }, "Wartość"))),
      h("tbody", null, lista.map(wierszZmiennej))));
}

function formularzZmiennych(dane, serwerZapisu) {
  przygotujZmienne(dane);
  const liczba = Object.keys(zmienioneZmienne(dane)).length;
  return [
    komunikat("info", "Programy Code CLI czytają te zmienne przy każdym uruchomieniu, a pośrednik kont modelu przy starcie. Po zapisie krok „Zastosuj zmienne” pobiera zmianę na każdym serwerze i w razie potrzeby uruchamia ponownie pośrednika.", null),
    tabelaZmiennych(dane),
    blok({ klucz: "config-zmienne-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      h("div", { klasa: "config-zmienne-danaco-przyciski", klucz: "zmienne|przyciski|" + stanZmiennych.numer },
        h("p", { klasa: "config-zmienne-danaco-zmiany", "aria-live": "polite" }, liczba ? "Zmienione zmienne: " + liczba + "." : "Nic nie zmieniono."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: liczba && !stanZmiennych.trwa ? null : true, opis: "Sprawdza typy wartości; niczego nie zapisuje.", onclick: () => podgladZmiennych(dane) },
          stanZmiennych.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wpisane zmiany.", onclick: () => { stanZmiennych.poczatek = null; zmianaZmiennych(); } }, "Odrzuć zmiany")),
      blokPodgladuZasobu(stanZmiennych, { serwerZapisu, klucz: "zmienne-danaco", tytul: "Podgląd zmiany zmiennych Danaco", poSukcesie: () => { stanZmiennych.poczatek = null; } })),
  ];
}

export function trescZmiennychDanaco(raport) {
  const wpis = wpisZasobu(SCIEZKA_ZMIENNYCH);
  pobierzZasob(SCIEZKA_ZMIENNYCH, false);
  if (!wpis.dane) return [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(SCIEZKA_ZMIENNYCH, true), "zmienne|blad") : ladowanie("Wczytuję zmienne Danaco…", "zmienne|ladowanie")];
  return formularzZmiennych(wpis.dane, raport.serwer_zapisu);
}
