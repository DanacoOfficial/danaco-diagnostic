import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { adresKonfiguracji, adresPulpitu, adresSerwera } from "../../wspolne/trasy.js";
import { nazwaPliku, opisRodzajuZmiany, podsumujStan } from "../../wspolne/konfiguracja-model.js";
import { odczytKonfiguracji, polaczonyZRepozytorium, ponowOdczyt, uniewaznijKonfiguracje } from "../../wspolne/konfiguracja-dane.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { faktySzczegolow } from "../szczegoly/szczegoly.js";
import { drzewoPlikow } from "../konfiguracja-drzewo/konfiguracja-drzewo.js";
import { panelPliku } from "../konfiguracja-plik/konfiguracja-plik.js";
import { historiaRepozytorium } from "../konfiguracja-historia/konfiguracja-historia.js";
import { widokWdrozen } from "../konfiguracja-wdrozenie/konfiguracja-wdrozenie.js";

const WIEK_STANU_MS = 30000;

function okruszkiKonfiguracji(t) {
  const lista = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: t.serwer, adres: adresSerwera(t.serwer) }];
  if (!t.sciezka) return lista.concat({ tekst: "Pliki konfiguracji serwera" });
  return lista.concat({ tekst: "Pliki konfiguracji serwera", adres: adresKonfiguracji(t.serwer) }, { tekst: nazwaPliku(t.sciezka) });
}

function naglowek(t) {
  return {
    // „Pliki konfiguracji serwera” to repozytorium git `/<serwer>/danaco-config`; to nie jest konfiguracja miejsc Code CLI (zakładka Danaco Config).
    tytul: "Pliki konfiguracji serwera", okruszki: okruszkiKonfiguracji(t), kicker: "Serwer " + t.serwer + " · repozytorium /" + t.serwer + "/danaco-config", h1: "Pliki konfiguracji serwera",
    lead: "Pliki konfiguracji i dokumentacji serwera " + t.serwer + " w repozytorium /" + t.serwer + "/danaco-config, z historią zmian. Zmiany widać na czerwono i zielono, a zapis zatwierdza się w historii z opisem.",
    akcjePasma: [h("button", {
      type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "konfiguracja|odswiez", etykieta: "Odśwież pliki konfiguracji", opis: "Wczytuje od nowa stan repozytorium plików konfiguracji, listę plików i historię. Niczego nie zmienia na serwerze.",
      onclick: () => uniewaznijKonfiguracje(t.serwer),
    }, ikona("odswiez"))],
  };
}

function statystykiStanu(stan, serwer) {
  const glowa = stan.glowa || {};
  const repozytorium = "/" + serwer + "/danaco-config";
  return [
    { etykieta: "Gałąź", wartosc: stan.galaz || "żadna", slowna: true, opis: "Gałąź repozytorium, na której zapisywane są zmiany. Gdy repozytorium nie stoi na żadnej gałęzi, zapis jest zablokowany." },
    { etykieta: "Niezatwierdzone", wartosc: liczba(stan.liczba_zmian, 0), opis: "Pliki zmienione w katalogu roboczym, które nie trafiły jeszcze do historii." },
    { etykieta: "Do wysłania do GitHuba", wartosc: Number.isFinite(stan.przed_origin) ? liczba(stan.przed_origin, 0) : null, opis: "Zatwierdzenia z repozytorium " + repozytorium + ", których nie ma jeszcze w repozytorium na GitHubie (według ostatniego pobrania)." },
    { etykieta: "Do pobrania z GitHuba", wartosc: Number.isFinite(stan.za_origin) ? liczba(stan.za_origin, 0) : null, opis: "Zatwierdzenia w repozytorium na GitHubie, których serwer jeszcze nie pobrał do " + repozytorium + " (według ostatniego pobrania)." },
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
  return blok({ klucz: "konfiguracja-niezatwierdzone", tytul: "Niezatwierdzone zmiany", klasaTytulu: "k-tytul-karty", podtytul: zmiany.length ? "Pliki zmienione poza historią zmian. Wejdź w plik, żeby zobaczyć różnice." : null },
    zmiany.length ? h("ul", { klasa: "repozytorium-konfiguracji-zmiany", klucz: "konfiguracja|zmiany" }, zmiany.map((z) => {
      const o = opisRodzajuZmiany(z.rodzaj);
      return h("li", { klucz: "konfiguracja|zmiana|" + z.sciezka }, plakietka(o.poziom, o.tekst, z.w_indeksie ? "Zmiana jest już przygotowana do zatwierdzenia." : null),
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
  const baza = naglowek(t);
  if (!polaczonyZRepozytorium()) return Object.assign(baza, { tresc: [komunikat("info", "Repozytorium konfiguracji jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const w = odczytKonfiguracji(t.serwer, "stan", {}, { maxWiekMs: WIEK_STANU_MS });
  if (!w.dane) return Object.assign(baza, { tresc: [w.blad ? bladPobierania(w.blad, () => ponowOdczyt(t.serwer, "stan", {}), "konfiguracja|blad") : ladowanie("Wczytuję stan repozytorium…", "konfiguracja|ladowanie")] });
  const stan = w.dane;
  return Object.assign(baza, {
    statystyki: statystykiStanu(stan, t.serwer),
    tresc: [
      uwagiStanu(stan),
      h("div", { klasa: "repozytorium-konfiguracji-uklad", klucz: "konfiguracja|uklad" },
        drzewoPlikow(t.serwer, t.sciezka, stan.zmiany),
        h("div", { klasa: "repozytorium-konfiguracji-panel", klucz: "konfiguracja|panel" }, t.sciezka ? panelPliku(t) : panelStartowy(t, stan))),
    ],
  });
}
