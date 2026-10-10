import { h } from "../../wspolne/drzewo-dom.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";

export function blok(o, ...tresc) {
  const idNaglowka = o.klucz ? "blok-" + o.klucz.replace(/[^a-z0-9-]/gi, "-") : null;
  return h("section", { klasa: "blok", klucz: "blok|" + o.klucz, "aria-labelledby": o.tytul ? idNaglowka : null },
    o.tytul || o.kicker || o.link || o.akcja ? h("div", { klasa: "blok-naglowek" },
      h("div", null,
        o.kicker ? h("p", { klasa: "k-kicker" }, o.kicker) : null,
        o.tytul ? h(o.poziom || "h2", { klasa: o.klasaTytulu || "k-h2", id: idNaglowka, opis: o.opis || null }, o.tytul) : null,
        o.podtytul ? h("p", { klasa: "blok-opis" }, o.podtytul) : null),
      o.link ? linkStrzalka(o.link.tekst, o.link.adres) : (o.akcja || null)) : null,
    tresc);
}
