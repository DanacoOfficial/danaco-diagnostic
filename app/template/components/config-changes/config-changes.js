import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { dataGodzina, ilosc, tablica, wiekOd } from "../../common/formatting.js";
import { adresMiejscaConfig } from "../../common/routes.js";
import { opisAutora } from "../../common/config-model.js";
import { rozbierzRozniceZunifikowane } from "../../common/differences-model.js";
import { historiaConfig, pobierzDalejHistorii, pobierzHistorie, pobierzZmiane, zmianaConfig } from "../../common/config-data.js";
import { kontekstCofniecia, kontekstPublikacji } from "../../common/config-actions.js";
import { bladPobierania, ladowanie } from "../../common/elements-config.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { blok } from "../block/block.js";
import { pustyKomunikat } from "../message/message.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { plakietka } from "../badge/badge.js";
import { przyciskAkcji } from "../button/button.js";
import { widokRoznic } from "../differences/differences.js";

const rozwiniete = new Set();

function przelaczRozniceZmiany(commit) {
  if (rozwiniete.has(commit)) rozwiniete.delete(commit);
  else rozwiniete.add(commit);
  odswiezWidok();
}

function roznicaZmiany(zmiana) {
  const w = zmianaConfig(zmiana.commit);
  if (!w.dane && !w.blad) {
    pobierzZmiane(zmiana.commit);
    return ladowanie("Wczytuję różnice…", "zmiana|ladowanie|" + zmiana.commit);
  }
  if (w.blad && !w.dane) return bladPobierania(w.blad, null, "zmiana|blad|" + zmiana.commit);
  const pliki = rozbierzRozniceZunifikowane(w.dane.roznice);
  if (!pliki.length) return pustyKomunikat("Zatwierdzenie nie ma różnic tekstowych do pokazania.", "info");
  return h("div", { klucz: "zmiana|roznice|" + zmiana.commit },
    pliki.map((p) => h("div", { klucz: "zmiana|plik|" + zmiana.commit + "|" + p.plik },
      h("p", { klasa: "mono config-changes-plik" }, p.plik), widokRoznic({ klucz: "zmiana-" + zmiana.commit + "-" + p.plik, etykieta: "Różnice w pliku " + p.plik, wiersze: p.wiersze }))),
    w.dane.przyciete ? h("p", { klasa: "k-maly" }, "Różnice przycięto do 64 KB.") : null);
}

function przyciskCofniecia(zmiana, serwerZapisu) {
  if (zmiana.cofniete) return plakietka("neutralna", "Cofnięta", "Ta zmiana została już cofnięta.", "cofnieta|" + zmiana.commit);
  if (zmiana.cofnieto_commit) return plakietka("neutralna", "Cofnięcie", "Ta zmiana sama cofa zmianę " + zmiana.cofnieto_commit.slice(0, 7) + ".", "cofniecie|" + zmiana.commit);
  return przyciskAkcji({
    klucz: "zmiana|cofnij|" + zmiana.commit, tekst: "Cofnij", dostepna: zmiana.mozna_cofnac === true && !!serwerZapisu, maly: true, powodBlokady: zmiana.powod_blokady || "Brak serwera zapisu konfiguracji.",
    opis: "Cofa tę zmianę i sprawdza konfigurację próbnym uruchomieniem Code CLI. Wymaga potwierdzenia w oknie.", dziala: () => otworzOknoAkcji(kontekstCofniecia(serwerZapisu, zmiana)),
  });
}

