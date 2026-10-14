import { CZAS, app } from "../../wspolne/stale.js";
import { bajty } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { ukryjDymek } from "../dymek/dymek.js";
import { adresObszaru, adresPlikow, adresPulpitu, adresSerwera } from "../../wspolne/trasy.js";
import { poZmianieAdresu } from "../../wspolne/historia-przegladarki.js";
import { komunikat } from "../komunikat/komunikat.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import {
  LIMIT_EDYCJI_B,
  ROZSZERZENIA_OBRAZOW,
  otworzPodgladPdf,
  pobierzPlik,
  rodzicSciezki,
  trescEdytora,
  wczytajEdycje,
  wczytajPodglad,
  zapytaniePlikow,
} from "../eksplorator/eksplorator.js";
import { otworzWlasciwosci } from "../wlasciwosci/wlasciwosci.js";
import { infoKopia, otworzPrzywracanie } from "../przywracanie-kopii/przywracanie-kopii.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";

/* ---------- Szkic niezapisanych zmian (telefon wyrzuca kartę z pamięci przy przełączeniu aplikacji) ---------- */
const PREFIKS_SZKICU = "danaco-edytor-szkic|";

function kluczSzkicu(t) { return PREFIKS_SZKICU + t.serwer + "|" + t.sciezka; }

function zapiszSzkic() {
  if (!edycjaNiezapisana()) return;
  try {
    sessionStorage.setItem(kluczSzkicu(app.trasa), JSON.stringify({ tresc: trescEdytora(), wersja: app.edycja.dane.zmieniono_ns }));
  } catch (_) { /* brak pamięci karty albo za duży tekst: szkic jest tylko wygodą */ }
}

function usunSzkic(t) {
  try { sessionStorage.removeItem(kluczSzkicu(t)); } catch (_) { /* jak wyżej */ }
}

export function szkicDoPrzywrocenia(t, dane) {
  let szkic = null;
  try { szkic = JSON.parse(sessionStorage.getItem(kluczSzkicu(t)) || "null"); } catch (_) { szkic = null; }
  if (!szkic || typeof szkic.tresc !== "string" || szkic.tresc === (dane.tresc || "")) {
    if (szkic) usunSzkic(t);
    return null;
  }
  return { tresc: szkic.tresc, wersja: szkic.wersja === undefined ? null : szkic.wersja, rozni: (szkic.wersja === undefined ? null : szkic.wersja) !== (dane.zmieniono_ns === undefined ? null : dane.zmieniono_ns) };
}

function przywrocSzkic(t) {
  const ed = app.edycja;
  const szkic = ed.szkic;
  if (!szkic) return;
  // Gdy plik zmienił się po zapisaniu szkicu, szkic zachowuje starą wersję, więc zapis zgłosi konflikt zamiast po cichu nadpisać cudze zmiany.
  if (szkic.rozni) ed.dane = Object.assign({}, ed.dane, { zmieniono_ns: szkic.wersja });
  ed.szkic = null;
  usunSzkic(t);
  if (ed.instancja) ed.instancja.edytor.zastapTresc(szkic.tresc);
  else {
    ed.tresc = szkic.tresc;
    const pole = id("edytor-pliku");
    if (pole) pole.value = szkic.tresc;
    ed.zmienione = true;
  }
  odswiezWidok();
}

function odrzucSzkic(t) {
  app.edycja.szkic = null;
  usunSzkic(t);
  odswiezWidok();
}

window.addEventListener("pagehide", zapiszSzkic);

document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") zapiszSzkic(); });

export function edycjaNiezapisana() {
  const ed = app.edycja;
  return !!(app.trasa && app.trasa.widok === "edycja" && ed.zmienione && ed.dane && !ed.dane.kosz && !ed.dane.kopia);
}

