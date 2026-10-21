import { CZAS, app } from "../../wspolne/stale.js";
import { bajty } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { adresEdycji, adresObszaru, adresPlikow, zParametrami, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { wierszeRoznic } from "../../wspolne/roznice-model.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { komunikat } from "../komunikat/komunikat.js";
import { ukryjDymek } from "../dymek/dymek.js";
import { widokRoznic } from "../roznice/roznice.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import {
  ROZSZERZENIA_OBRAZOW,
  otworzPodgladPdf,
  pobierzPlik,
  rodzicSciezki,
  trescEdytora,
  wczytajEdycje,
  wczytajPodglad,
  zapytaniePlikow,
} from "../eksplorator/eksplorator.js";
import { infoKopia, otworzPrzywracanie } from "../przywracanie-kopii/przywracanie-kopii.js";
import { odrzucSzkic, przywrocSzkic, zaladujPakietEdytora, zapytajOWyjscieZEdytora } from "../edytor/edytor.js";
import {
  bladHasla, dodajKarte, idKarty, katalogPlikuEdytora, komunikatZapisu, kartaPoZamknieciu, nazwaPlikuEdytora, naSeparatorPliku, opisFormatowania, opisZmianyNaDysku,
  podsumowaniePodgladu, rodzajFormatowania, ryzykoPodgladu, skrotSumy, trybOdczytu, usunKarte, wczytajKarty, wymagaHasla, wymagaZgodyBezKopii, zapiszKarty,
} from "./file-editor-model.js";

/* ---------- Edytor plików w pakiecie na żądanie: karty otwartych plików, podgląd zapisu z różnicami, zapis z potwierdzeniem,
   wykrycie zmiany pliku na dysku, formatowanie JSON i YAML. Edytor kodu (CodeMirror) i szkic niezapisanych zmian zostają w programie głównym. ---------- */
const PAKIET_EDYTORA = "file-editor";
const EP = { klucz: null, pobieranieStanu: null, timer: null, timerKlucz: null, sprawdzanie: false, przywracanie: false, zapis: null, okno: null, pytanie: null };
const ETYKIETY_RYZYKA_ZAPISU = { niskie: "Ryzyko niskie", wysokie: "Ryzyko wysokie" };

/* Ctrl+S w widoku edycji przygotowuje zapis także wtedy, gdy fokus nie jest w polu edytora (np. po kliknięciu przycisku); edytor kodu i pole awaryjne obsługują skrót same. */
document.addEventListener("keydown", (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || String(e.key).toLowerCase() !== "s" || e.defaultPrevented || !edycjaTrwa()) return;
  e.preventDefault();
  if (!document.querySelector("dialog[open]")) prepareFileSave(app.trasa);
});

function magazynKart() {
  try { return window.sessionStorage; } catch (_) { return { getItem: () => null, setItem: () => {} }; }
}

function kartyTrasy(t) {
  return wczytajKarty(magazynKart(), t.serwer);
}

/* Właściwości pliku to panel szczegółów na liście katalogu (Eksplorator, `?panel=<nazwa>`). */
function adresWlasciwosci(serwer, katalog, nazwa) {
  return zParametrami(adresPlikow(serwer, katalog), { panel: nazwa });
}

