import { CZAS, app } from "../../wspolne/stale.js";
import { pobierz, tekstLub } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { adresPlikow, adresPulpitu, adresSerwera } from "../../wspolne/trasy.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { kolejnoscSerwerow, wylaczony } from "../../wspolne/serwery.js";
import { adresTerminala, terminalSerwera } from "../terminal/terminal.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { cyklTeraz, zadanieJson } from "../../wspolne/komunikacja.js";

/* ---------- Dodawanie i usuwanie serwerów ---------- */
const ETAPY_DODAWANIA = [
  { id: "dostep", tekst: "Sprawdzenie dostępu" },
  { id: "instalacja", tekst: "Instalacja programu diagnostyki" },
  { id: "polaczenie", tekst: "Pierwszy odczyt stanu" },
];

export function moznaZmieniacSerwery() {
  return app.tryb === "na-zywo" && !!app.stan && app.stan.zrodlo === app.stan.serwer_akcji;
}

async function pobierzDodawanie() {
  const sw = app.serwery;
  clearTimeout(sw.czasomierz);
  if (!app.sesja || !app.adres) return;
  const r = await zadanieJson(app.adres, "/api/serwery/dodawanie", { limit: CZAS.limitStan });
  sw.pobrano = true;
  if (r.siec && r.dane && r.dane.ok === true) {
    const poprzedni = sw.dodawanie;
    sw.dodawanie = r.dane.dodawanie;
    if (sw.dodawanie && sw.dodawanie.wynik === "ok" && (!poprzedni || poprzedni.wynik !== "ok")) cyklTeraz();
  }
  if (sw.dodawanie && sw.dodawanie.wynik === "trwa") sw.czasomierz = setTimeout(pobierzDodawanie, 2000);
  if (app.trasa && app.trasa.widok === "dodaj-serwer") odswiezWidok();
}

async function dodajSerwer() {
  const sw = app.serwery;
  const f = sw.formularz;
  if (sw.zajete) return;
  if (!(f.nazwa || "").trim() || !(f.adres || "").trim()) { sw.blad = "Wpisz nazwę i adres serwera."; odswiezWidok(); return; }
  sw.zajete = true;
  sw.blad = null;
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/serwery/dodaj", { metoda: "POST", cialo: { nazwa: f.nazwa.trim(), adres: f.adres.trim(), konto: (f.konto || "danaco-official").trim() }, limit: CZAS.limitAkcja });
  sw.zajete = false;
  if (r.siec && r.dane && r.dane.ok === true) {
    sw.dodawanie = r.dane.dodawanie;
    pobierzDodawanie();
    return;
  }
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
  sw.blad = bladZOdpowiedzi(r).komunikat;
  odswiezWidok();
}

function nowyFormularzSerwera() {
  const sw = app.serwery;
  sw.dodawanie = null;
  sw.blad = null;
  sw.formularz = { konto: "danaco-official" };
  odswiezWidok();
}

function poleSerwera(etykieta, pole, autouzupelnianie) {
  const f = app.serwery.formularz;
  return h("div", { klasa: "pole", klucz: "serwer-nowy|pole|" + pole },
    h("label", { for: "serwer-nowy-" + pole }, etykieta),
    h("input", { id: "serwer-nowy-" + pole, type: "text", klucz: "serwer-nowy|wejscie|" + pole, autocomplete: autouzupelnianie, spellcheck: "false",
      autocapitalize: "off", wartosc: f[pole] || "", oninput: (e) => { f[pole] = e.target.value; } }));
}

function postepDodawania(d) {
  const biezacy = ETAPY_DODAWANIA.findIndex((e) => e.id === d.etap);
  return h("ol", { klasa: "serwery-dodawanie-postep", klucz: "serwer-nowy|postep" }, ETAPY_DODAWANIA.map((e, i) => {
    let stan = "czeka";
    if (d.wynik === "ok" || i < biezacy) stan = "zrobione";
    else if (i === biezacy) stan = d.wynik === "blad" ? "blad" : "trwa";
    return h("li", { klasa: ["serwery-dodawanie-etap", "serwery-dodawanie-etap-" + stan], klucz: "serwer-nowy|etap|" + e.id, "aria-current": stan === "trwa" ? "step" : null },
      stan === "trwa" ? h("span", { klasa: "ladowanie-kolko serwery-dodawanie-kreci" }) : ikona(stan === "zrobione" ? "ok" : stan === "blad" ? "krytyczne" : "neutralna"),
      h("span", null, e.tekst));
  }));
}

