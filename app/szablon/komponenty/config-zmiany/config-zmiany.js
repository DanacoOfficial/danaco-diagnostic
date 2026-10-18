import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, ilosc, tablica, wiekOd } from "../../wspolne/formatowanie.js";
import { adresMiejscaConfig } from "../../wspolne/trasy.js";
import { opisAutora } from "../../wspolne/config-model.js";
import { rozbierzRozniceZunifikowane } from "../../wspolne/roznice-model.js";
import { historiaConfig, pobierzDalejHistorii, pobierzHistorie, pobierzZmiane, zmianaConfig } from "../../wspolne/config-dane.js";
import { kontekstCofniecia, kontekstPublikacji } from "../../wspolne/config-akcje.js";
import { bladPobierania, ladowanie, uwagaOPrzycieciu } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { widokRoznic } from "../roznice/roznice.js";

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
      h("p", { klasa: "mono config-zmiany-plik" }, p.plik), widokRoznic({ klucz: "zmiana-" + zmiana.commit + "-" + p.plik, etykieta: "Różnice w pliku " + p.plik, wiersze: p.wiersze }))),
    uwagaOPrzycieciu(w.dane.przyciete, "zmiana|przyciete|" + zmiana.commit));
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
  return h("li", { klasa: "config-zmiany-pozycja", klucz: "zmiana|" + zmiana.commit },
    h("div", { klasa: "config-zmiany-glowa" },
      h("span", { klasa: "mono config-zmiany-skrot", opis: "Skrót zatwierdzenia zmiany w historii konfiguracji." }, zmiana.commit),
      plakietka(autor.poziom, autor.tekst, "Kto zmienił konfigurację: " + autor.tekst.toLowerCase() + "."),
      h("span", { klasa: "przyciszone", opis: dataGodzina(zmiana.czas) }, (wiekOd(zmiana.czas) || "chwilę") + " temu")),
    h("p", { klasa: "config-zmiany-temat" }, zmiana.temat),
    h("p", { klasa: "k-maly config-zmiany-miejsca" }, tablica(zmiana.miejsca).length ? tablica(zmiana.miejsca).map((m, i) => [i ? ", " : "", h("a", { href: adresMiejscaConfig(m), klucz: "zmiana|" + zmiana.commit + "|m|" + m }, m)]) : "Pliki spoza miejsc", " · " + ilosc(tablica(zmiana.pliki).length, "plik", "pliki", "plików")),
    tablica(zmiana.utworzone).length ? h("p", { klasa: "k-maly", klucz: "zmiana|utworzone|" + zmiana.commit }, "Ta zmiana utworzyła plik: " + tablica(zmiana.utworzone).map((p) => String(p).split("/").pop()).join(", ") + ". Jej cofnięcie go usunie.") : null,
    h("div", { klasa: "config-zmiany-akcje" },
      h("button", {
        type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "zmiana|roznice|przycisk|" + zmiana.commit, "aria-expanded": otwarta ? "true" : "false", "aria-controls": idRoznic,
        opis: "Pokazuje, które wiersze plików miejsca zmieniła ta zmiana.", onclick: () => przelaczRozniceZmiany(zmiana.commit),
      }, otwarta ? "Ukryj różnice" : "Pokaż różnice"),
      przyciskCofniecia(zmiana, serwerZapisu)),
    h("div", { id: idRoznic, hidden: otwarta ? null : true, klucz: "zmiana|panel|" + zmiana.commit }, otwarta ? roznicaZmiany(zmiana) : null));
}

export function listaZmian(zmiany, serwerZapisu, pusty) {
  const lista = tablica(zmiany);
  if (!lista.length) return pustyKomunikat(pusty || "Nie ma jeszcze zapisanych zmian konfiguracji miejsc.", "info");
  return h("ul", { klasa: "config-zmiany-lista", klucz: "config-zmiany-lista" }, lista.map((z) => pozycjaZmiany(z, serwerZapisu)));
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
      hi.dalej ? h("div", { klasa: "config-zmiany-dalej", klucz: "config-historia|dalej" },
        h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", disabled: hi.trwaDalej ? true : null, opis: "Wczytuje starsze zmiany konfiguracji.", onclick: () => pobierzDalejHistorii() }, hi.trwaDalej ? "Wczytuję…" : "Pokaż starsze zmiany")) : null,
      hi.blad ? bladPobierania(hi.blad, null, "config-historia|blad-dalej") : null,
    ];
  }
  return blok({
    klucz: "config-historia", tytul: "Historia zmian konfiguracji", klasaTytulu: "k-tytul-karty",
    podtytul: "Zmiany konfiguracji miejsc: kto je zrobił (właściciel czy agent), kiedy i co zmieniły. Cofnięcie jest nową zmianą w historii, więc nic z niej nie znika.",
    akcja: przyciskAkcji({
      klucz: "config-historia|opublikuj", tekst: "Wyślij zmiany do GitHuba", dostepna: !!serwerZapisu && app.tryb === "na-zywo", maly: true, powodBlokady: "Brak połączenia z serwerem zapisu konfiguracji.",
      opis: "Wysyła zatwierdzone zmiany konfiguracji do repozytorium na GitHubie, z którego drugi serwer pobiera zmiany. Wymaga potwierdzenia w oknie.", dziala: () => otworzOknoAkcji(kontekstPublikacji(serwerZapisu)),
    }),
  }, tresc);
}