function komunikatZapisuEdycji(w) {
  if (w.kod === "plik-zmieniony") return "Plik zmienił się na serwerze po otwarciu, więc zapis wstrzymano. Twoje zmiany są nadal w edytorze.";
  if (w.kod === "za-duzy") return "Tekst przekracza limit edycji na stronie (2 MiB). Zapisz kopię na komputerze albo skróć treść.";
  return w.blad;
}

function pobierzLokalnie(nazwa, tresc) {
  const adres = URL.createObjectURL(new Blob([tresc], { type: "application/octet-stream" }));
  const a = document.createElement("a");
  a.href = adres;
  a.download = nazwa;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(adres), 10000);
}

async function zapiszEdycje(t) {
  const ed = app.edycja;
  if (ed.zapisywanie || !ed.dane || ed.dane.kosz || ed.dane.kopia) return false;
  const tresc = trescEdytora();
  ed.tresc = tresc;
  ed.konflikt = false;
  if (new Blob([tresc]).size > LIMIT_EDYCJI_B) {
    ed.komunikat = { ok: false, tekst: "Tekst przekracza limit edycji na stronie (2 MiB). Zapisz kopię na komputerze albo skróć treść.", kopia: true };
    odswiezWidok();
    return false;
  }
  const powody = [];
  // Kontrola składni przed zapisem (analiza tekstu w usłudze, bez wykonania); błąd nie blokuje, ale wymaga świadomego potwierdzenia.
  const kontrola = await zapytaniePlikow("/api/pliki/sprawdz", { serwer: t.serwer, sciezka: t.sciezka, tresc }, CZAS.limitStan * 2);
  ed.kontrola = kontrola.ok ? kontrola.dane.kontrola : null;
  if (ed.kontrola && ed.kontrola.ok === false) powody.push("skladnia");
  if (ed.dane.krytyczny) powody.push("krytyczny");
  if (ed.separator === "mieszane" && !ed.zgodaSeparator) powody.push("mieszane");
  if (powody.length) {
    if (!(await zapytajOZapis(powody))) return false;
    if (powody.includes("mieszane")) ed.zgodaSeparator = true;
  }
  ed.zapisywanie = true;
  ed.komunikat = null;
  odswiezWidok();
  const zadanie = { serwer: t.serwer, sciezka: t.sciezka, tresc, zmieniono_ns: ed.dane.zmieniono_ns };
  const w = await zapytaniePlikow("/api/pliki/zapisz", zadanie);
  ed.zapisywanie = false;
  if (w.ok) {
    usunSzkic(t);
    // Lista katalogu pobrana przed zapisem nie zna nowego ani zmienionego pliku: po powrocie z edytora strona pobiera ją od nowa.
    app.pliki.klucz = null;
    ed.dane = Object.assign({}, ed.dane, { zmieniono_ns: w.dane.zmieniono_ns, rozmiar: w.dane.rozmiar, nowy: false });
    if (ed.instancja) ed.instancja.edytor.oznaczZapisane(tresc);
    else ed.zmienione = trescEdytora() !== tresc;
    ed.komunikat = { ok: true, tekst: "Zapisano." };
  } else {
    ed.konflikt = w.kod === "plik-zmieniony";
    ed.komunikat = { ok: false, tekst: komunikatZapisuEdycji(w), kopia: ed.konflikt };
  }
  odswiezWidok();
  return w.ok;
}

async function nadpiszEdycje(t) {
  const ed = app.edycja;
  if (ed.zapisywanie || !ed.dane) return;
  const aktualny = await zapytaniePlikow("/api/pliki/tekst", { serwer: t.serwer, sciezka: t.sciezka }, CZAS.limitStan * 5);
  if (!aktualny.ok && aktualny.kod !== "nie-ma") {
    ed.komunikat = { ok: false, tekst: aktualny.blad, kopia: true };
    odswiezWidok();
    return;
  }
  ed.dane = Object.assign({}, ed.dane, { zmieniono_ns: aktualny.ok ? aktualny.dane.zmieniono_ns : null });
  await zapiszEdycje(t);
}