function adresKarty(serwer, sciezka) {
  return zParametrami(adresEdycji(serwer, sciezka), { karta: idKarty(sciezka) });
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

function numeryWierszy(tekst) {
  const ile = (tekst.match(/\n/g) || []).length + 1;
  return Array.from({ length: ile }, (_, i) => String(i + 1)).join("\n");
}

function edycjaTrwa() {
  return !!(app.trasa && app.trasa.widok === "edycja");
}

/* ---------- Stan pliku na dysku: możliwość zapisu, ochrona hasłem, odstęp sprawdzania zmian ---------- */
async function pobierzStanEdytora(t) {
  const ed = app.edycja;
  const klucz = ed.klucz;
  EP.pobieranieStanu = klucz;
  const odp = await zapytaniePlikow("/api/file-editor/state", { serwer: t.serwer, sciezka: t.sciezka, zmieniono_ns: ed.dane ? ed.dane.zmieniono_ns : null, suma: true }, CZAS.limitStan * 2);
  if (ed.klucz !== klucz) return;
  EP.pobieranieStanu = null;
  ed.stanPliku = odp.ok ? odp.dane : { zapis: { mozliwy: false, powod: "niedostepne", opis: odp.blad || "Nie udało się sprawdzić, czy plik można zapisać." }, wymaga_hasla: false, blad: true };
  if (edycjaTrwa()) odswiezWidok();
}

function odswiezStanTlem(t) {
  const ed = app.edycja;
  const klucz = ed.klucz;
  zapytaniePlikow("/api/file-editor/state", { serwer: t.serwer, sciezka: t.sciezka, zmieniono_ns: ed.dane ? ed.dane.zmieniono_ns : null }, CZAS.limitStan * 2).then((odp) => {
    if (ed.klucz === klucz && odp.ok) ed.stanPliku = Object.assign({}, ed.stanPliku, odp.dane);
  });
}

/* ---------- Zmiana pliku na dysku w trakcie edycji ---------- */
async function sprawdzZmianePliku() {
  const t = app.trasa;
  const ed = app.edycja;
  if (!edycjaTrwa() || !ed.dane || ed.klucz !== t.serwer + "|" + t.sciezka || EP.sprawdzanie || EP.zapis || ed.zapisywanie || document.hidden) return;
  EP.sprawdzanie = true;
  const klucz = ed.klucz;
  const odp = await zapytaniePlikow("/api/file-editor/state", { serwer: t.serwer, sciezka: t.sciezka, zmieniono_ns: ed.dane.zmieniono_ns }, CZAS.limitStan * 2);
  EP.sprawdzanie = false;
  if (ed.klucz !== klucz || !odp.ok || odp.dane.zmienione !== true) return;
  const znana = ed.zewn && ed.zewn.zmieniono_ns === odp.dane.zmieniono_ns;
  if (znana) return;
  ed.stanPliku = Object.assign({}, ed.stanPliku, { zapis: odp.dane.zapis, ochrona: odp.dane.ochrona, wymaga_hasla: odp.dane.wymaga_hasla });
  if (!ed.zmienione && odp.dane.istnieje) {
    await wczytajWersjeSerwera(t, true);
    return;
  }
  ed.zewn = { zmieniono_ns: odp.dane.zmieniono_ns, istnieje: odp.dane.istnieje, odrzucone: false };
  if (edycjaTrwa()) odswiezWidok();
}

export function mountFileEditor(t) {
  const ed = app.edycja;
  const klucz = t && t.widok === "edycja" ? t.serwer + "|" + t.sciezka : null;
  const gotowe = !!(klucz && ed.dane && ed.klucz === klucz && ed.stanPliku && !ed.dane.kosz && !ed.dane.kopia && ed.stanPliku.zapis && !ed.stanPliku.blad);
  if (!gotowe) {
    if (EP.timer !== null) { clearInterval(EP.timer); EP.timer = null; EP.timerKlucz = null; }
    if (!klucz) EP.klucz = null;
    return;
  }
  if (EP.timerKlucz !== klucz) {
    if (EP.timer !== null) clearInterval(EP.timer);
    const sekundy = Math.max(5, Number(ed.stanPliku.sprawdzanie_s) || 15);
    EP.timer = setInterval(sprawdzZmianePliku, sekundy * 1000);
    EP.timerKlucz = klucz;
  }
  // Adres z `?karta=`: otwarcie z eksploratora nie ma parametru, więc dopisuje się go raz, bez nowego wpisu historii.
  if (!t.parametry || t.parametry.karta !== idKarty(t.sciezka)) zmienParametryAdresu({ karta: idKarty(t.sciezka) });
}

/* ---------- Wczytanie wersji z serwera i konflikt ---------- */
async function wczytajWersjeSerwera(t, cicho) {
  const ed = app.edycja;
  const w = await zapytaniePlikow("/api/pliki/tekst", { serwer: t.serwer, sciezka: t.sciezka }, CZAS.limitStan * 5);
  if (!w.ok) {
    ed.komunikat = { ok: false, tekst: w.blad, kopia: true };
    if (edycjaTrwa()) odswiezWidok();
    return;
  }
  ed.dane = w.dane;
  ed.tresc = w.dane.tresc;
  ed.konflikt = false;
  ed.zewn = null;
  ed.komunikat = { ok: true, tekst: cicho ? "Plik zmienił się na serwerze, więc wczytano jego nową wersję." : "Wczytano wersję z serwera." };
  if (ed.instancja) ed.instancja.edytor.ustawTresc(w.dane.tresc);
  else ed.zmienione = false;
  odswiezStanTlem(t);
  if (edycjaTrwa()) odswiezWidok();
}

/* ---------- Okno zapisu: różnice, kontrola składni, hasło, potwierdzenie ---------- */
function oknoZapisu() {
  if (EP.okno) return EP.okno;
  const okno = h("dialog", { klasa: "okno wlasciwosci-okno", id: "file-save-dialog", "aria-labelledby": "file-save-title" });
  document.body.appendChild(okno);
  okno.addEventListener("close", () => {
    // Zdarzenie zamknięcia może dotrzeć dopiero po ponownym otwarciu okna; wtedy nie wolno go wyczyścić.
    if (okno.open) return;
    EP.zapis = null;
    okno.replaceChildren();
    const przycisk = id("save-file-button");
    if (przycisk && edycjaTrwa()) przycisk.focus();
  });
  EP.okno = okno;
  return okno;
}

function zamknijOknoZapisu() {
  const okno = EP.okno;
  if (okno && okno.open) okno.close();
  EP.zapis = null;
}

function plakietkaRyzyka(poziom) {
  return h("span", { klasa: ["okno-naprawy-ryzyko", "okno-naprawy-ryzyko-" + poziom] }, ikona(poziom === "wysokie" ? "krytyczne" : "ok"), ETYKIETY_RYZYKA_ZAPISU[poziom]);
}

function trescKontroli(p) {
  const k = p.kontrola;
  if (!k) return null;
  if (k.pominieta) return h("p", { klasa: "przyciszone", klucz: "zapis-kontrola" }, k.pominieta);
  if (k.ok === false) {
    const miejsce = k.wiersz ? " w wierszu " + k.wiersz + (k.kolumna ? ", kolumna " + k.kolumna : "") : "";
    return h("p", { klasa: "pole-blad", rola: "alert", klucz: "zapis-kontrola" }, ikona("uwaga"), h("span", null, "Kontrola składni (" + (k.rodzaj || "kodowanie") + ") zgłosiła błąd" + miejsce + ": " + (k.komunikat || "niepoprawna treść") + "."));
  }
  return k.rodzaj ? h("p", { klasa: "przyciszone", klucz: "zapis-kontrola" }, ikona("ok"), " Składnia (" + k.rodzaj + ") jest poprawna.") : null;
}

function fakty(t, p) {
  const s = podsumowaniePodgladu(p);
  const wiersze = [
    ["Serwer", t.serwer],
    ["Plik", t.sciezka, "mono"],
    ["Zmiany", "+" + s.dodane + " / −" + s.usuniete + " wierszy"],
    s.rozmiary ? ["Rozmiar", s.rozmiary] : null,
    skrotSumy(p.suma_po) ? ["Suma po zapisie", skrotSumy(p.suma_po) + "… (SHA-256)", "mono"] : null,
    ["Poprzednia wersja", s.nowy ? "brak (nowy plik)" : (p.kopia_mozliwa ? "trafi do kosza" : "nie zostanie zachowana")],
  ].filter(Boolean);
  return h("dl", { klasa: "okno-fakty" }, wiersze.map((f) => [h("dt", { klucz: "fakt|" + f[0] + "|t" }, f[0]), h("dd", { klasa: f[2] === "mono" ? "mono okno-mono" : null, klucz: "fakt|" + f[0] + "|d" }, f[1])]));
}

function rysujOknoZapisu() {
  const okno = oknoZapisu();
  const z = EP.zapis;
  if (!z) return;
  const nazwa = nazwaPlikuEdytora(z.t.sciezka);
  okno.setAttribute("aria-busy", z.faza === "przygotowanie" || z.faza === "zapis" ? "true" : "false");
  const naglowek = (tytul) => h("div", { klasa: "okno-naglowek" },
    h("div", null, h("p", { klasa: "k-kicker" }, "Zapis · " + z.t.serwer), h("h2", { id: "file-save-title" }, tytul)),
    h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", onclick: anulujZapis }, ikona("zamknij")));
  const anuluj = h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: anulujZapis }, "Anuluj");
  if (z.faza === "przygotowanie") {
    okno.replaceChildren(h("div", { klasa: "okno-wnetrze" }, naglowek("Sprawdzam zmiany…"),
      h("div", { klasa: "okno-tresc" }, h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Porównuję treść z plikiem na serwerze…")),
      h("div", { klasa: "okno-stopka" }, anuluj)));
    return;
  }
  if (z.faza === "blad") {
    okno.replaceChildren(h("div", { klasa: "okno-wnetrze" }, naglowek("Nie można przygotować zapisu"),
      h("div", { klasa: "okno-tresc" }, h("p", { klasa: "pole-blad", rola: "alert" }, ikona("krytyczne"), h("span", null, z.blad))),
      h("div", { klasa: "okno-stopka" }, anuluj)));
    return;
  }
  const p = z.p;
  if (p.konflikt) {
    const usuniety = p.istnieje === false;
    okno.replaceChildren(h("div", { klasa: "okno-wnetrze", klucz: "zapis-konflikt" }, naglowek("Plik zmienił się na serwerze"),
      h("div", { klasa: "okno-tresc" },
        h("p", { klasa: "pole-blad", rola: "alert" }, ikona("uwaga"), h("span", null, usuniety
          ? "Plik " + nazwa + " został usunięty z serwera po otwarciu w edytorze."
          : "Plik " + nazwa + " zmienił się na serwerze po otwarciu w edytorze, więc zapis wstrzymano. Twoje zmiany są nadal w edytorze.")),
        h("p", null, "Możesz wczytać wersję z serwera (Twoje zmiany zostaną odrzucone) albo porównać swoją wersję z tym, co jest teraz na serwerze, i zapisać ją świadomie.")),
      h("div", { klasa: "okno-stopka" }, anuluj,
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: usuniety ? true : null, onclick: () => { zamknijOknoZapisu(); wczytajWersjeSerwera(z.t, false); } }, "Wczytaj wersję z serwera"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => pobierzLokalnie(nazwaPlikuEdytora(z.t.sciezka), z.tresc) }, "Zapisz kopię na komputerze"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny", id: "file-save-compare", onclick: () => prepareFileSave(z.t, { wersja: p.zmieniono_ns, przejeto: true }) }, "Porównaj i zapisz"))));
    const b = id("file-save-compare");
    if (b) b.focus();
    return;
  }
  const s = podsumowaniePodgladu(p);
  const poziom = ryzykoPodgladu(p);
  const haslo = wymagaHasla(p);
  const bezKopii = wymagaZgodyBezKopii(p);
  const wiersze = wierszeRoznic((p.roznice && p.roznice.tekst ? p.roznice.tekst : "").split("\n"));
  const uwagiRoznic = [];
  if (p.roznice && p.roznice.separator_przed !== p.roznice.separator_po && p.istnieje) uwagiRoznic.push("Zapis zmieni zakończenia wierszy (" + String(p.roznice.separator_przed).toUpperCase() + " → " + String(p.roznice.separator_po).toUpperCase() + ").");
  if (p.roznice && p.roznice.koniec_wiersza_przed !== p.roznice.koniec_wiersza_po && p.istnieje) uwagiRoznic.push(p.roznice.koniec_wiersza_po ? "Na końcu pliku pojawi się znak nowego wiersza." : "Z końca pliku zniknie znak nowego wiersza.");
  const przeszkoda = z.zapisuje || (bezKopii && !z.bezKopii) || (haslo && !z.haslo);
  const formularz = h("form", { id: "file-save-form", novalidate: true, autocomplete: "off", onsubmit: (e) => { e.preventDefault(); potwierdzZapis(); } },
    h("div", { klasa: "okno-tresc" },
      h("p", { klasa: "okno-pytanie-w-tresci" }, h("strong", null, p.istnieje ? "Zapisać zmiany w pliku " + nazwa + "?" : "Utworzyć plik " + nazwa + "?"), " ", plakietkaRyzyka(poziom)),
      p.zapis && p.zapis.mozliwy === false ? h("p", { klasa: "pole-blad", rola: "alert" }, ikona("uwaga"), h("span", null, p.zapis.opis)) : null,
      fakty(z.t, p),
      s.bezZmian ? h("p", { klasa: "przyciszone" }, "Treść jest taka sama jak w pliku na serwerze.") : null,
      widokRoznic({ klucz: "zapis-roznice", etykieta: "Zmiany w pliku " + nazwa, wiersze, pusty: "Bez zmian w treści." }),
      p.roznice && p.roznice.przyciete ? h("p", { klasa: "roznice-uwaga" }, "Różnice są obcięte; zapis obejmie całą treść.") : null,
      uwagiRoznic.length ? h("ul", { klasa: "okno-naprawy-lista-ostrzezen" }, uwagiRoznic.map((u, i) => h("li", { klucz: "uwaga-roznic|" + i }, ikona("uwaga"), h("span", null, u)))) : null,
      trescKontroli(p),
      z.przejeto ? h("p", { klasa: "okno-naprawy-krytyczne", rola: "alert", klucz: "zapis-przejeto" }, ikona("krytyczne"), h("span", null, "Zapis nadpisze zmiany, które ktoś wprowadził w pliku na serwerze po jego otwarciu. Poprzednia wersja z serwera trafi do kosza.")) : null,
      Array.isArray(p.ostrzezenia) && p.ostrzezenia.length ? h("ul", { klasa: "okno-naprawy-lista-ostrzezen" }, p.ostrzezenia.map((u, i) => h("li", { klucz: "ostrzezenie|" + i }, ikona("uwaga"), h("span", null, u)))) : null,
      bezKopii ? h("label", { klasa: "pole-wyboru", klucz: "file-save-no-copy" },
        h("input", { type: "checkbox", id: "file-save-no-copy", checked: z.bezKopii ? true : null, onchange: (e) => { z.bezKopii = e.target.checked; rysujOknoZapisu(); } }),
        " Zapisz bez kopii poprzedniej wersji (serwer nie ma dla niej kosza)") : null,
      haslo ? h("div", { klasa: "pole okno-naprawy-haslo", klucz: "file-save-password" },
        h("label", { for: "file-save-password" }, "Hasło Danaco Official (plik chroniony)"),
        h("input", { type: "password", id: "file-save-password", name: "haslo", autocomplete: "current-password", required: "", wartosc: z.haslo || "", oninput: (e) => { z.haslo = e.target.value; const b = id("file-save-confirm"); if (b) b.disabled = !!(z.zapisuje || (bezKopii && !z.bezKopii) || !z.haslo); } })) : null,
      z.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "zapis-blad" }, ikona("krytyczne"), h("span", { klasa: z.blad.includes("\n") ? "edytor-wielowierszowy" : null }, z.blad)) : null),
    h("div", { klasa: "okno-stopka" },
      z.zapisuje ? h("span", { klasa: "okno-odliczanie", rola: "status" }, "Zapisuję i sprawdzam sumę…") : null,
      anuluj,
      !p.token && z.blad ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", id: "file-save-again", onclick: () => prepareFileSave(z.t, { przejeto: z.przejeto, wersja: z.wersja }) }, "Sprawdź jeszcze raz") : null,
      h("button", { type: "submit", klasa: ["przycisk okno-przycisk", poziom === "wysokie" || z.przejeto ? "przycisk-niebezpieczny" : null], id: "file-save-confirm", disabled: przeszkoda || !p.token ? true : null,
        opis: "Zapisuje plik na serwerze, odkłada poprzednią wersję do kosza i sprawdza sumę po zapisie." }, z.zapisuje ? "Zapisuję…" : (p.istnieje ? "Zapisz plik" : "Utwórz plik"))));
  okno.replaceChildren(h("div", { klasa: "okno-wnetrze" }, naglowek(p.istnieje ? "Podgląd zmian przed zapisem" : "Nowy plik przed zapisem"), formularz));
  if (z.zapisuje) return;
  const pole = id(haslo ? "file-save-password" : "file-save-confirm");
  if (pole && (!z.fokus || z.fokus !== poziom + haslo)) { pole.focus(); z.fokus = poziom + haslo; }
}

