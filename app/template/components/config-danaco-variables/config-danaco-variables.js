// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../common/config-resources-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { blok } from "../block/block.js";
import { dataTable } from "../data-table/data-table.js";
import { stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { blokPodgladuZasobu } from "../config-resource-preview/config-resource-preview.js";
import { komunikat } from "../message/message.js";

/* ---------- Okno „Zmienne Danaco”: zasady wydań (release-rules.json) i rejestr DANACO_CODE_CLI_* / DANACO_CODE_SESSIONS_*, pogrupowane po zakładkach;
   każda zmienna z nazwą, opisem, skutkiem, wykonaniem i wartością domyślną. Po zapisie zmiana stosuje się sama na obu serwerach (apply-variables). ---------- */
const SCIEZKA_ZMIENNYCH = "/api/danaco-config/zmienne-danaco";
const stanZmiennych = { baza: null, numer: 0, poczatek: null, biezace: null, autor: "danaco_official", podglad: null, trwa: false, blad: null, wygasaO: 0, filtr: "" };
const OPISY_STANU = { ok: "zastosowano", blad: "NIE zastosowano", pominiety: "pominięto" };

function tekstWartosciZmiennej(w) {
  if (w === null || w === undefined) return "";
  if (typeof w === "boolean") return w ? "true" : "false";
  return Array.isArray(w) ? w.join(", ") : String(w);
}

function pokazWartoscZmiennej(z, w) {
  if (z.typ === "przelacznik" && typeof w === "boolean") return w ? "włączony" : "wyłączony";
  return tekstWartosciZmiennej(w) || "brak";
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

/* Wartość do wysłania: null = domyślna; przełącznik (true/false), liczba, lista (pozycje po przecinku; liczby, gdy domyślna jest listą liczb) albo tekst.
   Złą wartość (typ, zakres, wartość spoza listy, kalendarz) odrzuci usługa przy podglądzie. */
function wartoscZmiennejDoWyslania(z, b) {
  if (b.domyslna) return null;
  const t = b.tekst.trim();
  if (z.typ === "wersja") return t === "" ? null : t;
  if (z.typ === "przelacznik") return t === "true";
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

function zmienPole(b, wartosc) {
  b.tekst = wartosc;
  Object.assign(stanZmiennych, { podglad: null, blad: null });
}

/* Pole wartości według typu: przełącznik (pole wyboru), wybór z listy dozwolonych (`wartosci`), liczba z zakresem (`zakres`), tekst albo lista. */
function poleWejscia(z, b, id) {
  const zablokowane = b.domyslna && z.typ !== "wersja" ? true : null;
  if (z.typ === "przelacznik") {
    return h("label", { klasa: "config-danaco-variables-przelacznik" },
      h("input", { type: "checkbox", id, checked: b.tekst === "true" ? true : null, disabled: zablokowane, "aria-label": "Włączona: " + z.nazwa,
        onchange: (e) => { zmienPole(b, e.target.checked ? "true" : "false"); odswiezWidok(); } }),
      b.tekst === "true" ? " włączony" : " wyłączony");
  }
  if (Array.isArray(z.wartosci) && z.wartosci.length) {
    return h("select", { id, disabled: zablokowane, "aria-label": "Wartość " + z.nazwa, onchange: (e) => { zmienPole(b, e.target.value); odswiezWidok(); } },
      z.wartosci.map((w) => h("option", { value: String(w), selected: String(w) === b.tekst ? true : null }, String(w))));
  }
  const zakres = Array.isArray(z.zakres) && z.zakres.length === 2 ? z.zakres : null;
  return h("input", { type: z.typ === "liczba" ? "number" : "text", id, "aria-label": "Wartość " + z.nazwa, step: z.typ === "liczba" ? "any" : null,
    min: zakres ? String(zakres[0]) : null, max: zakres ? String(zakres[1]) : null, disabled: zablokowane,
    placeholder: z.typ === "wersja" ? "bez zamrożenia" : z.typ === "lista" ? "pozycje po przecinku" : z.sprawdzenie ? "np. *-*-* 03:30:00 UTC" : null, wartosc: b.tekst,
    oninput: (e) => { zmienPole(b, e.target.value); if (z.typ === "wersja") b.domyslna = e.target.value.trim() === ""; } });
}

function poleWartosciZmiennej(z) {
  const b = stanZmiennych.biezace[z.nazwa];
  const zakres = Array.isArray(z.zakres) && z.zakres.length === 2 ? z.zakres : null;
  return h("div", { klasa: "config-danaco-variables-wartosc", klucz: "zmienne|wartosc|" + z.nazwa + "|" + stanZmiennych.numer },
    poleWejscia(z, b, "zmienna-" + z.nazwa),
    z.typ === "wersja" ? null : h("label", { klasa: "config-danaco-variables-domyslna" },
      h("input", { type: "checkbox", checked: b.domyslna ? true : null, onchange: (e) => {
        b.domyslna = e.target.checked;
        if (b.domyslna) b.tekst = tekstWartosciZmiennej(z.domyslna);
        zmianaZmiennych();
      } }), " domyślna"),
    zakres ? h("span", { klasa: "przyciszone k-maly" }, "od " + zakres[0] + " do " + zakres[1]) : null);
}

function opisWykonania(z) {
  if (z.wykonanie === "apply") return "Wykonanie: od razu po zapisie, danaco-code-cli apply-variables na obu serwerach";
  if (z.restart) return "Wykonanie: ponowne uruchomienie " + z.restart + " na obu serwerach po zapisie";
  return "Wykonanie: program czyta wartość przy każdym uruchomieniu";
}

function tabelaZakladki(zakladka, lista) {
  return blok({ klucz: "config-zmienne-danaco-zakladka|" + zakladka, tytul: zakladka + " (" + lista.length + ")", klasaTytulu: "k-tytul-karty" },
    dataTable({
      key: "zmienne-" + zakladka + "-" + stanZmiennych.numer, label: "Zmienne: " + zakladka, rowLabel: (z) => z.nazwa, rows: lista.map((z) => Object.assign({}, z, { id: z.nazwa })),
      columns: [
        { id: "zmienna", label: "Zmienna", priority: 1, main: true, render: (z) => [h("code", null, z.nazwa), h("div", { klasa: "przyciszone k-maly" }, z.program + " · " + z.typ)] },
        { id: "opis", label: "Opis, skutek i wykonanie", priority: 2, render: (z) => [h("div", null, z.opis), z.skutek ? h("div", { klasa: "przyciszone k-maly" }, "Skutek: " + z.skutek) : null,
          h("div", { klasa: "przyciszone k-maly" }, opisWykonania(z))] },
        { id: "domyslna", label: "Domyślna", priority: 3, render: (z) => h("code", null, pokazWartoscZmiennej(z, z.domyslna)) },
        { id: "wartosc", label: "Wartość", priority: 1, render: poleWartosciZmiennej },
      ],
    }));
}

function tabeleZmiennych(dane) {
  const f = stanZmiennych.filtr.trim().toLowerCase();
  const lista = tablica(dane.zmienne).filter((z) => !f || (z.nazwa + " " + z.program + " " + z.opis + " " + (z.zakladka || "")).toLowerCase().includes(f));
  const kolejnosc = tablica(dane.zakladki);
  const grupy = new Map();
  for (const z of lista) {
    const t = z.zakladka || "Code CLI / Inne";
    if (!grupy.has(t)) grupy.set(t, []);
    grupy.get(t).push(z);
  }
  const zakladki = [...grupy.keys()].sort((a, b) => (kolejnosc.indexOf(a) + 1 || 999) - (kolejnosc.indexOf(b) + 1 || 999) || a.localeCompare(b));
  return [
    blok({ klucz: "config-zmienne-danaco-filtr", tytul: "Zmienne (" + lista.length + ")", klasaTytulu: "k-tytul-karty",
      podtytul: "Pole „domyślna” zostawia wartość wbudowaną w program. Typ, zakres i wartości dozwolone sprawdza usługa przy podglądzie." },
      h("div", { klasa: "field config-danaco-variables-filtr" },
        h("label", { for: "zmienne-filtr" }, "Szukaj"),
        h("input", { type: "search", id: "zmienne-filtr", wartosc: stanZmiennych.filtr, oninput: (e) => { stanZmiennych.filtr = e.target.value; odswiezWidok(); } }))),
    ...zakladki.map((t) => tabelaZakladki(t, grupy.get(t))),
  ];
}

/* Ostatnie zastosowanie: wynik apply-variables tego serwera i wyniki kroku panelu na serwerach (błąd ma też alarm). */
function blokZastosowania(dane) {
  const z = dane.zastosowanie;
  if (!z || (!z.code_cli && !tablica(z.panel).length)) return null;
  const wiersze = tablica(z.panel).map((w) => h("li", { klucz: "zastosowanie|" + w.serwer, klasa: w.stan === "blad" ? "config-danaco-variables-blad" : null },
    h("strong", null, w.serwer + ": " + (OPISY_STANU[w.stan] || w.stan)), " (" + (w.czas || "?") + ") — " + (w.komunikat || "")));
  if (z.code_cli) {
    const bledy = tablica(z.code_cli.bledy);
    wiersze.push(h("li", { klucz: "zastosowanie|code-cli", klasa: z.code_cli.wynik === "blad" ? "config-danaco-variables-blad" : null },
      h("strong", null, "apply-variables na " + z.serwer + ": " + (z.code_cli.wynik === "blad" ? "błąd" : "zgodne")),
      " (" + (z.code_cli.zastosowano || "?") + ", commit " + String(z.code_cli.commit || "?").slice(0, 9) + ")" + (bledy.length ? " — " + bledy.join("; ") : "")));
  }
  return blok({ klucz: "config-zmienne-danaco-zastosowanie", tytul: "Ostatnie zastosowanie", klasaTytulu: "k-tytul-karty" }, h("ul", { klasa: "help-proste" }, wiersze));
}

function formularzZmiennych(dane, serwerZapisu) {
  przygotujZmienne(dane);
  const liczba = Object.keys(zmienioneZmienne(dane)).length;
  return [
    komunikat("info", "Po zapisie zmiana stosuje się sama, od razu na obu serwerach: serwer pobiera ją i uruchamia danaco-code-cli apply-variables (jednostki, harmonogram, ponowne uruchomienia z pola „wykonanie”). Wynik każdego serwera pokaże okno zapisu, a błąd — alarm.", null),
    blokZastosowania(dane),
    ...tabeleZmiennych(dane),
    blok({ klucz: "config-zmienne-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      h("div", { klasa: "config-danaco-variables-przyciski", klucz: "zmienne|przyciski|" + stanZmiennych.numer },
        h("p", { klasa: "config-danaco-variables-zmiany", "aria-live": "polite" }, liczba ? "Zmienione zmienne: " + liczba + "." : "Nic nie zmieniono."),
        h("button", { type: "button", klasa: "button window-przycisk", disabled: liczba && !stanZmiennych.trwa ? null : true, opis: "Sprawdza typy, zakresy i wartości; niczego nie zapisuje.", onclick: () => podgladZmiennych(dane) },
          stanZmiennych.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
        h("button", { type: "button", klasa: "button window-przycisk button-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wpisane zmiany.", onclick: () => { stanZmiennych.poczatek = null; zmianaZmiennych(); } }, "Odrzuć zmiany")),
      blokPodgladuZasobu(stanZmiennych, { serwerZapisu, klucz: "zmienne-danaco", tytul: "Podgląd zmiany zmiennych Danaco", poSukcesie: () => { stanZmiennych.poczatek = null; } })),
  ].filter(Boolean);
}

export function trescZmiennychDanaco(raport) {
  const wpis = wpisZasobu(SCIEZKA_ZMIENNYCH);
  pobierzZasob(SCIEZKA_ZMIENNYCH, false);
  if (!wpis.dane) return [stanOdczytu(wpis, () => pobierzZasob(SCIEZKA_ZMIENNYCH, true), "zmienne Danaco", "zmienne")];
  return formularzZmiennych(wpis.dane, raport.serwer_zapisu);
}
