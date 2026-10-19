import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { komunikat } from "../komunikat/komunikat.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";

/* ---------- Okno „Podagenci w tle”: modele i limity podagentów (agenci.json), które usługa podagentów (danaco-agents) czyta przy każdym uruchomieniu podagenta ---------- */
const SCIEZKA = "/api/danaco-config/podagenci";
const stanPodagentow = { baza: null, numer: 0, poczatek: null, biezace: null, autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0 };

/* Niezapisane zmiany podagentów w tle wstrzymują samoczynne przeładowanie na nową wersję programu. */
zarejestrujBlokadePrzeladowania(() => !!stanPodagentow.poczatek && Object.keys(zmienione()).length > 0);

function kopiaPodagentow(x) {
  return JSON.parse(JSON.stringify(x));
}

function przygotuj(dane) {
  if (stanPodagentow.baza === dane.baza && stanPodagentow.poczatek) return;
  const poczatek = { model_domyslny: dane.model_domyslny, model_wymuszony: dane.model_wymuszony, ...dane.liczby };
  Object.assign(stanPodagentow, { baza: dane.baza, numer: stanPodagentow.numer + 1, poczatek, biezace: kopiaPodagentow(poczatek), podglad: null, trwa: false, blad: null });
}

function zmianaPodagentow() {
  Object.assign(stanPodagentow, { podglad: null, blad: null });
  odswiezWidok();
}

function zmienione() {
  const wynik = {};
  for (const pole of Object.keys(stanPodagentow.poczatek)) {
    if (JSON.stringify(stanPodagentow.biezace[pole]) !== JSON.stringify(stanPodagentow.poczatek[pole])) wynik[pole] = stanPodagentow.biezace[pole];
  }
  return wynik;
}

async function podgladPodagentow(dane) {
  Object.assign(stanPodagentow, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "podagenci", baza: dane.baza, autor: stanPodagentow.autor, ...zmienione() });
  stanPodagentow.trwa = false;
  if (odp.ok) {
    stanPodagentow.podglad = odp.dane;
    stanPodagentow.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanPodagentow.blad = odp;
  }
  odswiezWidok();
}

function wyborModelu(id, etykieta, wartosc, modele, pusty, przyZmianie) {
  return h("select", { id, "aria-label": etykieta, klucz: "podagenci|" + id + "|" + stanPodagentow.numer, onchange: (e) => przyZmianie(e.target.value) },
    pusty ? h("option", { value: "", selected: wartosc ? null : true }, pusty) : null,
    modele.map((m) => h("option", { value: m, selected: m === wartosc ? true : null, klucz: "podagenci|opcja|" + id + "|" + m }, m)));
}

function blokModeli(dane) {
  const b = stanPodagentow.biezace;
  const modele = tablica(dane.modele);
  return blok({ klucz: "config-podagenci-modele", tytul: "Modele według typu podagenta", klasaTytulu: "k-tytul-karty", podtytul: dane.opisy.model_domyslny + " " + dane.opisy.model_wymuszony },
    h("table", { klasa: "config-podagenci-tabela", klucz: "podagenci|tabela|" + stanPodagentow.numer },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Typ"), h("th", { scope: "col" }, "Model domyślny"), h("th", { scope: "col" }, "Model wymuszony"))),
      h("tbody", null, tablica(dane.typy).map((typ) => h("tr", { klucz: "podagenci|typ|" + typ },
        h("th", { scope: "row" }, typ),
        h("td", null, wyborModelu("podagenci-domyslny-" + typ, "Model domyślny typu " + typ, b.model_domyslny[typ], modele, null, (w) => { b.model_domyslny[typ] = w; zmianaPodagentow(); })),
        h("td", null, wyborModelu("podagenci-wymuszony-" + typ, "Model wymuszony typu " + typ, b.model_wymuszony[typ] || "", modele, "(bez wymuszenia)", (w) => {
          if (w) b.model_wymuszony[typ] = w; else delete b.model_wymuszony[typ];
          zmianaPodagentow();
        })))))));
}