function anulujZapis() {
  if (EP.zapis && EP.zapis.zapisuje) return;
  zamknijOknoZapisu();
}

/* Skrót Ctrl+S i przycisk „Zapisz”: pierwszy krok zapisu, który niczego nie zmienia. */
export async function prepareFileSave(t, opcje) {
  const ed = app.edycja;
  if (EP.zapis && EP.zapis.zapisuje) return false;
  if (ed.zapisywanie || !ed.dane || ed.dane.kosz || ed.dane.kopia || !t || t.widok !== "edycja") return false;
  if (trybOdczytu(ed.dane, ed.stanPliku).tylko) return false;
  const tresc = trescEdytora();
  ed.tresc = tresc;
  ed.konflikt = false;
  if (new Blob([tresc]).size > 2 * 1024 * 1024) {
    ed.komunikat = { ok: false, tekst: komunikatZapisu("za-duzy"), kopia: true };
    odswiezWidok();
    return false;
  }
  const o = opcje || {};
  const okno = oknoZapisu();
  EP.zapis = { t, tresc, faza: "przygotowanie", p: null, blad: null, haslo: "", bezKopii: false, zapisuje: false, przejeto: !!o.przejeto, fokus: null, poZapisie: o.poZapisie || (EP.zapis && EP.zapis.poZapisie) || null };
  ukryjDymek();
  rysujOknoZapisu();
  if (!okno.open) okno.showModal();
  const wersja = o.wersja !== undefined ? o.wersja : (ed.dane.zmieniono_ns === undefined ? null : ed.dane.zmieniono_ns);
  const bie = EP.zapis;
  const odp = await zapytaniePlikow("/api/file-editor/prepare", { serwer: t.serwer, sciezka: t.sciezka, tresc, zmieniono_ns: wersja }, CZAS.limitStan * 8);
  if (EP.zapis !== bie) return false;
  if (!odp.ok) {
    bie.faza = "blad";
    bie.blad = komunikatZapisu(odp.kod, odp.blad);
  } else {
    bie.faza = "gotowe";
    bie.p = odp.dane;
    bie.wersja = wersja;
  }
  rysujOknoZapisu();
  return odp.ok;
}

