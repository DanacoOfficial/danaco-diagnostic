import { CZAS, app } from "../../wspolne/stale.js";
import { dataGodzina, tablica } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresPulpitu } from "../../wspolne/trasy.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { blokTelefon, pobierzTelefon } from "../telefon/telefon.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { kluczeDostepuWPrzegladarce, pochodzenieKlucza, wylogujLokalnie, zarejestrujUrzadzenie } from "../logowanie/logowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";

function poleProfilu(etykieta, pole, typ, autouzupelnianie) {
  const f = app.profil.formularz;
  return h("div", { klasa: "pole", klucz: "profil|pole|" + pole },
    h("label", { for: "profil-" + pole }, etykieta),
    h("input", {
      id: "profil-" + pole, type: typ, klucz: "profil|wejscie|" + pole, autocomplete: autouzupelnianie, wartosc: f[pole] || "",
      inputmode: pole === "kod" ? "numeric" : null, oninput: (e) => { f[pole] = e.target.value; },
    }));
}

export function komunikatProfilu(sekcja) {
  const k = app.profil.komunikaty[sekcja];
  return k ? h("p", { klasa: k.ok ? "okno-sukces" : "pole-blad", rola: k.ok ? "status" : "alert", klucz: "profil|komunikat|" + sekcja }, ikona(k.ok ? "ok" : "krytyczne"), h("span", null, k.tekst)) : null;
}

/* Napis na przycisku w czasie pracy: od pierwszego słowa napisu przycisku („Zmień hasło” → „Zmieniam…”), a gdy go nie ma — „Zapisuję…”. */
const PRACA_PRZYCISKU = {
  "Zapisz": "Zapisuję…", "Zmień": "Zmieniam…", "Wyślij": "Wysyłam…", "Dodaj": "Dodaję…", "Usuń": "Usuwam…", "Wyloguj": "Wylogowuję…",
  "Włącz": "Włączam…", "Zainstaluj": "Instaluję…",
};

export function przyciskProfilu(sekcja, tekst, dzialanie, o) {
  const zajete = app.profil.zajete === sekcja || app.telefon.zajete === sekcja;
  return h("button", {
    type: o && o.submit ? "submit" : "button", klasa: ["przycisk okno-przycisk", o && o.obrys ? "przycisk-obrys" : null, o && o.maly ? "przycisk-maly" : null],
    klucz: "profil|przycisk|" + sekcja + "|" + tekst, disabled: zajete ? true : null, opis: (o && o.opis) || null,
    onclick: o && o.submit ? null : () => { dzialanie(); },
  }, zajete ? (PRACA_PRZYCISKU[tekst.split(" ")[0]] || "Zapisuję…") : tekst);
}

async function pobierzProfil(sila) {
  const pr = app.profil;
  if (!app.sesja || !app.adres || pr.trwa || (!sila && pr.dane && Date.now() - pr.pobrano < 30000)) return;
  pr.trwa = true;
  const r = await zadanieJson(app.adres, "/api/profil", { limit: CZAS.limitStan });
  pr.trwa = false;
  if (r.siec && r.dane && r.dane.ok === true) { pr.dane = r.dane; pr.blad = null; pr.pobrano = Date.now(); }
  else pr.blad = bladZOdpowiedzi(r).komunikat;
  if (app.trasa && app.trasa.widok === "profil") odswiezWidok();
}

export async function dzialanieProfilu(sekcja, sciezka, cialo, poSukcesie) {
  const pr = app.profil;
  if (pr.zajete) return null;
  pr.zajete = sekcja;
  pr.komunikaty[sekcja] = null;
  odswiezWidok();
  const r = await zadanieJson(app.adres, sciezka, { metoda: "POST", cialo, limit: CZAS.limitAkcja });
  pr.zajete = null;
  if (r.siec && r.dane && r.dane.ok === true) {
    const tekst = poSukcesie ? poSukcesie(r.dane) : null;
    if (tekst) pr.komunikaty[sekcja] = { ok: true, tekst };
    await pobierzProfil(true);
    odswiezWidok();
    return r.dane;
  }
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return null; }
  pr.komunikaty[sekcja] = { ok: false, tekst: bladZOdpowiedzi(r).komunikat };
  odswiezWidok();
  return null;
}