function pozycjaZmiany(zmiana, serwerZapisu) {
  const autor = opisAutora(zmiana.autor);
  const otwarta = rozwiniete.has(zmiana.commit);
  const idRoznic = "config-zmiana-" + zmiana.commit;
  return h("li", { klasa: "config-changes-pozycja", klucz: "zmiana|" + zmiana.commit },
    h("div", { klasa: "config-changes-glowa" },
      h("span", { klasa: "mono config-changes-skrot" }, zmiana.commit),
      plakietka(autor.poziom, autor.tekst, "Kto zmienił konfigurację: " + autor.tekst.toLowerCase() + "."),
      h("span", { klasa: "przyciszone", opis: dataGodzina(zmiana.czas) }, (wiekOd(zmiana.czas) || "chwilę") + " temu")),
    h("p", { klasa: "config-changes-temat" }, zmiana.temat),
    h("p", { klasa: "k-maly config-changes-miejsca" }, tablica(zmiana.miejsca).length ? tablica(zmiana.miejsca).map((m, i) => [i ? ", " : "", h("a", { href: adresMiejscaConfig(m), klucz: "zmiana|" + zmiana.commit + "|m|" + m }, m)]) : "Pliki spoza miejsc", " · " + ilosc(tablica(zmiana.pliki).length, "plik", "pliki", "plików")),
    tablica(zmiana.utworzone).length ? h("p", { klasa: "k-maly", klucz: "zmiana|utworzone|" + zmiana.commit }, "Ta zmiana utworzyła plik: " + tablica(zmiana.utworzone).map((p) => String(p).split("/").pop()).join(", ") + ". Jej cofnięcie go usunie.") : null,
    h("div", { klasa: "config-changes-akcje" },
      h("button", {
        type: "button", klasa: "button button-obrys button-maly", klucz: "zmiana|roznice|przycisk|" + zmiana.commit, "aria-expanded": otwarta ? "true" : "false", "aria-controls": idRoznic,
        opis: "Pokazuje, które wiersze plików miejsca zmieniła ta zmiana.", onclick: () => przelaczRozniceZmiany(zmiana.commit),
      }, otwarta ? "Ukryj różnice" : "Pokaż różnice"),
      przyciskCofniecia(zmiana, serwerZapisu)),
    h("div", { id: idRoznic, hidden: otwarta ? null : true, klucz: "zmiana|panel|" + zmiana.commit }, otwarta ? roznicaZmiany(zmiana) : null));
}

export function listaZmian(zmiany, serwerZapisu, pusty) {
  const lista = tablica(zmiany);
  if (!lista.length) return pustyKomunikat(pusty || "Nie ma jeszcze zapisanych zmian konfiguracji miejsc.", "info");
  return h("ul", { klasa: "config-changes-lista", klucz: "config-zmiany-lista" }, lista.map((z) => pozycjaZmiany(z, serwerZapisu)));
}

export function trescHistorii(raport) {
  const hi = historiaConfig();
  const serwerZapisu = raport.serwer_zapisu;
  let tresc;
  if (hi.trwa && !hi.zmiany.length) tresc = ladowanie("Wczytuję historię zmian…", "config-historia|ladowanie");
  else if (hi.blad && !hi.zmiany.length) tresc = bladPobierania(hi.blad, () => pobierzHistorie(null, true), "config-historia|blad");
  else {
    tresc = [
      listaZmian(hi.zmiany, serwerZapisu),
      hi.dalej ? h("div", { klasa: "config-changes-dalej", klucz: "config-historia|dalej" },
        h("button", { type: "button", klasa: "button button-obrys button-maly", disabled: hi.trwaDalej ? true : null, opis: "Wczytuje starsze zmiany konfiguracji.", onclick: () => pobierzDalejHistorii() }, hi.trwaDalej ? "Wczytuję…" : "Pokaż starsze zmiany")) : null,
      hi.blad ? bladPobierania(hi.blad, null, "config-historia|blad-dalej") : null,
    ];
  }
  return blok({
    klucz: "config-historia", tytul: "Historia zmian konfiguracji", klasaTytulu: "k-tytul-karty",
    podtytul: "Zmiany konfiguracji miejsc: kto je zrobił (właściciel czy agent), kiedy i co zmieniły. Cofnięcie jest nową zmianą w historii, więc nic z niej nie znika.",
    akcja: przyciskAkcji({
      klucz: "config-historia|opublikuj", tekst: "Wypchnij zmiany", dostepna: !!serwerZapisu && app.tryb === "na-zywo", maly: true, powodBlokady: "Brak połączenia z serwerem zapisu konfiguracji.",
      opis: "Wypycha zatwierdzenia konfiguracji do repozytorium zdalnego, z którego drugi serwer pobiera zmiany. Wymaga potwierdzenia w oknie.", dziala: () => otworzOknoAkcji(kontekstPublikacji(serwerZapisu)),
    }),
  }, tresc);
}