async function potwierdzZapis() {
  const z = EP.zapis;
  const ed = app.edycja;
  if (!z || z.zapisuje || !z.p || !z.p.token) return;
  const t = z.t;
  z.zapisuje = true;
  z.blad = null;
  ed.zapisywanie = true;
  rysujOknoZapisu();
  const cialo = { serwer: t.serwer, sciezka: t.sciezka, tresc: z.tresc, token: z.p.token };
  if (wymagaHasla(z.p)) cialo.haslo = z.haslo;
  if (z.bezKopii) cialo.bez_kopii = true;
  const odp = await zapytaniePlikow("/api/file-editor/save", cialo, CZAS.limitStan * 12);
  ed.zapisywanie = false;
  z.zapisuje = false;
  if (EP.zapis !== z) return;
  if (!odp.ok) {
    if (odp.kod === "plik-zmieniony") {
      zamknijOknoZapisu();
      ed.konflikt = true;
      ed.komunikat = { ok: false, tekst: komunikatZapisu("plik-zmieniony"), kopia: true };
      odswiezWidok();
      return;
    }
    z.blad = komunikatZapisu(odp.kod, odp.blad);
    if (bladHasla(odp.kod)) z.haslo = "";
    // Usługa zużywa podgląd po sprawdzeniu hasła, więc każdy inny błąd wymaga ponownego sprawdzenia zmian.
    else z.p = Object.assign({}, z.p, { token: null });
    rysujOknoZapisu();
    const pole = id("file-save-password");
    if (pole && bladHasla(odp.kod)) pole.focus();
    return;
  }
  const w = odp.dane;
  zamknijOknoZapisu();
  app.pliki.klucz = null;
  ed.dane = Object.assign({}, ed.dane, { zmieniono_ns: w.zmieniono_ns, rozmiar: w.rozmiar, nowy: false });
  ed.zewn = null;
  ed.tresc = z.tresc;
  if (ed.instancja) ed.instancja.edytor.oznaczZapisane(z.tresc);
  else ed.zmienione = trescEdytora() !== z.tresc;
  const sciezkaSzkicu = "danaco-edytor-szkic|" + t.serwer + "|" + t.sciezka;
  try { window.sessionStorage.removeItem(sciezkaSzkicu); } catch (_) { /* szkic jest tylko wygodą */ }
  ed.szkic = null;
  const skrot = skrotSumy(w.suma);
  ed.komunikat = {
    ok: w.suma_zgodna === true,
    tekst: w.suma_zgodna === true
      ? "Zapisano. Suma SHA-256 po zapisie zgodna z zatwierdzoną treścią" + (skrot ? " (" + skrot + "…)" : "") + "."
      : "Zapisano, ale suma pliku po zapisie różni się od zatwierdzonej treści: ktoś mógł zmienić plik równocześnie. Sprawdź jego zawartość.",
    zapisano: { kopia: w.kopia && w.kopia.nazwa ? w.kopia.nazwa : null, pominieta: w.kopia_pominieta === true },
  };
  odswiezStanTlem(t);
  odswiezWidok();
  if (typeof z.poZapisie === "function") z.poZapisie();
}

