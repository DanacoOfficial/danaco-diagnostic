import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Okno „Nowe miejsce”: zakładanie miejsca Code CLI z szablonu (osiem plików, podstawa instrukcji, README katalogów) ---------- */
const SZCZEGOLY_POLA = "/api/danaco-config/szablony";

function pustyFormularz() {
  return { szablon: "", projekt: "", miejsce: "", nazwa: "", opis: "", serwery: ["danaco-server"], konto: "", uruchomienie: "", wersja: "", zakres: "", pamiec_dni: "" };
}

const stanNowegoMiejsca = { f: pustyFormularz(), autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0, numer: 0 };

function zmianaNowegoMiejsca() {
  Object.assign(stanNowegoMiejsca, { podglad: null, blad: null });
  odswiezWidok();
}

function cichaZmiana() {
  Object.assign(stanNowegoMiejsca, { podglad: null, blad: null });
}

async function przygotujPodgladNowegoMiejsca() {
  Object.assign(stanNowegoMiejsca, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const f = stanNowegoMiejsca.f;
  const odp = await podgladZasobu({ rodzaj: "nowe-miejsce", szablon: f.szablon, projekt: f.projekt.trim(), miejsce: f.miejsce.trim(), nazwa: f.nazwa, opis: f.opis, serwery: f.serwery, konto: f.konto.trim(),
    ...(f.uruchomienie ? { uruchomienie: f.uruchomienie } : {}), ...(f.wersja ? { wersja: f.wersja } : {}), ...(f.zakres ? { zakres: f.zakres } : {}),
    ...(String(f.pamiec_dni).trim() ? { pamiec_dni: Number(f.pamiec_dni) } : {}), autor: stanNowegoMiejsca.autor });
  stanNowegoMiejsca.trwa = false;
  if (odp.ok) {
    stanNowegoMiejsca.podglad = odp.dane;
    stanNowegoMiejsca.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanNowegoMiejsca.blad = odp;
  }
  odswiezWidok();
}

function poleTekstuNowegoMiejsca(pole, etykieta, opis, opcje) {
  const id = "config-nowe-miejsce-" + pole;
  return h("div", { klasa: "pole", klucz: "nowe|pole|" + stanNowegoMiejsca.numer + "|" + pole },
    h("label", { for: id }, etykieta), opis ? h("p", { klasa: "pole-podpowiedz", id: id + "-opis" }, opis) : null,
    h("input", { type: opcje && opcje.liczba ? "number" : "text", id, klucz: "nowe|" + stanNowegoMiejsca.numer + "|" + pole, "aria-describedby": opis ? id + "-opis" : null, wartosc: String(stanNowegoMiejsca.f[pole] ?? ""), autocomplete: "off", spellcheck: "false",
      list: opcje && opcje.lista ? opcje.lista : null, min: opcje && opcje.liczba ? "1" : null, max: opcje && opcje.liczba ? "365" : null, oninput: (e) => { stanNowegoMiejsca.f[pole] = e.target.value; cichaZmiana(); } }));
}

function poleWyboruNowegoMiejsca(pole, etykieta, opcje, domyslna) {
  const id = "config-nowe-miejsce-" + pole;
  return h("div", { klasa: "pole", klucz: "nowe|pole|" + stanNowegoMiejsca.numer + "|" + pole }, h("label", { for: id }, etykieta),
    h("select", { id, klucz: "nowe|" + stanNowegoMiejsca.numer + "|" + pole, onchange: (e) => { stanNowegoMiejsca.f[pole] = e.target.value; zmianaNowegoMiejsca(); } },
      domyslna ? h("option", { value: "", selected: !stanNowegoMiejsca.f[pole] ? true : null }, domyslna) : null,
      opcje.map((o) => h("option", { value: o, selected: stanNowegoMiejsca.f[pole] === o ? true : null, klucz: "nowe|o|" + pole + "|" + o }, o))));
}

function wyborSzablonu(dane) {
  return blok({ klucz: "config-nowe-miejsce-szablon", tytul: "1. Szablon", klasaTytulu: "k-tytul-karty", podtytul: "Miejsce dostaje kopię plików szablonu i od razu jest samodzielne (nie dziedziczy z szablonu)." },
    h("div", { klasa: "config-nowe-miejsce-szablony", klucz: "nowe|szablony", rola: "radiogroup", "aria-label": "Szablon miejsca" }, dane.szablony.map((s) => h("label", { klasa: "config-nowe-miejsce-szablon", klucz: "nowe|szablon|" + s.nazwa },
      h("input", { type: "radio", name: "config-nowe-miejsce-szablon", checked: stanNowegoMiejsca.f.szablon === s.nazwa ? true : null, onchange: () => { stanNowegoMiejsca.f.szablon = s.nazwa; stanNowegoMiejsca.f.uruchomienie = ""; zmianaNowegoMiejsca(); } }),
      h("span", null, h("strong", null, s.tytul), h("span", { klasa: "przyciszone" }, " (" + s.nazwa + ")"), h("br"), s.opis || "Szablon bez opisu.",
        h("span", { klasa: "config-nowe-miejsce-znaczniki" }, s.uruchomienie ? plakietka("neutralna", "uruchomienie: " + s.uruchomienie, null) : null, s.polityka ? plakietka("info", "ma politykę miejsca", null) : null,
          s.agenci.length ? plakietka("info", "agenci: " + s.agenci.length, null) : null))))));
}

function formularzNowegoMiejsca(dane, serwerZapisu) {
  const f = stanNowegoMiejsca.f;
  const gotowy = f.szablon && f.projekt.trim() && f.miejsce.trim() && f.nazwa.trim() && f.konto.trim() && f.serwery.length;
  return [
    wyborSzablonu(dane),
    blok({ klucz: "config-nowe-miejsce-pola", tytul: "2. Dane miejsca", klasaTytulu: "k-tytul-karty", podtytul: "Nazwy mają małe litery, cyfry i myślniki. Treść instrukcji uzupełnisz po założeniu w oknie „Instrukcja”." },
      h("div", { klasa: "config-nowe-miejsce-siatka" },
        poleTekstuNowegoMiejsca("projekt", "Projekt", "Katalog projektu; istniejący projekt dostanie nowy wiersz w wykazie.", { lista: "config-nowe-miejsce-projekty" }),
        h("datalist", { id: "config-nowe-miejsce-projekty" }, tablica(dane.projekty).map((p) => h("option", { value: p, klucz: "nowe|p|" + p }))),
        poleTekstuNowegoMiejsca("miejsce", "Miejsce", "Nazwa katalogu miejsca, np. asystent.", null), poleTekstuNowegoMiejsca("nazwa", "Nazwa", "Czytelna nazwa wyświetlana w panelu.", null),
        poleTekstuNowegoMiejsca("opis", "Opis", "Do czego służy miejsce (do README).", null), poleTekstuNowegoMiejsca("konto", "Konto systemowe", "Konto, na którym działa sesja miejsca; musi istnieć na wybranym serwerze.", null),
        poleWyboruNowegoMiejsca("uruchomienie", "Sposób uruchomienia", dane.uruchomienia, "(z szablonu)"), poleWyboruNowegoMiejsca("wersja", "Wersja Code CLI", dane.etapy, "(produkcja)"), poleWyboruNowegoMiejsca("zakres", "Terytorium miejsca", dane.zakresy, "(z szablonu, a bez niego: projekt)"),
        poleTekstuNowegoMiejsca("pamiec_dni", "Pamięć sesji (dni)", "Puste: wartość z szablonu, a bez niej " + dane.pamiec_dni + " dni.", { liczba: true })),
      h("fieldset", { klasa: "config-nowe-miejsce-zestaw", klucz: "nowe|serwery|" + stanNowegoMiejsca.numer }, h("legend", null, "Serwery"),
        dane.serwery.map((s) => h("label", { klasa: "config-nowe-miejsce-opcja", klucz: "nowe|serwer|" + s },
          h("input", { type: "checkbox", checked: f.serwery.includes(s) ? true : null, onchange: (e) => { f.serwery = e.target.checked ? f.serwery.concat(s) : f.serwery.filter((x) => x !== s); zmianaNowegoMiejsca(); } }), h("span", null, s))))),
    blok({ klucz: "config-nowe-miejsce-dzialania", tytul: "3. Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      komunikat("info", "Założenia miejsca panel nie cofa: usuwanie plików wymaga osobnej zgody właściciela. Dlatego przed zapisem sprawdź podgląd.", null),
      h("div", { klasa: "config-nowe-miejsce-przyciski", klucz: "nowe|przyciski" },
        h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: gotowy && !stanNowegoMiejsca.trwa ? null : true, opis: "Sprawdza dane, buduje pliki miejsca i składa je na próbę, niczego nie zapisując.", onclick: przygotujPodgladNowegoMiejsca },
          stanNowegoMiejsca.trwa ? "Przygotowuję podgląd…" : "Podgląd nowego miejsca"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", opis: "Czyści formularz.", onclick: () => { stanNowegoMiejsca.f = pustyFormularz(); stanNowegoMiejsca.numer += 1; zmianaNowegoMiejsca(); } }, "Wyczyść formularz")),
      blokPodgladuZasobu(stanNowegoMiejsca, { serwerZapisu, klucz: "nowe-miejsce", tytul: "Podgląd nowego miejsca", poSukcesie: () => { stanNowegoMiejsca.f = pustyFormularz(); stanNowegoMiejsca.numer += 1; } })),
  ];
}

export function trescNowegoMiejsca(raport) {
  const serwerZapisu = raport.serwer_zapisu;
  const wpis = wpisZasobu(SZCZEGOLY_POLA);
  pobierzZasob(SZCZEGOLY_POLA, false);
  if (!wpis.dane) return [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(SZCZEGOLY_POLA, true), "nowe|blad") : ladowanie("Wczytuję szablony miejsc…", "nowe|ladowanie")];
  return formularzNowegoMiejsca(wpis.dane, serwerZapisu);
}
