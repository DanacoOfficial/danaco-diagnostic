import { h } from "../../wspolne/drzewo-dom.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";

export function blok(o, ...tresc) {
  // Nadtytuł bloku; `kicker` to dawna nazwa pola czytana do fali 3 (komponenty innych pakietów).
  const nadtytul = o.nadtytul !== undefined ? o.nadtytul : o.kicker;
  const idNaglowka = o.klucz ? "blok-" + o.klucz.replace(/[^a-z0-9-]/gi, "-") : null;
  return h("section", { klasa: "blok", klucz: "blok|" + o.klucz, "aria-labelledby": o.tytul ? idNaglowka : null },
    o.tytul || nadtytul || o.link || o.akcja ? h("div", { klasa: "blok-naglowek" },
      h("div", null,
        nadtytul ? h("p", { klasa: "k-kicker" }, nadtytul) : null,
        o.tytul ? h(o.poziom || "h2", { klasa: o.klasaTytulu || "k-h2", id: idNaglowka, opis: o.opis || null }, o.tytul) : null,
        o.podtytul ? h("p", { klasa: "blok-opis" }, o.podtytul) : null),
      o.link ? linkStrzalka(o.link.tekst, o.link.adres) : (o.akcja || null)) : null,
    tresc);
}