/* ---------- Formatowanie i walidacja JSON/YAML ---------- */
async function formatujPlik(t) {
  const ed = app.edycja;
  if (ed.formatowanie && ed.formatowanie.trwa) return;
  ed.formatowanie = { trwa: true, wynik: null };
  odswiezWidok();
  const odp = await zapytaniePlikow("/api/file-editor/format", { serwer: t.serwer, sciezka: t.sciezka, tresc: trescEdytora() }, CZAS.limitStan * 8);
  if (!edycjaTrwa()) return;
  if (!odp.ok) {
    ed.formatowanie = { trwa: false, wynik: { ok: false, tekst: odp.blad || "Nie udało się sformatować pliku.", wiersz: null } };
    odswiezWidok();
    return;
  }
  const opis = opisFormatowania(odp.dane);
  if (opis.ok && odp.dane.zmieniono) {
    const nowa = naSeparatorPliku(odp.dane.tresc, ed.separator);
    if (ed.instancja) ed.instancja.edytor.zastapTresc(nowa);
    else { ed.tresc = nowa; const pole = id("edytor-pliku"); if (pole) pole.value = nowa; ed.zmienione = true; }
  }
  ed.formatowanie = { trwa: false, wynik: opis };
  odswiezWidok();
}

function przejdzDoWiersza(numer) {
  const ed = app.edycja;
  if (!ed.instancja || !numer) return;
  const edytor = ed.instancja.edytor;
  edytor.przejdzDoWiersza();
  const cien = ed.instancja.edytor.element.querySelector(".edytor-miejsce");
  const korzen = cien && cien.shadowRoot;
  const pole = korzen && korzen.querySelector("input[name=line]");
  if (!pole) return;
  pole.value = String(numer);
  if (pole.form && typeof pole.form.requestSubmit === "function") pole.form.requestSubmit();
  edytor.fokus();
}