export function widokDodajSerwer() {
  const sw = app.serwery;
  if (!sw.pobrano) pobierzDodawanie();
  const naglowek = { tytul: "Dodaj serwer", kicker: "Program", h1: "Dodaj serwer", lead: null };
  if (!moznaZmieniacSerwery()) {
    return Object.assign(naglowek, { tresc: [komunikat("info", "Serwery można dodawać, gdy strona ma połączenie z usługą diagnostyki.")] });
  }
  const d = sw.dodawanie;
  if (d) {
    const sukces = d.wynik === "ok";
    const blad = d.wynik === "blad";
    const wDanych = sukces && kolejnoscSerwerow().includes(d.nazwa);
    return Object.assign(naglowek, {
      tresc: [blok({ klucz: "dodawanie", tytul: d.nazwa + " · " + d.konto + "@" + d.adres, klasaTytulu: "k-tytul-karty" },
        postepDodawania(d),
        sukces ? h("p", { klasa: "okno-sukces", rola: "status", klucz: "serwer-nowy|ok" }, ikona("ok"), h("span", null, "Serwer " + d.nazwa + " dodany.")) : null,
        blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "serwer-nowy|blad" }, ikona("krytyczne"), h("span", null, tekstLub(d.komunikat, "Nie udało się dodać serwera."))) : null,
        blad && sw.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "serwer-nowy|blad-ponowienia" }, ikona("krytyczne"), h("span", null, sw.blad)) : null,
        blad && d.klucz_publiczny ? h("div", { klasa: "serwery-dodawanie-klucz-publiczny", klucz: "serwer-nowy|klucz" },
          h("p", { klasa: "przyciszone" }, "Plik ~/.ssh/authorized_keys konta " + d.konto + " na serwerze " + d.adres + ":"),
          h("pre", { klucz: "serwer-nowy|klucz-tresc" }, d.klucz_publiczny),
          h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "serwer-nowy|kopiuj",
            onclick: (e) => {
              const przycisk = e.currentTarget;
              if (!navigator.clipboard || !navigator.clipboard.writeText) { przycisk.textContent = "Zaznacz i skopiuj ręcznie"; return; }
              navigator.clipboard.writeText(d.klucz_publiczny).then(() => { przycisk.textContent = "Skopiowano"; }, () => { przycisk.textContent = "Zaznacz i skopiuj ręcznie"; });
            } }, "Kopiuj klucz")) : null,
        h("p", { klasa: "przycisk-rzad", klucz: "serwer-nowy|przyciski" },
          wDanych ? h("a", { klasa: "przycisk okno-przycisk", href: adresSerwera(d.nazwa), klucz: "serwer-nowy|otworz" }, "Otwórz serwer") : null,
          blad ? h("button", { type: "button", klasa: "przycisk okno-przycisk", klucz: "serwer-nowy|ponow", disabled: sw.zajete ? true : null,
            onclick: () => { sw.formularz = { nazwa: d.nazwa, adres: d.adres, konto: d.konto }; dodajSerwer(); } }, "Spróbuj ponownie") : null,
          d.wynik !== "trwa" ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "serwer-nowy|nowy", onclick: () => nowyFormularzSerwera() }, blad ? "Zmień dane" : "Dodaj kolejny serwer") : null))],
    });
  }
  const formularz = h("form", { klasa: "profil-formularz-profilu", klucz: "serwer-nowy|form", novalidate: true, onsubmit: (e) => { e.preventDefault(); dodajSerwer(); } },
    poleSerwera("Nazwa", "nazwa", "off"),
    poleSerwera("Adres IP", "adres", "off"),
    poleSerwera("Konto SSH", "konto", "username"),
    sw.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "serwer-nowy|blad-formularza" }, ikona("krytyczne"), h("span", null, sw.blad)) : null,
    h("p", null, h("button", { type: "submit", klasa: "przycisk okno-przycisk", klucz: "serwer-nowy|dodaj", disabled: sw.zajete ? true : null }, sw.zajete ? "Chwileczkę…" : "Dodaj serwer")));
  return Object.assign(naglowek, { tresc: [blok({ klucz: "dodawanie-formularz" }, formularz)] });
}

async function usunSerwer(nazwa, tylkoLista) {
  const sw = app.serwery;
  if (sw.zajete) return;
  sw.zajete = true;
  sw.bladUsuwania = null;
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/serwery/usun", { metoda: "POST", cialo: { nazwa, tylko_lista: !!tylkoLista }, limit: CZAS.limitAkcja });
  sw.zajete = false;
  if (r.siec && r.dane && r.dane.ok === true) {
    sw.usuwany = null;
    if (app.stan && app.stan.serwery) delete app.stan.serwery[nazwa];
    if (app.stan && Array.isArray(app.stan.kolejnosc)) app.stan.kolejnosc = app.stan.kolejnosc.filter((n) => n !== nazwa);
    location.hash = adresPulpitu();
    cyklTeraz();
    return;
  }
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
  sw.bladUsuwania = { tekst: bladZOdpowiedzi(r).komunikat, moznaZListy: !tylkoLista && !!(r.dane && r.dane.kod === "odinstalowanie-nieudane") };
  odswiezWidok();
}