async function wczytajWersjeSerwera(t) {
  const ed = app.edycja;
  const w = await zapytaniePlikow("/api/pliki/tekst", { serwer: t.serwer, sciezka: t.sciezka }, CZAS.limitStan * 5);
  if (!w.ok) {
    ed.komunikat = { ok: false, tekst: w.blad, kopia: true };
    odswiezWidok();
    return;
  }
  ed.dane = w.dane;
  ed.tresc = w.dane.tresc;
  ed.konflikt = false;
  ed.komunikat = { ok: true, tekst: "Wczytano wersję z serwera." };
  if (ed.instancja) ed.instancja.edytor.ustawTresc(w.dane.tresc);
  else ed.zmienione = false;
  odswiezWidok();
}

function numeryWierszy(tekst) {
  const ile = (tekst.match(/\n/g) || []).length + 1;
  return Array.from({ length: ile }, (_, i) => String(i + 1)).join("\n");
}

/* ---------- Edytor kodu: pakiet ładowany dopiero przy otwarciu pliku ---------- */
let obietnicaPakietuEdytora = null;

function zaladujPakietEdytora() {
  if (window.DanacoEdytor) return Promise.resolve(true);
  if (obietnicaPakietuEdytora) return obietnicaPakietuEdytora;
  // Polityka treści wpuszcza skrypt tylko ze skrótem, więc pakiet jest pobierany i wstawiany jako skrypt o dokładnie tej treści.
  obietnicaPakietuEdytora = (async () => {
    try {
      const odp = await fetch(app.adres + "/edytor.js", { credentials: "omit", referrerPolicy: "no-referrer", cache: "no-cache" });
      if (!odp.ok) return false;
      const skrypt = document.createElement("script");
      skrypt.textContent = await odp.text();
      document.head.appendChild(skrypt);
      return !!(window.DanacoEdytor && window.DanacoEdytor.utworz);
    } catch (_) {
      return false;
    }
  })().then((ok) => { if (!ok) obietnicaPakietuEdytora = null; return ok; });
  return obietnicaPakietuEdytora;
}

export function zamontujEdytor(t) {
  const ed = app.edycja;
  const wEdycji = !!t && t.widok === "edycja";
  const klucz = wEdycji ? t.serwer + "|" + t.sciezka : null;
  if (ed.instancja && ed.instancja.klucz !== klucz) {
    ed.instancja.edytor.zniszcz();
    ed.instancja = null;
  }
  if (!wEdycji) {
    if (ed.klucz && !ed.trwa) Object.assign(ed, { klucz: null, dane: null, blad: null, tresc: "", zmienione: false, komunikat: null, konflikt: false });
    return;
  }
  if (!ed.dane || ed.klucz !== klucz || ed.pakiet !== "gotowy") return;
  const gospodarz = id("edytor-gospodarz");
  if (!gospodarz) return;
  if (ed.instancja) {
    if (!gospodarz.contains(ed.instancja.edytor.element)) gospodarz.appendChild(ed.instancja.edytor.element);
    return;
  }
  const edytor = window.DanacoEdytor.utworz({
    rodzic: gospodarz, tresc: ed.tresc, nazwa: t.sciezka, tylkoOdczyt: !!(ed.dane.kosz || ed.dane.kopia),
    przyZapisie: () => { if (app.trasa && app.trasa.widok === "edycja") zapiszEdycje(app.trasa); },
    przyZmianie: (zmienione) => { ed.zmienione = zmienione; odswiezWidok(); },
  });
  ed.instancja = { klucz, edytor };
  ed.zmienione = false;
  if (ed.szkic) odswiezWidok();
}

/* ---------- Niezapisane zmiany: pytanie przy opuszczaniu edytora ---------- */
const oknoEdytora = id("okno-edytora");

export function zapytajOWyjscieZEdytora(cel, przezCofniecie) {
  app.edycja.wyjscie = { cel, przezCofniecie: !!przezCofniecie };
  ukryjDymek();
  rysujOknoEdytora();
  if (!oknoEdytora.open) oknoEdytora.showModal();
  const przycisk = id("edytor-wroc");
  if (przycisk) przycisk.focus();
}