/* ---------- Karty otwartych plików ---------- */
function zamknijKarte(t, sciezka) {
  const serwer = t.serwer;
  const karty = kartyTrasy(t);
  const aktywna = sciezka === t.sciezka;
  const nastepna = kartaPoZamknieciu(karty, sciezka);
  const bez = usunKarte(karty, sciezka);
  const cel = nastepna ? adresKarty(serwer, nastepna) : adresPlikow(serwer, katalogPlikuEdytora(sciezka));
  const poZamknieciu = () => {
    zapiszKarty(magazynKart(), serwer, bez);
    try { window.sessionStorage.removeItem("danaco-edytor-szkic|" + serwer + "|" + sciezka); } catch (_) { /* jak wyżej */ }
    if (aktywna) location.hash = cel;
    else odswiezWidok();
  };
  if (aktywna) {
    if (app.edycja.zmienione) {
      zapytajOWyjscieZEdytora(cel);
      // „Odrzuć” i „Zapisz i wyjdź” kończą na tej karcie; jej wpis znika z listy po opuszczeniu edytora.
      zapiszKarty(magazynKart(), serwer, bez);
      return;
    }
    poZamknieciu();
    return;
  }
  let szkic = null;
  try { szkic = window.sessionStorage.getItem("danaco-edytor-szkic|" + serwer + "|" + sciezka); } catch (_) { szkic = null; }
  if (!szkic) { poZamknieciu(); return; }
  pytajOdrzuceniaKarty(t, sciezka, poZamknieciu);
}

function pytajOdrzuceniaKarty(t, sciezka, dalej) {
  const okno = oknoZapisu();
  EP.pytanie = dalej;
  const nazwa = nazwaPlikuEdytora(sciezka);
  okno.replaceChildren(h("div", { klasa: "okno-wnetrze" },
    h("div", { klasa: "okno-naglowek" }, h("div", null, h("p", { klasa: "k-kicker" }, "Edytor"), h("h2", { id: "file-save-title" }, "Odrzucić niezapisane zmiany?")),
      h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", onclick: () => okno.close() }, ikona("zamknij"))),
    h("div", { klasa: "okno-tresc" }, h("p", { klasa: "okno-pytanie-w-tresci" }, "Karta pliku " + nazwa + " ma niezapisane zmiany. Zamknięcie ją odrzuci.")),
    h("div", { klasa: "okno-stopka" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => okno.close() }, "Zachowaj kartę"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny", id: "tab-discard", onclick: () => { const f = EP.pytanie; EP.pytanie = null; okno.close(); if (f) f(); } }, "Odrzuć zmiany"))));
  EP.zapis = null;
  if (!okno.open) okno.showModal();
  const b = id("tab-discard");
  if (b) b.focus();
}

function pasekKart(t, karty) {
  return h("nav", { klasa: "file-editor-tabs", "aria-label": "Otwarte pliki", klucz: "file-editor-tabs" },
    h("ul", { klasa: "file-editor-tab-list" }, karty.map((k) => {
      const aktywna = k.sciezka === t.sciezka;
      const nazwa = nazwaPlikuEdytora(k.sciezka);
      let szkic = false;
      if (!aktywna) { try { szkic = !!window.sessionStorage.getItem("danaco-edytor-szkic|" + t.serwer + "|" + k.sciezka); } catch (_) { szkic = false; } }
      const niezapisana = aktywna ? !!app.edycja.zmienione : szkic;
      return h("li", { klasa: ["file-editor-tab", aktywna ? "file-editor-tab-active" : null], klucz: "karta|" + k.sciezka },
        h("a", { href: adresKarty(t.serwer, k.sciezka), "aria-current": aktywna ? "page" : null, "data-tab": idKarty(k.sciezka), opis: k.sciezka },
          h("span", { klasa: "file-editor-tab-name" }, nazwa), niezapisana ? h("span", { klasa: "file-editor-tab-dot", "aria-hidden": "true" }, "●") : null,
          niezapisana ? h("span", { klasa: "tylko-czytnik" }, " (niezapisane zmiany)") : null),
        h("button", { type: "button", klasa: "file-editor-tab-close", "aria-label": "Zamknij kartę " + nazwa, opis: "Zamyka kartę " + nazwa + ".", onclick: () => zamknijKarte(t, k.sciezka) }, ikona("zamknij")));
    })));
}

/* ---------- Widok ---------- */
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
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (!tylkoOdczyt) prepareFileSave(t); }
        else if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); e.target.setRangeText("\t", e.target.selectionStart, e.target.selectionEnd, "end"); ed.tresc = e.target.value; if (!ed.zmienione) { ed.zmienione = true; odswiezWidok(); } }
      } }));
}