function blokLiczb(dane) {
  const b = stanPodagentow.biezace;
  return blok({ klucz: "config-podagenci-limity", tytul: "Limity i czasy", klasaTytulu: "k-tytul-karty", podtytul: "Wartości spoza podanych granic usługa odrzuci przy podglądzie." },
    h("div", { klasa: "config-podagenci-liczby", klucz: "podagenci|liczby|" + stanPodagentow.numer }, Object.keys(dane.liczby).map((klucz) => {
      const [min, max] = tablica(dane.granice[klucz]);
      const id = "podagenci-" + klucz;
      return h("div", { klasa: "pole", klucz: "podagenci|pole|" + klucz },
        h("label", { for: id }, dane.opisy[klucz] || klucz),
        h("input", { type: "number", id, min: String(min), max: String(max), step: "1", klucz: "podagenci|wartosc|" + klucz + "|" + stanPodagentow.numer, wartosc: String(b[klucz]),
          oninput: (e) => { const t = e.target.value.trim(); const n = Number(t); b[klucz] = t !== "" && Number.isInteger(n) ? n : t; zmianaPodagentow(); } }),
        h("span", { klasa: "przyciszone k-maly" }, klucz + ": od " + min + " do " + max));
    })));
}

function blokOdczytu(dane) {
  const t = dane.tylko_do_odczytu || {};
  return blok({ klucz: "config-podagenci-odczyt", tytul: "Konta i miejsca podagentów (tylko do odczytu)", klasaTytulu: "k-tytul-karty",
    podtytul: "Te pola wskazują konto i poświadczenia procesu podagenta, więc zmienia je administrator razem z miejscami podagentów." },
    h("dl", { klasa: "config-podagenci-odczyt", klucz: "podagenci|odczyt" },
      h("dt", null, "Konta z podagentami"), h("dd", null, tablica(t.konta).join(", ") || "brak"),
      h("dt", null, "Miejsca według typu"), h("dd", null, Object.entries(t.miejsca || {}).map(([typ, w]) => h("code", { klucz: "podagenci|miejsce|" + typ }, typ + ": " + w))),
      h("dt", null, "Dozwolone modele"), h("dd", null, tablica(t.modele).join(", ")),
      h("dt", null, "Plik"), h("dd", null, h("code", null, dane.sciezka))));
}

function formularz(dane, serwerZapisu) {
  przygotuj(dane);
  const liczba = Object.keys(zmienione()).length;
  return [
    komunikat("info", "Usługa podagentów (danaco-agents) czyta te ustawienia przy każdym uruchomieniu podagenta: zapisana zmiana działa od razu na tym serwerze, a drugi serwer dostaje ją po publikacji.", null),
    blokModeli(dane), blokLiczb(dane), blokOdczytu(dane),
    blok({ klucz: "config-podagenci-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      h("div", { klasa: "config-podagenci-przyciski", klucz: "podagenci|przyciski|" + stanPodagentow.numer },
        h("p", { klasa: "config-podagenci-zmiany", "aria-live": "polite" }, liczba ? "Zmienione ustawienia: " + liczba + "." : "Nic nie zmieniono."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: liczba && !stanPodagentow.trwa ? null : true, opis: "Sprawdza modele i granice liczb; niczego nie zapisuje.", onclick: () => podgladPodagentow(dane) },
          stanPodagentow.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wpisane zmiany.", onclick: () => { stanPodagentow.poczatek = null; zmianaPodagentow(); } }, "Odrzuć zmiany")),
      blokPodgladuZasobu(stanPodagentow, { serwerZapisu, klucz: "podagenci", tytul: "Podgląd zmiany podagentów", poSukcesie: () => { stanPodagentow.poczatek = null; } })),
  ];
}

export function trescPodagentow(raport) {
  const wpis = wpisZasobu(SCIEZKA);
  pobierzZasob(SCIEZKA, false);
  if (!wpis.dane) return [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(SCIEZKA, true), "podagenci|blad") : ladowanie("Wczytuję konfigurację podagentów…", "podagenci|ladowanie")];
  return formularz(wpis.dane, raport.serwer_zapisu);
}