function zamknijOknoEdytora() {
  if (oknoEdytora.open) oknoEdytora.close();
}

async function rozstrzygnijWyjscie(wybor) {
  const wyjscie = app.edycja.wyjscie;
  if (!wyjscie) return;
  app.edycja.wyjscie = null;
  zamknijOknoEdytora();
  if (wybor === "zapisz") {
    if (!(await zapiszEdycje(app.trasa))) return;
  } else if (wybor === "odrzuc") {
    app.edycja.zmienione = false;
    usunSzkic(app.trasa);
  } else {
    return;
  }
  if (wyjscie.przezCofniecie) {
    // Wyjście po „Wstecz”: ten wpis historii dostaje adres docelowy, żeby nie przybył nowy, a „Dalej” znów prowadziło do edytora.
    history.replaceState(history.state, "", wyjscie.cel);
    poZmianieAdresu();
  } else {
    location.hash = wyjscie.cel;
  }
}

function zapytajOZapis(powody) {
  return new Promise((gotowe) => {
    app.edycja.pytanieZapisu = { powody, gotowe };
    ukryjDymek();
    rysujOknoEdytora();
    if (!oknoEdytora.open) oknoEdytora.showModal();
    const przycisk = id("edytor-zapisz-potwierdz");
    if (przycisk) przycisk.focus();
  });
}

function rozstrzygnijZapis(zgoda) {
  const pytanie = app.edycja.pytanieZapisu;
  if (!pytanie) return;
  app.edycja.pytanieZapisu = null;
  zamknijOknoEdytora();
  pytanie.gotowe(zgoda);
}