function plakietkaEdytora(tekst, klasa, opis) {
  return h("span", { klasa: ["file-editor-badge", klasa], opis: opis || null }, tekst);
}

function komunikatyEdycji(t, ed, tryb, nazwa) {
  const wynik = [];
  if (ed.komunikat) {
    const k = ed.komunikat;
    wynik.push(h("div", null,
      h("p", { klasa: k.ok ? "okno-sukces" : "pole-blad", rola: k.ok ? "status" : "alert" }, ikona(k.ok ? "ok" : "krytyczne"), h("span", { klasa: k.tekst.includes("\n") ? "edytor-wielowierszowy" : null }, k.tekst)),
      k.zapisano && k.zapisano.kopia ? h("p", { klasa: "przyciszone" }, "Poprzednia wersja jest w koszu jako ", h("code", null, k.zapisano.kopia), ". ", h("a", { href: adresObszaru(t.serwer, "kosz") }, "Otwórz kosz"), ".") : null,
      k.zapisano && k.zapisano.pominieta ? h("p", { klasa: "przyciszone" }, "Zapisano bez kopii poprzedniej wersji (za zgodą).") : null,
      k.zapisano ? h("p", { klasa: "przycisk-rzad" }, h("a", { klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresWlasciwosci(t.serwer, katalogPlikuEdytora(t.sciezka), nazwa) }, "Historia pliku")) : null,
      k.kopia ? h("p", { klasa: "przycisk-rzad" },
        ed.konflikt ? [
          h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", onclick: () => prepareFileSave(t) }, "Porównaj i nadpisz"),
          h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => wczytajWersjeSerwera(t, false) }, "Wczytaj wersję z serwera")] : null,
        h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzLokalnie(nazwa, trescEdytora()) }, "Zapisz kopię na komputerze")) : null));
  }
  if (ed.zewn && !ed.zewn.odrzucone) {
    const opis = opisZmianyNaDysku({ istnieje: ed.zewn.istnieje }, ed.zmienione);
    wynik.push(komunikat("uwaga", opis.tekst, h("p", { klasa: "przycisk-rzad" },
      ed.zewn.istnieje ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => wczytajWersjeSerwera(t, false) }, "Wczytaj wersję z serwera") : null,
      h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { ed.zewn.odrzucone = true; odswiezWidok(); } }, "Zachowaj moje zmiany"))));
  }
  if (tryb.tylko && tryb.opis) wynik.push(komunikat("info", tryb.opis));
  if (!tryb.tylko && ed.stanPliku && ed.stanPliku.ochrona) wynik.push(komunikat("uwaga", "Plik chroniony: zapis wymaga ponownego podania hasła Danaco Official."));
  if (!tryb.tylko && ed.dane.krytyczny) wynik.push(komunikat("uwaga", "Plik krytyczny dla serwera. Okno zapisu opisze skutek, a zmiana przechodzi sprawdzenie programem narzędziowym."));
  if (ed.separator === "mieszane" && !tryb.tylko) wynik.push(komunikat("uwaga", "Plik ma mieszane zakończenia wierszy. Zapis ujednolici je do LF i pokaże to w podglądzie."));
  if (ed.formatowanie && ed.formatowanie.wynik) {
    const f = ed.formatowanie.wynik;
    wynik.push(h("div", null,
      h("p", { klasa: f.ok ? "okno-sukces" : "pole-blad", rola: f.ok ? "status" : "alert" }, ikona(f.ok ? "ok" : "krytyczne"), h("span", null, f.tekst)),
      f.wiersz ? h("p", { klasa: "przycisk-rzad" }, h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => przejdzDoWiersza(f.wiersz) }, "Przejdź do wiersza " + f.wiersz)) : null));
  }
  return wynik;
}

function zaplanujPrzywroceniaSzkicu(t, ed, tryb) {
  if (!ed.szkic || tryb.tylko || !(ed.pakiet === "blad" || ed.instancja)) return null;
  if (!ed.szkic.rozni && ed.szkic.karta) {
    if (!EP.przywracanie) {
      EP.przywracanie = true;
      queueMicrotask(() => {
        EP.przywracanie = false;
        if (!app.edycja.szkic || !edycjaTrwa()) return;
        przywrocSzkic(t);
        app.edycja.komunikat = { ok: true, tekst: "Przywrócono niezapisane zmiany z tej karty. Zapisz je albo odrzuć." };
        odswiezWidok();
      });
    }
    return null;
  }
  return komunikat("info", "Są niezapisane zmiany z poprzedniego otwarcia tego pliku." + (ed.szkic.rozni ? " Plik zmienił się na serwerze od zapisania szkicu." : ""),
    h("p", { klasa: "przycisk-rzad" },
      h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-maly", onclick: () => przywrocSzkic(t) }, "Przywróć szkic"),
      h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => odrzucSzkic(t) }, "Odrzuć szkic")));
}