function zmienHasloWProfilu() {
  const f = app.profil.formularz;
  if (!f.obecne || !f.nowe) { app.profil.komunikaty.haslo = { ok: false, tekst: "Wpisz obecne i nowe hasło." }; odswiezWidok(); return; }
  if (f.nowe !== f.powtorz) { app.profil.komunikaty.haslo = { ok: false, tekst: "Nowe hasło i jego powtórzenie się różnią." }; odswiezWidok(); return; }
  dzialanieProfilu("haslo", "/api/profil/haslo", { obecne: f.obecne, nowe: f.nowe }, () => {
    f.obecne = ""; f.nowe = ""; f.powtorz = "";
    return "Hasło zmienione. Obowiązuje też w sesjach Claude; inne urządzenia zostały wylogowane.";
  });
}

/* Wielkość tekstu całej strony: ustawienie tej przeglądarki (wszystkie rozmiary w stylach są w rem, więc skalują się razem). */
const KLUCZ_WIELKOSCI_TEKSTU = "danaco-diagnostic-wielkosc-tekstu";
const WIELKOSCI_TEKSTU = [["90", "Mniejszy (90%)"], ["100", "Standardowy (100%)"], ["112.5", "Większy (112,5%)"], ["125", "Duży (125%)"], ["137.5", "Bardzo duży (137,5%)"]];

function wielkoscTekstu() {
  try { const w = localStorage.getItem(KLUCZ_WIELKOSCI_TEKSTU); if (WIELKOSCI_TEKSTU.some(([v]) => v === w)) return w; } catch (_) { /* bez pamięci przeglądarki */ }
  return "100";
}

export function zastosujWielkoscTekstu(wartosc) {
  const w = wartosc || wielkoscTekstu();
  document.documentElement.style.fontSize = w === "100" ? "" : w + "%";
  if (wartosc) { try { localStorage.setItem(KLUCZ_WIELKOSCI_TEKSTU, wartosc); } catch (_) { /* bez pamięci przeglądarki */ } }
}
zastosujWielkoscTekstu();

function blokWygladu() {
  const biezaca = wielkoscTekstu();
  return blok({ klucz: "profil-wyglad", tytul: "Wygląd" },
    h("div", { klasa: "profil-formularz-profilu", klucz: "profil|form|wyglad" },
      h("label", { for: "profil-wielkosc-tekstu" }, "Wielkość tekstu"),
      h("select", { id: "profil-wielkosc-tekstu", klucz: "profil|wielkosc-tekstu", "aria-describedby": "profil-wielkosc-tekstu-opis",
        onchange: (e) => { zastosujWielkoscTekstu(e.target.value); odswiezWidok(); } },
        WIELKOSCI_TEKSTU.map(([v, opis]) => h("option", { value: v, selected: v === biezaca ? true : null, klucz: "wt|" + v }, opis))),
      h("p", { klasa: "przyciszone", id: "profil-wielkosc-tekstu-opis" }, "Powiększa albo zmniejsza cały tekst strony i okna asystenta. Działa od razu i zostaje zapamiętane w tej przeglądarce.")));
}

