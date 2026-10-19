import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { kontekstPublikacji } from "../../wspolne/config-akcje.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Wysyłanie zmian do GitHuba i na inny serwer Danaco: czy publikacja jest włączona, czy kopie konfiguracji są zgodne z repozytorium na GitHubie i co blokuje wysłanie ---------- */
const SCIEZKA_PUBLIKACJI = "/api/danaco-config/publikacja";

function liczbaPublikacji(n) {
  return n === null || n === undefined ? "brak danych" : String(n);
}

function karta(serwer, s) {
  return h("li", { klasa: "config-publikacja-serwer", klucz: "publikacja|serwer|" + serwer },
    h("div", { klasa: "config-publikacja-naglowek" }, h("strong", null, serwer), s.gotowa ? plakietka("ok", "gotowy do wysyłania", null) : plakietka("uwaga", "wysyłanie zablokowane", null),
      s.ten_serwer_zapisuje ? plakietka("info", "tu zapisuje panel", "Zapis, cofnięcie i wysłanie zmian działają na tym serwerze.", null) : null),
    h("dl", { klasa: "config-publikacja-fakty" },
      h("dt", null, "Publikacja w ustawieniach"), h("dd", null, s.wlaczona ? "włączona" : "wyłączona"),
      h("dt", null, "Poświadczenia do wysyłania"), h("dd", null, s.poswiadczenia ? "skonfigurowane" : "brak"),
      h("dt", null, "Gałąź zdalna"), h("dd", null, s.zdalne + "/" + s.galaz),
      h("dt", null, "Zatwierdzenia przed GitHubem (jeszcze niewysłane)"), h("dd", null, liczbaPublikacji(s.przed)),
      h("dt", null, "Zatwierdzenia na GitHubie, których tu jeszcze nie ma"), h("dd", null, liczbaPublikacji(s.za)),
      h("dt", null, "Niewysłane zatwierdzenia spoza panelu"), h("dd", null, String(s.cudze_niewyslane))),
    tablica(s.powody).length ? h("ul", { klasa: "config-publikacja-powody" }, s.powody.map((p, i) => h("li", { klucz: "publikacja|powod|" + serwer + "|" + i }, p))) : null,
    s.ten_serwer_zapisuje ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: s.gotowa ? null : true, klucz: "publikacja|wyslij|" + serwer,
      opis: "Otwiera okno potwierdzenia wysłania zatwierdzonych zmian konfiguracji do GitHuba.", onclick: () => otworzOknoAkcji(kontekstPublikacji(serwer)) }, "Wyślij zmiany do GitHuba…") : null);
}

export function trescPublikacji() {
  const wpis = wpisZasobu(SCIEZKA_PUBLIKACJI);
  pobierzZasob(SCIEZKA_PUBLIKACJI, false);
  if (!wpis.dane) return [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(SCIEZKA_PUBLIKACJI, true), "publikacja|blad") : ladowanie("Sprawdzam stan wysyłania zmian na serwerach Danaco…", "publikacja|ladowanie")];
  const serwery = Object.entries(wpis.dane.serwery || {});
  const niedostepne = Object.entries(wpis.dane.niedostepne || {});
  return [blok({ klucz: "config-publikacja", tytul: "Wysyłanie zmian na inny serwer Danaco", klasaTytulu: "k-tytul-karty",
    podtytul: "Zmiana zapisana w panelu trafia na inny serwer Danaco w dwóch krokach: wysłanie do GitHuba z serwera zapisu i pobranie na tym innym serwerze (przycisk „Wdróż” po zapisie)." },
    niedostepne.map(([s, p]) => komunikat("uwaga", "Serwer " + s + " nie przekazał stanu: " + p, null)),
    h("ul", { klasa: "config-publikacja-lista", klucz: "publikacja|lista" }, serwery.map(([serwer, s]) => karta(serwer, s))))];
}