export function fileEditorView(t) {
  const ed = app.edycja;
  const klucz = t.serwer + "|" + t.sciezka;
  const katalog = rodzicSciezki(t.sciezka);
  const nazwa = t.sciezka.slice(katalog === "/" ? 1 : katalog.length + 1);
  const baza = { tytul: nazwa + " · " + t.serwer, kicker: t.serwer + " · " + katalog, h1: nazwa, lead: null };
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
  // Karty: otwarty plik dołącza do listy tej sesji; stan pliku (możliwość zapisu, ochrona) jest pobierany raz na plik.
  const karty = dodajKarte(kartyTrasy(t), t.sciezka, t.sciezka);
  zapiszKarty(magazynKart(), t.serwer, karty);
  if (EP.klucz !== klucz) {
    EP.klucz = klucz;
    Object.assign(ed, { stanPliku: undefined, zewn: null, formatowanie: null });
    EP.pobieranieStanu = null;
  }
  if (ed.stanPliku === undefined) {
    if (ed.dane.kosz || ed.dane.kopia) ed.stanPliku = { zapis: { mozliwy: false, powod: ed.dane.kosz ? "kosz" : "kopia", opis: null }, wymaga_hasla: false };
    else if (EP.pobieranieStanu !== ed.klucz) pobierzStanEdytora(t);
  }
  if (ed.stanPliku === undefined) {
    return Object.assign(baza, { tresc: [pasekKart(t, karty), h("p", { klasa: "ladowanie", rola: "status", klucz: "ladowanie-stanu" }, h("span", { klasa: "ladowanie-kolko" }), "Sprawdzam plik na serwerze…")] });
  }
  const tryb = trybOdczytu(ed.dane, ed.stanPliku);
  if (ed.pakiet === null) {
    ed.pakiet = "laduje";
    zaladujPakietEdytora().then((ok) => { ed.pakiet = ok ? "gotowy" : "blad"; if (edycjaTrwa()) odswiezWidok(); });
  }
  const szkic = zaplanujPrzywroceniaSzkicu(t, ed, tryb);
  let pole;
  if (ed.pakiet === "gotowy") pole = h("div", { id: "edytor-gospodarz", klasa: "edytor-gospodarz", klucz: "edytor-gospodarz|" + klucz, "data-bez-dzieci": "" });
  else if (ed.pakiet === "blad") pole = h("div", { klucz: "edytor-awaryjny|" + klucz }, komunikat("uwaga", "Edytor kodu się nie wczytał, więc działa prosty edytor tekstu."), awaryjnePoleEdycji(t, klucz, nazwa, tryb.tylko));
  else pole = h("p", { klasa: "ladowanie", rola: "status", klucz: "ladowanie-edytora" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję edytor…");
  const rodzaj = rodzajFormatowania(t.sciezka);
  const chroniony = !!(ed.stanPliku && ed.stanPliku.ochrona);
  const zapisuje = !!(ed.zapisywanie || (EP.zapis && EP.zapis.faza === "przygotowanie"));
  return Object.assign(baza, {
    tresc: [h("div", { klasa: "blok edycja-pliku", klucz: "edycja|" + klucz },
      pasekKart(t, karty),
      h("div", { klasa: "eksplorator-pasek", klucz: "pasek-edycji" },
        h("span", { klasa: "przyciszone" }, ed.dane.nowy ? "Nowy plik" : bajty(ed.dane.rozmiar), ed.zmienione ? [" · ", h("span", { klasa: "edytor-niezapisane" }, "niezapisane zmiany")] : null,
          tryb.tylko ? [" · ", plakietkaEdytora("Tylko do odczytu", "file-editor-badge-readonly", tryb.opis)] : null,
          chroniony && !tryb.tylko ? [" · ", plakietkaEdytora("Chroniony hasłem", "file-editor-badge-protected", "Zapis tego pliku wymaga ponownego podania hasła.")] : null),
        h("span", { klasa: "przycisk-rzad" },
          tryb.tylko ? null : h("button", { type: "button", id: "save-file-button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-maly", disabled: zapisuje ? true : null, opis: "Pokazuje różnice i prosi o potwierdzenie zapisu na serwerze (Ctrl+S).", onclick: () => prepareFileSave(t) }, zapisuje ? "Sprawdzam…" : "Zapisz"),
          !tryb.tylko && rodzaj ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", id: "format-file-button", disabled: ed.formatowanie && ed.formatowanie.trwa ? true : null,
            opis: "Formatuje i sprawdza składnię pliku " + rodzaj.toUpperCase() + "; zmianę można cofnąć.", onclick: () => formatujPlik(t) }, "Formatuj") : null,
          ed.dane.kopia ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-maly", klucz: "przywroc-pliku", onclick: () => otworzPrzywracanie(t.serwer, t.sciezka, ed.dane.kopia) }, "Przywróć") : null,
          ed.dane.kopia ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "porownaj-pliku", onclick: () => otworzPrzywracanie(t.serwer, t.sciezka, ed.dane.kopia, { porownanie: true }) }, "Porównaj z obecną") : null,
          !ed.dane.nowy ? h("button", { type: "button", klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzPlik(t.serwer, t.sciezka) }, "Pobierz") : null,
          !ed.dane.nowy ? h("a", { klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "wlasciwosci-pliku", href: adresWlasciwosci(t.serwer, katalog, nazwa) }, "Właściwości") : null,
          h("a", { klasa: "przycisk edytor-przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresPlikow(t.serwer, katalog) }, "Zamknij"))),
      ed.dane.kopia ? infoKopia(t.serwer, ed.dane.kopia) : ed.dane.kosz ? komunikat("info", "To jest kosz, tylko do odczytu. Żeby zmienić plik, najpierw przywróć go.", h("p", null, h("a", { href: adresObszaru(t.serwer, "kosz") }, "Wróć do kosza"))) : null,
      szkic ? h("div", { klucz: "szkic-edycji" }, szkic) : null,
      komunikatyEdycji(t, ed, tryb, nazwa).map((k, i) => h("div", { klucz: "komunikat-edycji|" + i }, k)),
      pole)],
  });
}