async function przelaczWylaczenie(nazwa, wylacz) {
  const sw = app.serwery;
  if (sw.zajete) return;
  sw.zajete = true;
  sw.bladUsuwania = null;
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/serwery/wylacz", { metoda: "POST", cialo: { nazwa, wylaczony: wylacz }, limit: CZAS.limitAkcja });
  sw.zajete = false;
  if (r.siec && r.dane && r.dane.ok === true) { cyklTeraz(); return; }
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
  sw.bladUsuwania = { tekst: bladZOdpowiedzi(r).komunikat, moznaZListy: false };
  odswiezWidok();
}

/* Akcje strony serwera dla szkieletu strony: główna „Pliki”; w menu „Więcej ▾” Terminal, wyłączenie kontroli i — czerwone — usunięcie serwera. Usunięcie nie ma jeszcze akcji
   okna potwierdzenia po stronie usługi (osobne zapytanie /api/serwery/usun), więc potwierdza je wiersz `notice` nad treścią strony; błędy też. */
export function akcjeSerwera(nazwa) {
  const sw = app.serwery;
  if (!moznaZmieniacSerwery()) return { actions: {}, notice: null };
  const filesAction = { id: "files", label: "Pliki", ikona: "katalog", href: adresPlikow(nazwa, "/"), opis: "Otwiera eksplorator plików serwera " + nazwa + "." };
  const openTerminal = terminalSerwera(nazwa);
  const terminalItem = { id: "terminal", label: openTerminal && !openTerminal.zakonczony ? "Terminal (otwarty)" : "Terminal", href: adresTerminala(nazwa),
    opis: "Otwiera terminal na serwerze " + nazwa + " (konto z ekranu Dostępy) i samouczek podstawowych poleceń." };
  if (nazwa === app.stan.zrodlo || nazwa === app.stan.serwer_akcji) return { actions: { main: filesAction, more: [terminalItem] }, notice: null };
  const jestWylaczony = wylaczony(pobierz(app.stan, "serwery", nazwa));
  const toggleItem = { id: "toggle-monitoring", label: jestWylaczony ? "Włącz kontrolę" : "Oznacz jako wyłączony", disabled: !!sw.zajete,
    opis: jestWylaczony ? "Diagnostyka znów będzie sprawdzać ten serwer." : "Serwer zostaje na liście, ale diagnostyka go nie sprawdza i nie zgłasza alarmów.", onclick: () => przelaczWylaczenie(nazwa, !jestWylaczony) };
  const removeItem = { id: "remove-server", label: "Usuń serwer", danger: true, opis: "Usuwa serwer z listy; potwierdzenie pokaże skutki.", onclick: () => { sw.usuwany = nazwa; sw.bladUsuwania = null; odswiezWidok(); } };
  const actions = { main: jestWylaczony ? null : filesAction, more: [jestWylaczony ? null : terminalItem, toggleItem, removeItem] };
  if (sw.usuwany !== nazwa) {
    return { actions, notice: sw.bladUsuwania ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "wylacz-serwer-blad" }, ikona("krytyczne"), h("span", null, sw.bladUsuwania.tekst)) : null };
  }
  const confirmRow = h("span", { klasa: "przycisk-rzad", klucz: "usun-serwer-potwierdz|" + nazwa },
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: sw.zajete ? true : null, onclick: () => usunSerwer(nazwa, jestWylaczony),
      opis: jestWylaczony ? "Zdejmuje wyłączony serwer z listy." : "Usuwa program diagnostyki z serwera " + nazwa + " i zdejmuje serwer z listy." }, sw.zajete ? "Usuwam…" : (jestWylaczony ? "Usuń " + nazwa + " z listy" : "Usuń " + nazwa)),
    sw.bladUsuwania && sw.bladUsuwania.moznaZListy ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: sw.zajete ? true : null,
      onclick: () => usunSerwer(nazwa, true) }, "Usuń tylko z listy") : null,
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => { sw.usuwany = null; sw.bladUsuwania = null; odswiezWidok(); } }, "Anuluj"));
  return { actions, notice: h("div", { klasa: "serwery-dodawanie-usuwanie", klucz: "usun-serwer-notice" }, confirmRow,
    sw.bladUsuwania ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "usun-serwer-blad" }, ikona("krytyczne"), h("span", null, sw.bladUsuwania.tekst)) : null) };
}
