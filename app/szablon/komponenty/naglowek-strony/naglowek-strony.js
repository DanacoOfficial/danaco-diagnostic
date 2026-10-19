import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { zapiszMiejsce } from "../../wspolne/historia-przegladarki.js";

/* ---------- Pasmo nagłówka strony: okruszki, powrót, nadtytuł, tytuł z plakietką, wstęp, działania pasma i karta „W skrócie” ---------- */
function okruszki(lista) {
  if (!lista || !lista.length) return null;
  return h("nav", { klasa: "naglowek-strony-okruszki", etykieta: "Ścieżka", klucz: "okruszki" },
    h("ol", null, lista.map((o, i) => h("li", { klucz: "okruszek|" + i },
      i === lista.length - 1 ? h("span", { "aria-current": "page" }, o.tekst) : h("a", { href: o.adres }, o.tekst)))));
}

export function kartaSkrotu(wiersze, tytul) {
  const pozycje = wiersze.filter((w) => w && w[1] !== null && w[1] !== undefined && w[1] !== "");
  if (!pozycje.length) return null;
  return h("aside", { klasa: "naglowek-strony-skrot", etykieta: tytul || "W skrócie", klucz: "skrot" },
    h("p", { klasa: "k-etykieta naglowek-strony-skrot-tytul" }, tytul || "W skrócie"),
    h("dl", null, pozycje.map((w) => h("div", { klucz: "skrot|" + w[0], opis: w[2] || null }, h("dt", null, w[0]), h("dd", null, w[1])))));
}

/* Pola widoku `nadtytul`, `wstep`, `tytulDlugi`; dawne nazwy `kicker`, `lead`, `h1Dlugi` są czytane do fali 3 (komponenty innych pakietów). */
function poleWidoku(w, nazwa, dawna) {
  return w[nazwa] !== undefined ? w[nazwa] : w[dawna];
}

export function naglowekStrony(w) {
  const nadtytul = poleWidoku(w, "nadtytul", "kicker");
  const wstep = poleWidoku(w, "wstep", "lead");
  const tytulKlasa = ["k-tytul-strony", poleWidoku(w, "tytulDlugi", "h1Dlugi") && "dlugi"];
  const lewa = h("div", { klasa: "naglowek-strony-lewa", klucz: "pasmo|lewa" },
    w.wroc ? h("a", {
      klasa: "naglowek-strony-wroc", href: w.wroc.adres, klucz: "wroc",
      onclick: (e) => { if (app.nr > 0 && w.wroc.wstecz) { e.preventDefault(); zapiszMiejsce(); history.back(); } },
    }, ikona("strzalka-wstecz"), w.wroc.tekst) : null,
    okruszki(w.okruszki),
    // `k-kicker` to dawna nazwa klasy: scenariusze przeglądarkowe jeszcze jej szukają, więc zostaje obok `k-nadtytul` do fali 3.
    nadtytul ? h("p", { klasa: "k-nadtytul k-kicker", klucz: "nadtytul" }, nadtytul) : null,
    h("div", { klasa: "naglowek-strony-tytul-wiersz", klucz: "tytul-wiersz" },
      h("h1", { id: "tytul-widoku", klasa: tytulKlasa, tabindex: "-1", opis: w.opisTytulu || null }, w.h1),
      w.plakietka || null),
    wstep ? h("p", { klasa: "k-wstep naglowek-strony-wstep", klucz: "wstep" }, wstep) : null,
    w.akcjePasma && w.akcjePasma.length ? h("div", { klasa: "naglowek-strony-akcje-pasma", klucz: "akcje-pasma" }, w.akcjePasma) : null);
  return h("div", { klasa: ["naglowek-strony", w.znakWodny && "naglowek-strony-ze-znakiem"], klucz: "pasmo" },
    h("div", { klasa: ["opakowanie", "naglowek-strony-wnetrze", w.skrot && "naglowek-strony-z-karta"], klucz: "pasmo|wnetrze" }, lewa, w.skrot || null));
}