function rysujOknoEdytora() {
  const wyjscie = app.edycja.wyjscie;
  const pytanie = app.edycja.pytanieZapisu;
  const nazwa = app.trasa && app.trasa.sciezka ? app.trasa.sciezka.split("/").pop() : "pliku";
  if (pytanie) {
    oknoEdytora.replaceChildren(h("div", { klasa: "okno-wnetrze" },
      h("div", { klasa: "okno-naglowek" },
        h("div", null, h("p", { klasa: "k-kicker" }, "Edytor"), h("h2", { id: "okno-edytora-tytul" }, pytanie.powody.includes("skladnia") ? "Zapisać plik z błędem składni?" : (pytanie.powody.includes("krytyczny") ? "Zapisać plik krytyczny?" : "Zapisać zmienione zakończenia wierszy?"))),
        h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", onclick: () => rozstrzygnijZapis(false) }, ikona("zamknij"))),
      h("div", { klasa: "okno-tresc" },
        pytanie.powody.includes("skladnia") && app.edycja.kontrola ? h("p", { klasa: "okno-pytanie-w-tresci", rola: "alert" }, "Kontrola składni (" + (app.edycja.kontrola.rodzaj || "kodowanie") + ") zgłosiła błąd"
          + (app.edycja.kontrola.wiersz ? " w wierszu " + app.edycja.kontrola.wiersz + (app.edycja.kontrola.kolumna ? ", kolumna " + app.edycja.kontrola.kolumna : "") : "") + ": " + (app.edycja.kontrola.komunikat || "niepoprawna treść")
          + ". Program, który czyta ten plik, może go nie wczytać.") : null,
        pytanie.powody.includes("krytyczny") ? h("p", { klasa: "okno-pytanie-w-tresci" }, nazwa + " wpływa na działanie serwera. Przed podmianą zmiana zostanie sprawdzona programem narzędziowym, a błędna będzie odrzucona.") : null,
        pytanie.powody.includes("mieszane") ? h("p", { klasa: "okno-pytanie-w-tresci" }, "Plik miał różne zakończenia wierszy. Zapis ujednolici je do LF.") : null),
      h("div", { klasa: "okno-stopka" },
        h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys", onclick: () => rozstrzygnijZapis(false) }, "Anuluj"),
        h("button", { type: "button", klasa: pytanie.powody.includes("krytyczny") || pytanie.powody.includes("skladnia") ? "przycisk edytor-przycisk okno-przycisk przycisk-niebezpieczny" : "przycisk edytor-przycisk okno-przycisk", id: "edytor-zapisz-potwierdz", onclick: () => rozstrzygnijZapis(true) }, pytanie.powody.includes("skladnia") ? "Zapisz mimo błędu" : "Zapisz"))));
    return;
  }
  if (!wyjscie) { oknoEdytora.replaceChildren(); return; }
  oknoEdytora.replaceChildren(h("div", { klasa: "okno-wnetrze" },
    h("div", { klasa: "okno-naglowek" },
      h("div", null, h("p", { klasa: "k-kicker" }, "Edytor"), h("h2", { id: "okno-edytora-tytul" }, "Masz niezapisane zmiany")),
      h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", onclick: () => rozstrzygnijWyjscie(null) }, ikona("zamknij"))),
    h("div", { klasa: "okno-tresc" }, h("p", { klasa: "okno-pytanie-w-tresci" }, "Zmiany w pliku " + nazwa + " nie zostały zapisane.")),
    h("div", { klasa: "okno-stopka" },
      h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-niebezpieczny", onclick: () => rozstrzygnijWyjscie("odrzuc") }, "Odrzuć zmiany"),
      h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys", onclick: () => rozstrzygnijWyjscie("zapisz") }, "Zapisz i wyjdź"),
      h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk", id: "edytor-wroc", onclick: () => rozstrzygnijWyjscie(null) }, "Wróć do edycji"))));
}

oknoEdytora.addEventListener("close", () => {
  // Zdarzenie zamknięcia może dotrzeć dopiero po ponownym otwarciu okna; wtedy nie wolno go wyczyścić.
  if (oknoEdytora.open) return;
  const pytanie = app.edycja.pytanieZapisu;
  app.edycja.pytanieZapisu = null;
  if (pytanie) pytanie.gotowe(false);
  app.edycja.wyjscie = null;
  oknoEdytora.replaceChildren();
});

window.addEventListener("beforeunload", (e) => {
  if (!edycjaNiezapisana()) return;
  e.preventDefault();
  e.returnValue = "";
});

function awaryjnePoleEdycji(t, klucz, nazwa, tylkoOdczyt) {
  const ed = app.edycja;
  return h("div", { klasa: "edytor-ramka", klucz: "edytor-ramka" },
    h("pre", { klasa: "edytor-numery-wierszy", "aria-hidden": "true", klucz: "numery|" + klucz }, numeryWierszy(ed.tresc)),
    h("textarea", { id: "edytor-pliku", klasa: "edytor-pliku", klucz: "edytor|" + klucz + "|" + (ed.dane.zmieniono_ns || "nowy"), spellcheck: "false", autocapitalize: "off", wrap: "off", "aria-label": "Treść pliku " + nazwa, readonly: tylkoOdczyt ? true : null,
      wartosc: ed.tresc,
      onscroll: (e) => { const n = e.target.parentNode.querySelector(".edytor-numery-wierszy"); if (n) n.scrollTop = e.target.scrollTop; },
      oninput: (e) => {
        ed.tresc = e.target.value;
        const n = e.target.parentNode.querySelector(".edytor-numery-wierszy");
        if (n) { const tekst = numeryWierszy(ed.tresc); if (n.textContent !== tekst) n.textContent = tekst; n.scrollTop = e.target.scrollTop; }
        if (!ed.zmienione) { ed.zmienione = true; odswiezWidok(); }
      },
      onkeydown: (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (!tylkoOdczyt) zapiszEdycje(t); }
        else if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); e.target.setRangeText("\t", e.target.selectionStart, e.target.selectionEnd, "end"); ed.tresc = e.target.value; if (!ed.zmienione) { ed.zmienione = true; odswiezWidok(); } }
      } }));
}

export function widokEdycji(t) {
  const ed = app.edycja;
  const klucz = t.serwer + "|" + t.sciezka;
  const katalog = rodzicSciezki(t.sciezka);
  const nazwa = t.sciezka.slice(katalog === "/" ? 1 : katalog.length + 1);
  const okr = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: t.serwer, adres: adresSerwera(t.serwer) }, { tekst: "Pliki", adres: adresPlikow(t.serwer, katalog) }, { tekst: nazwa }];
  const baza = { tytul: nazwa + " · " + t.serwer, okruszki: okr, kicker: t.serwer + " · " + katalog, h1: nazwa, lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Pliki są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (ed.klucz !== klucz && ed.trwa !== klucz) wczytajEdycje(t);
  if (ed.klucz !== klucz || (!ed.dane && !ed.blad)) {
    return Object.assign(baza, { tresc: [h("p", { klasa: "ladowanie", rola: "status", klucz: "ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję plik…")] });
  }
  if (!ed.dane) {
    const binarny = ed.kodBledu === "plik-binarny" || ed.kodBledu === "za-duzy";
    const obraz = binarny && ROZSZERZENIA_OBRAZOW.test(t.sciezka);
    const pdf = binarny && /\.pdf$/i.test(t.sciezka);
    if (obraz) wczytajPodglad(t);
    return Object.assign(baza, { tresc: [h("div", { klasa: "blok", klucz: "blad-edycji" },
      obraz ? null : komunikat(binarny ? "info" : "krytyczne", ed.blad),
      obraz && ed.podglad && ed.podglad.adres ? h("img", { klasa: "eksplorator-podglad-obrazu", src: ed.podglad.adres, alt: nazwa, klucz: "podglad|" + klucz }) : null,
      obraz && ed.podglad && ed.podglad.blad ? komunikat("uwaga", "Nie udało się wczytać podglądu. Możesz pobrać plik.") : null,
      obraz && !(ed.podglad && (ed.podglad.adres || ed.podglad.blad)) ? h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję podgląd…") : null,
      h("p", { klasa: "przycisk-rzad" },
        pdf ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-maly", onclick: () => otworzPodgladPdf(t) }, "Otwórz podgląd") : null,
        binarny ? h("button", { type: "button", klasa: ["przycisk edytor-przycisk okno-przycisk", "przycisk-maly", pdf ? "przycisk-obrys" : null], onclick: () => pobierzPlik(t.serwer, t.sciezka) }, "Pobierz") : null,
        h("a", { klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresPlikow(t.serwer, katalog) }, "Wróć do katalogu")))] });
  }
  const tylkoOdczyt = !!(ed.dane.kosz || ed.dane.kopia);
  if (ed.pakiet === null) {
    ed.pakiet = "laduje";
    zaladujPakietEdytora().then((ok) => { ed.pakiet = ok ? "gotowy" : "blad"; if (app.trasa && app.trasa.widok === "edycja") odswiezWidok(); });
  }
  const kom = ed.komunikat ? h("div", { klucz: "kom-edycji" },
    h("p", { klasa: ed.komunikat.ok ? "okno-sukces" : "pole-blad", rola: ed.komunikat.ok ? "status" : "alert" }, ikona(ed.komunikat.ok ? "ok" : "krytyczne"), h("span", { klasa: ed.komunikat.tekst.includes("\n") ? "edytor-wielowierszowy" : null }, ed.komunikat.tekst)),
    ed.komunikat.kopia ? h("p", { klasa: "przycisk-rzad" },
      ed.konflikt ? [
        h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", onclick: () => nadpiszEdycje(t) }, "Nadpisz plik moją wersją"),
        h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => wczytajWersjeSerwera(t) }, "Wczytaj wersję z serwera")] : null,
      h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzLokalnie(nazwa, trescEdytora()) }, "Zapisz kopię na komputerze")) : null) : null;
  const ostrzezenia = [];
  if (ed.dane.krytyczny && !tylkoOdczyt) ostrzezenia.push(komunikat("uwaga", "Plik krytyczny dla serwera. Okno przed zapisem opisze skutek, a zmiana przechodzi sprawdzenie programem narzędziowym."));
  if (ed.separator === "mieszane" && !tylkoOdczyt) ostrzezenia.push(komunikat("uwaga", "Plik ma mieszane zakończenia wierszy. Zapis ujednolici je do LF i poprosi o potwierdzenie."));
  if (ed.szkic && !tylkoOdczyt && (ed.pakiet === "blad" || ed.instancja)) {
    ostrzezenia.push(komunikat("info", "Są niezapisane zmiany z poprzedniego otwarcia tego pliku." + (ed.szkic.rozni ? " Plik zmienił się na serwerze od zapisania szkicu." : ""),
      h("p", { klasa: "przycisk-rzad" },
        h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-maly", onclick: () => przywrocSzkic(t) }, "Przywróć szkic"),
        h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => odrzucSzkic(t) }, "Odrzuć szkic"))));
  }
  let pole;
  if (ed.pakiet === "gotowy") pole = h("div", { id: "edytor-gospodarz", klasa: "edytor-gospodarz", klucz: "edytor-gospodarz|" + klucz, "data-bez-dzieci": "" });
  else if (ed.pakiet === "blad") pole = h("div", { klucz: "edytor-awaryjny|" + klucz }, komunikat("uwaga", "Edytor kodu się nie wczytał, więc działa prosty edytor tekstu."), awaryjnePoleEdycji(t, klucz, nazwa, tylkoOdczyt));
  else pole = h("p", { klasa: "ladowanie", rola: "status", klucz: "ladowanie-edytora" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję edytor…");
  return Object.assign(baza, {
    tresc: [h("div", { klasa: "blok edycja-pliku", klucz: "edycja|" + klucz },
      h("div", { klasa: "eksplorator-pasek", klucz: "pasek-edycji" },
        h("span", { klasa: "przyciszone" }, ed.dane.nowy ? "Nowy plik" : bajty(ed.dane.rozmiar), ed.zmienione ? [" · ", h("span", { klasa: "edytor-niezapisane" }, "niezapisane zmiany")] : null),
        h("span", { klasa: "przycisk-rzad" },
          tylkoOdczyt ? null : h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-maly", disabled: ed.zapisywanie ? true : null, opis: "Zapisz plik na serwerze (Ctrl+S).", onclick: () => zapiszEdycje(t) }, ed.zapisywanie ? "Zapisuję…" : "Zapisz"),
          ed.dane.kopia ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-maly", klucz: "przywroc-pliku", onclick: () => otworzPrzywracanie(t.serwer, t.sciezka, ed.dane.kopia) }, "Przywróć") : null,
          ed.dane.kopia ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "porownaj-pliku", onclick: () => otworzPrzywracanie(t.serwer, t.sciezka, ed.dane.kopia, { porownanie: true }) }, "Porównaj z obecną") : null,
          !ed.dane.nowy ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzPlik(t.serwer, t.sciezka) }, "Pobierz") : null,
          !ed.dane.nowy ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "wlasciwosci-pliku", onclick: () => otworzWlasciwosci(t.serwer, katalog, [nazwa], "ogolne", tylkoOdczyt) }, "Właściwości") : null,
          h("a", { klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresPlikow(t.serwer, katalog) }, "Zamknij"))),
      ed.dane.kopia ? infoKopia(t.serwer, ed.dane.kopia) : tylkoOdczyt ? komunikat("info", "To jest kosz, tylko do odczytu. Żeby zmienić plik, najpierw przywróć go.", h("p", null, h("a", { href: adresObszaru(t.serwer, "kosz") }, "Wróć do kosza"))) : null,
      ostrzezenia.map((o, i) => h("div", { klucz: "ostrzezenie-edycji|" + i }, o)),
      kom,
      pole)],
  });
}
