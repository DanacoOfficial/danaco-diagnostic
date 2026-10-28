import { h } from "../../common/dom-tree.js";
import { ilosc, liczba, tablica } from "../../common/formatting.js";
import { adresKonfiguracji } from "../../common/routes.js";
import { opisRodzajuZmiany, podsumujStan } from "../../common/configuration-model.js";
import { odczytKonfiguracji, polaczonyZRepozytorium, ponowOdczyt, uniewaznijKonfiguracje } from "../../common/configuration-data.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../common/elements-config.js";
import { blok } from "../block/block.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { faktySzczegolow } from "../details/details.js";
import { drzewoPlikow } from "../configuration-tree/configuration-tree.js";
import { panelPliku } from "../configuration-file/configuration-file.js";
import { historiaRepozytorium } from "../configuration-history/configuration-history.js";
import { widokWdrozen } from "../configuration-deployment/configuration-deployment.js";

const WIEK_STANU_MS = 30000;

/* Okruszki i ⟳ daje szkielet strony (⟳ wczytuje od nowa stan repozytorium, listę plików i historię; niczego nie zmienia na serwerze). */
function naglowek(t, wpis) {
  return {
    tytul: "Repozytorium konfiguracji", kicker: "Serwer " + t.serwer + " · /" + t.serwer + "/danaco-config", h1: "Repozytorium konfiguracji",
    lead: "Pliki konfiguracji i dokumentacji serwera z historią gita. Zmiany widać na czerwono i zielono, a zapis zatwierdza się w historii z opisem.",
    refresh: () => uniewaznijKonfiguracje(t.serwer), freshness: { at: wpis && wpis.pobrano ? wpis.pobrano : null, source: "manual", connected: polaczonyZRepozytorium() },
  };
}

function statystykiStanu(stan) {
  const glowa = stan.glowa || {};
  return [
    { etykieta: "Gałąź", wartosc: stan.galaz || "odłączona", slowna: true, opis: "Gałąź repozytorium, na której zapisywane są zmiany. Odłączona głowa blokuje zapis." },
    { etykieta: "Niezatwierdzone", wartosc: liczba(stan.liczba_zmian, 0), opis: "Pliki zmienione w katalogu roboczym, które nie trafiły jeszcze do historii." },
    { etykieta: "Do wypchnięcia", wartosc: Number.isFinite(stan.przed_origin) ? liczba(stan.przed_origin, 0) : null, opis: "Zatwierdzenia, których nie ma jeszcze w repozytorium zdalnym (według lokalnego odwołania)." },
    { etykieta: "Do pobrania", wartosc: Number.isFinite(stan.za_origin) ? liczba(stan.za_origin, 0) : null, opis: "Zatwierdzenia z repozytorium zdalnego, których serwer jeszcze nie pobrał (według lokalnego odwołania)." },
    { etykieta: "Ostatnie zatwierdzenie", wartosc: glowa.rewizja ? String(glowa.rewizja).slice(0, 7) : null, slowna: true, kontekst: glowa.temat || null, opis: "Skrót i temat ostatniego zatwierdzenia na gałęzi." },
  ];
}

function uwagiStanu(stan) {
  const uwagi = podsumujStan(stan);
  if (!uwagi.length) return null;
  return h("div", { klasa: "komunikaty", klucz: "konfiguracja|uwagi" }, uwagi.map((u) => komunikat(u.poziom === "krytyczne" ? "krytyczne" : (u.poziom === "info" ? "info" : "uwaga"), u.tekst, null)));
}

function blokStanu(stan) {
  const glowa = stan.glowa || {};
  const autor = stan.autor || {};
  return blok({ klucz: "konfiguracja-stan", tytul: "Stan repozytorium", klasaTytulu: "k-tytul-karty" },
    faktySzczegolow([
      ["Katalog", stan.korzen, null, "mono"], ["Gałąź", stan.galaz], ["Ostatnie zatwierdzenie", glowa.rewizja ? String(glowa.rewizja).slice(0, 7) + ": " + glowa.temat : null],
      ["Autor ostatniego zatwierdzenia", glowa.autor ? glowa.autor + (glowa.email ? " <" + glowa.email + ">" : "") : null], ["Czas", czasZWiekiem(glowa.czas)],
      ["Autor Twoich zapisów", autor.nazwa ? autor.nazwa + (autor.email ? " <" + autor.email + ">" : "") : null],
    ]));
}

function blokNiezatwierdzonych(serwer, stan) {
  const zmiany = tablica(stan.zmiany);
  return blok({ klucz: "konfiguracja-niezatwierdzone", tytul: "Niezatwierdzone zmiany", klasaTytulu: "k-tytul-karty", podtytul: zmiany.length ? "Pliki zmienione poza historią gita. Wejdź w plik, żeby zobaczyć różnice." : null },
    zmiany.length ? h("ul", { klasa: "configuration-repository-zmiany", klucz: "konfiguracja|zmiany" }, zmiany.map((z) => {
      const o = opisRodzajuZmiany(z.rodzaj);
      return h("li", { klucz: "konfiguracja|zmiana|" + z.sciezka }, plakietka(o.poziom, o.tekst, z.w_indeksie ? "Zmiana jest już w indeksie gita." : null),
        h("a", { klasa: "mono", href: adresKonfiguracji(serwer, z.sciezka, z.rodzaj === "usuniety" ? null : { karta: "roznice" }) }, z.sciezka));
    }).concat(stan.zmiany_obcieto ? [h("li", { klasa: "k-maly", klucz: "konfiguracja|zmiany-obciete" }, "Lista obcięta; pozostałe " + ilosc(stan.liczba_zmian - zmiany.length, "plik", "pliki", "plików") + " pokaże wyszukiwanie w drzewie.")] : []))
      : komunikat("info", "Katalog roboczy jest czysty: wszystko jest zatwierdzone.", null));
}

function panelStartowy(t, stan) {
  return [
    blokStanu(stan), blokNiezatwierdzonych(t.serwer, stan),
    blok({ klucz: "konfiguracja-historia-repozytorium", tytul: "Ostatnie zatwierdzenia", klasaTytulu: "k-tytul-karty" }, historiaRepozytorium(t.serwer)),
    widokWdrozen(t.serwer, stan),
  ];
}

export function widokKonfiguracji(t) {
  if (!polaczonyZRepozytorium()) return Object.assign(naglowek(t, null), { tresc: [komunikat("info", "Repozytorium konfiguracji jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const w = odczytKonfiguracji(t.serwer, "stan", {}, { maxWiekMs: WIEK_STANU_MS });
  const baza = naglowek(t, w);
  if (!w.dane) return Object.assign(baza, { tresc: [w.blad ? bladPobierania(w.blad, () => ponowOdczyt(t.serwer, "stan", {}), "konfiguracja|blad") : ladowanie("Wczytuję stan repozytorium…", "konfiguracja|ladowanie")] });
  const stan = w.dane;
  return Object.assign(baza, {
    statystyki: statystykiStanu(stan),
    tresc: [
      uwagiStanu(stan),
      h("div", { klasa: "configuration-repository-uklad", klucz: "konfiguracja|uklad" },
        drzewoPlikow(t.serwer, t.sciezka, stan.zmiany),
        h("div", { klasa: "configuration-repository-panel", klucz: "konfiguracja|panel" }, t.sciezka ? panelPliku(t) : panelStartowy(t, stan))),
    ],
  });
}