export function widokProfil() {
  const pr = app.profil;
  pobierzProfil(false);
  pobierzTelefon(false);
  const d = pr.dane;
  const f = pr.formularz;
  const naglowek = { tytul: "Profil", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Profil" }], kicker: "Właściciel", h1: "Profil", lead: null };
  if (!d) {
    return Object.assign(naglowek, { tresc: [pr.blad ? komunikat("krytyczne", pr.blad) : h("p", { klasa: "ladowanie", rola: "status", klucz: "profil|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję profil…")] });
  }
  const formularzHasla = h("form", { klasa: "profil-formularz-profilu", klucz: "profil|form|haslo", novalidate: true, onsubmit: (e) => { e.preventDefault(); zmienHasloWProfilu(); } },
    poleProfilu("Obecne hasło", "obecne", "password", "current-password"),
    poleProfilu("Nowe hasło", "nowe", "password", "new-password"),
    poleProfilu("Powtórz nowe hasło", "powtorz", "password", "new-password"),
    komunikatProfilu("haslo"),
    h("p", null, przyciskProfilu("haslo", "Zmień hasło", null, { submit: true, opis: OPISY.przyciski.zmienHaslo })));
  const formularzEmail = h("div", { klasa: "profil-formularz-profilu", klucz: "profil|form|email" },
    h("p", { klucz: "profil|email-obecny" }, "Obecny adres: ", h("strong", null, d.email || "brak")),
    poleProfilu("Nowy adres e-mail", "email", "email", "email"),
    f.emailWyslany ? poleProfilu("Kod z nowego adresu", "kod", "text", "one-time-code") : null,
    komunikatProfilu("email"),
    h("p", null, f.emailWyslany
      ? przyciskProfilu("email", "Zapisz adres", () => dzialanieProfilu("email", "/api/profil/email", { kod: (f.kod || "").trim() }, () => { f.emailWyslany = false; f.kod = ""; f.email = ""; return "Adres zmieniony."; }), { opis: OPISY.przyciski.zapiszEmail })
      : przyciskProfilu("email", "Wyślij kod", () => dzialanieProfilu("email", "/api/profil/email/kod", { email: (f.email || "").trim() }, (w) => { f.emailWyslany = true; return "Kod wysłany na " + (w.email || "nowy adres") + "."; }), { opis: OPISY.przyciski.kodNowegoEmaila })));
  const urzadzenia = tablica(d.urzadzenia);
  const listaUrzadzen = urzadzenia.length
    ? h("ul", { klasa: "profil-lista-profilu", klucz: "profil|urzadzenia" }, urzadzenia.map((u) => h("li", { klucz: "profil|urzadzenie|" + u.id },
      h("div", null, h("strong", null, u.nazwa), h("span", { klasa: "przyciszone" }, " · " + pochodzenieKlucza(u) + " · dodane " + (dataGodzina(u.dodano) || "—") + (u.ostatnio ? " · ostatnio " + dataGodzina(u.ostatnio) : ""))),
      przyciskProfilu("urzadzenie-" + u.id, "Usuń", () => dzialanieProfilu("urzadzenia", "/api/profil/urzadzenie/usun", { id: u.id }, () => "Urządzenie usunięte."), { obrys: true, maly: true, opis: OPISY.przyciski.usunUrzadzenie }))))
    : h("p", { klucz: "profil|bez-urzadzen" }, "Brak urządzeń. Logowanie wymaga kodu z e-maila.");
  const sesje = tablica(d.sesje);
  const listaSesji = h("ul", { klasa: "profil-lista-profilu", klucz: "profil|sesje" }, sesje.map((s) => h("li", { klucz: "profil|sesja|" + s.id },
    h("div", null, h("strong", null, s.biezaca ? "To urządzenie" : (s.opis || "Urządzenie")), h("span", { klasa: "przyciszone" }, " · " + s.zrodlo + " · od " + (dataGodzina(s.utworzono) || "—"))),
    s.biezaca ? null : przyciskProfilu("sesja-" + s.id, "Wyloguj", () => dzialanieProfilu("sesje", "/api/profil/sesja/wyloguj", { id: s.id }, () => "Urządzenie wylogowane."), { obrys: true, maly: true, opis: OPISY.przyciski.wylogujSesje }))));
  return Object.assign(naglowek, {
    tresc: [
      blokWygladu(),
      blok({ klucz: "profil-haslo", tytul: "Hasło" }, formularzHasla),
      blok({ klucz: "profil-email", tytul: "Adres e-mail" }, formularzEmail),
      blok({ klucz: "profil-urzadzenia", tytul: "Urządzenia do logowania" }, listaUrzadzen, komunikatProfilu("urzadzenia"),
        d.dodawanie_urzadzen && kluczeDostepuWPrzegladarce() ? h("p", { klucz: "profil|dodaj" }, przyciskProfilu("dodaj", "Dodaj to urządzenie", () => dodajUrzadzenieProfil(), { opis: OPISY.przyciski.dodajUrzadzenie })) : null),
      blokTelefon(),
      blok({ klucz: "profil-sesje", tytul: "Zalogowane urządzenia" }, listaSesji, komunikatProfilu("sesje")),
    ],
  });
}

async function dodajUrzadzenieProfil() {
  const pr = app.profil;
  if (pr.zajete) return;
  pr.zajete = "dodaj";
  pr.komunikaty.urzadzenia = null;
  odswiezWidok();
  const wynik = await zarejestrujUrzadzenie(app.sesja);
  pr.zajete = null;
  pr.komunikaty.urzadzenia = wynik.ok ? { ok: true, tekst: wynik.juzDodane ? "To urządzenie jest już na liście." : "Urządzenie dodane." } : { ok: false, tekst: wynik.blad };
  await pobierzProfil(true);
  odswiezWidok();
}
