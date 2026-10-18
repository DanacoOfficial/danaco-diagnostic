import { CZAS, app, nowaPoczta } from "../../wspolne/stale.js";
import { pobierz, tablica } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { PROPOZYCJA } from "../propozycja-powiadomien/propozycja-powiadomien.js";
import { terminalPoWylogowaniu } from "../terminal/terminal.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, OKNO, bladZOdpowiedzi, oknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { cyklTeraz, normalizujAdres, zadanieJson } from "../../wspolne/komunikacja.js";
import { asystPoZmianieSesji } from "../ustawienia-asystenta/ustawienia-asystenta.js";

/* ---------- Logowanie ---------- */
const KLUCZ_SESJI = "danaco-diagnostic-sesja";

const BEZCZYNNOSC_MS = 60 * 60 * 1000;

const ODSTEP_SYGNALU_AKTYWNOSCI_MS = 60 * 1000;

export function wczytajSesje() {
  try { return window.sessionStorage.getItem(KLUCZ_SESJI) || null; } catch (_) { return null; }
}

function ustawSesje(klucz) {
  app.sesja = klucz || null;
  try {
    if (klucz) window.sessionStorage.setItem(KLUCZ_SESJI, klucz); else window.sessionStorage.removeItem(KLUCZ_SESJI);
  } catch (_) { /* bez pamięci karty sesja trwa do odświeżenia strony */ }
  pokazLogowanie();
}

export function pokazLogowanie() {
  const zalogowany = !!app.sesja;
  document.body.classList.toggle("logowanie-niezalogowany", !zalogowany);
  id("logowanie").hidden = zalogowany;
  if (!zalogowany) rysujLogowanie();
  asystPoZmianieSesji();
}

export function wylogujLokalnie(powod) {
  if (oknoAkcji.open) { OKNO.zajete = false; oknoAkcji.close(); }
  terminalPoWylogowaniu();
  app.stan = app.stanZPliku;
  app.dziennik = { wpisy: null, pobrano: 0, blad: null, trwa: false };
  app.dostep = {};
  app.zarzadzanie = {};
  app.formularze = {};
  app.zadania = { klucz: null, dane: null, blad: null, trwa: false, pobrano: 0 };
  app.porzadek = { klucz: null, dane: null, blad: null, trwa: false, pobrano: 0 };
  app.profil = { dane: null, trwa: false, blad: null, pobrano: 0, formularz: {}, komunikaty: {}, zajete: null };
  app.odwiedziny = { zasoby: new Map(), ostatnie: {}, eksport: { trwa: false, wynik: "", blad: "" } };
  app.telefon = { dane: null, trwa: false, blad: null, pobrano: 0, biezacy: null, zajete: null };
  PROPOZYCJA.sprawdzona = false;
  id("propozycja-powiadomien").hidden = true;
  app.poczta = nowaPoczta();
  app.bladLogowania = powod || null;
  app.logowanie = { krok: "haslo" };
  ustawSesje(null);
  odswiezWidok();
}

async function wyloguj() {
  const klucz = app.sesja;
  wylogujLokalnie(null);
  if (klucz && app.adres) await zadanieJson(app.adres, "/api/sesja/wyloguj", { metoda: "POST", cialo: {}, limit: CZAS.limitStan, sesja: klucz });
}

/* Serwer, który sprawdza hasło i wydaje polecenia: nazwa z ustawień usługi albo null, gdy stan z pliku jej nie zna (serwer naprawczy się
   zmienia, więc nie ma nazwy wpisanej na stałe; zdania bez nazwy mówią o „serwerze naprawczym”). */
function serwerLogowania() {
  return pobierz(app.stanZPliku, "serwer_akcji") || null;
}

function opisPolaczeniaLogowania() {
  const serwer = serwerLogowania();
  if (app.tryb === "ladowanie") return { ikona: "info", tekst: serwer ? "Łączę się z serwerem " + serwer + "…" : "Łączę się z serwerem naprawczym…" };
  return { ikona: "uwaga", tekst: (serwer ? "Serwer " + serwer + " nie odpowiada." : "Serwer naprawczy nie odpowiada.") + " Sprawdź połączenie z siecią prywatną; strona spróbuje ponownie sama." };
}

export function b64DoBufora(tekst) {
  const s = atob(String(tekst).replace(/-/g, "+").replace(/_/g, "/") + "===".slice((String(tekst).length + 3) % 4));
  const wynik = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i += 1) wynik[i] = s.charCodeAt(i);
  return wynik.buffer;
}

export function buforDoB64(bufor) {
  let s = "";
  for (const bajt of new Uint8Array(bufor)) s += String.fromCharCode(bajt);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function nazwaUrzadzenia() {
  const ua = navigator.userAgent || "";
  if (/iPhone/.test(ua)) return "iPhone";
  if (/iPad/.test(ua)) return "iPad";
  if (/Android/.test(ua)) return "Telefon z Androidem";
  if (/Windows/.test(ua)) return "Komputer z Windows";
  if (/Mac OS X/.test(ua)) return "Mac";
  return "Urządzenie";
}

export function kluczeDostepuWPrzegladarce() {
  return typeof window.PublicKeyCredential === "function" && !!navigator.credentials;
}

function polaLogowania(etykieta, idPola, typ, autouzupelnianie) {
  return h("div", { klasa: "pole" },
    h("label", { for: idPola }, etykieta),
    h("input", { id: idPola, type: typ, autocomplete: autouzupelnianie, inputmode: typ === "text" ? "numeric" : null }));
}

export function rysujLogowanie() {
  const karta = id("logowanie-karta");
  if (!karta) return;
  const krok = app.logowanie.krok;
  const poprzednie = id("logowanie-haslo") || id("logowanie-kod");
  const zachowane = ["logowanie-nowe", "logowanie-powtorz"].map((x) => [x, id(x) ? id(x).value : ""]);
  const wpisane = poprzednie ? poprzednie.value : "";
  const mialFokus = poprzednie && document.activeElement === poprzednie;
  const stan = opisPolaczeniaLogowania();
  const blad = (krok === "haslo" && app.hasloZablokowane && !app.bladLogowania ? KOMUNIKATY_BLEDOW["haslo-zablokowane"] : app.bladLogowania);
  const trwa = app.logowanieTrwa;
  const bladWezel = h("p", { klasa: "pole-blad", id: "logowanie-blad", rola: "alert", hidden: blad ? null : true }, ikona("krytyczne"), h("span", { id: "logowanie-blad-tekst" }, blad || ""));
  const naglowek = (tytul) => h("div", null, h("p", { klasa: "k-kicker" }, "Stan serwerów Danaco"), h("h1", { klasa: "k-h2", id: "logowanie-tytul" }, tytul));
  let tresc;
  if (krok === "drugi") {
    const l = app.logowanie;
    tresc = [
      naglowek("Potwierdź, że to Ty"),
      l.klucz ? h("p", null, h("button", { type: "button", klasa: "przycisk logowanie-przycisk", id: "logowanie-klucz", disabled: trwa ? true : null, opis: OPISY.przyciski.kluczDostepu, onclick: () => { zalogujKluczem(); } }, "Twarz lub odcisk palca")) : null,
      l.kodEmail && !l.kodWyslany ? h("p", null, h("button", { type: "button", klasa: l.klucz ? "przycisk logowanie-przycisk przycisk-obrys" : "przycisk logowanie-przycisk", id: "logowanie-wyslij-kod", disabled: trwa ? true : null, opis: OPISY.przyciski.kodEmail, onclick: () => { wyslijKod(); } }, "Wyślij kod na " + (l.email || "e-mail"))) : null,
      l.kodWyslany ? h("form", { id: "formularz-logowania", novalidate: true, autocomplete: "off", onsubmit: (e) => { e.preventDefault(); zalogujKodem(); } },
        polaLogowania("Kod z e-maila (" + (l.email || "") + ")", "logowanie-kod", "text", "one-time-code"),
        bladWezel,
        h("p", null, h("button", { type: "submit", klasa: "przycisk logowanie-przycisk", id: "logowanie-zaloguj", disabled: trwa ? true : null, opis: OPISY.przyciski.zaloguj }, trwa ? "Sprawdzam kod…" : "Zaloguj się"))) : bladWezel,
      !l.klucz && !l.kodEmail ? h("p", null, "Drugi krok logowania nie jest dostępny pod tym adresem.") : null,
      h("p", null, h("button", { type: "button", klasa: "przycisk logowanie-przycisk przycisk-obrys przycisk-maly", id: "logowanie-wroc", opis: OPISY.przyciski.wrocDoHasla, onclick: () => { wrocDoHasla(null); } }, "Wróć")),
    ];
  } else if (krok === "reset") {
    tresc = [
      naglowek("Nowe hasło"),
      h("form", { id: "formularz-logowania", novalidate: true, autocomplete: "off", onsubmit: (e) => { e.preventDefault(); ustawZapomniane(); } },
        app.logowanie.bezKodu ? null : polaLogowania("Kod z e-maila (" + (app.logowanie.email || "") + ")", "logowanie-kod", "text", "one-time-code"),
        polaLogowania("Nowe hasło", "logowanie-nowe", "password", "new-password"),
        polaLogowania("Powtórz nowe hasło", "logowanie-powtorz", "password", "new-password"),
        bladWezel,
        h("p", null, h("button", { type: "submit", klasa: "przycisk logowanie-przycisk", id: "logowanie-zaloguj", disabled: trwa ? true : null, opis: OPISY.przyciski.zmienHaslo }, trwa ? "Zapisuję…" : (app.logowanie.klucz ? "Potwierdź twarzą lub odciskiem i zapisz" : "Ustaw nowe hasło")))),
      h("p", null, h("button", { type: "button", klasa: "przycisk logowanie-przycisk przycisk-obrys przycisk-maly", id: "logowanie-wroc", opis: OPISY.przyciski.wrocDoHasla, onclick: () => { wrocDoHasla(null); } }, "Wróć")),
    ];
  } else if (krok === "urzadzenie") {
    tresc = [
      naglowek("Dodać to urządzenie?"),
      h("p", null, "Następnym razem zalogujesz się hasłem i twarzą lub odciskiem palca, bez kodu z e-maila."),
      bladWezel,
      h("p", null, h("button", { type: "button", klasa: "przycisk logowanie-przycisk", id: "logowanie-dodaj-urzadzenie", disabled: trwa ? true : null, opis: OPISY.przyciski.dodajUrzadzenie, onclick: () => { dodajUrzadzenie(); } }, "Dodaj to urządzenie")),
      h("p", null, h("button", { type: "button", klasa: "przycisk logowanie-przycisk przycisk-obrys przycisk-maly", id: "logowanie-nie-teraz", opis: OPISY.przyciski.nieTeraz, onclick: () => { zakonczLogowanie(app.logowanie.sesja); } }, "Nie teraz")),
    ];
  } else {
    tresc = [
      naglowek("Zaloguj się"),
      h("form", { id: "formularz-logowania", novalidate: true, autocomplete: "off", onsubmit: (e) => { e.preventDefault(); zaloguj(); } },
        h("input", { type: "text", klasa: "tylko-czytnik", autocomplete: "username", value: "wlasciciel", readonly: true, tabindex: "-1", "aria-hidden": "true" }),
        polaLogowania("Hasło", "logowanie-haslo", "password", "current-password"),
        bladWezel,
        h("p", null, h("button", { type: "submit", klasa: "przycisk logowanie-przycisk", id: "logowanie-zaloguj", disabled: trwa || !app.adres || app.hasloZablokowane ? true : null, opis: OPISY.przyciski.zaloguj }, trwa ? "Sprawdzam hasło…" : "Zaloguj się"))),
      app.adres ? h("p", null, h("button", { type: "button", klasa: "przycisk logowanie-przycisk przycisk-obrys przycisk-maly", id: "logowanie-nie-pamietam", disabled: trwa ? true : null, opis: OPISY.przyciski.niePamietam, onclick: () => { rozpocznijReset(); } }, "Nie pamiętam hasła")) : null,
      app.adres ? null : h("p", { klasa: "logowanie-stan", rola: "status" }, ikona(stan.ikona), h("span", null, stan.tekst)),
    ];
  }
  karta.replaceChildren(...tresc.filter(Boolean));
  for (const [x, wartosc] of zachowane) if (id(x) && wartosc) id(x).value = wartosc;
  const pole = id("logowanie-haslo") || id("logowanie-kod");
  if (pole) {
    if (poprzednie && poprzednie.id === pole.id) pole.value = wpisane;
    if (mialFokus || !poprzednie || poprzednie.id !== pole.id) pole.focus();
  }
}

function wrocDoHasla(powod) {
  app.logowanie = { krok: "haslo" };
  app.logowanieTrwa = false;
  app.bladLogowania = powod;
  rysujLogowanie();
}

function bladLogowania(odp, domyslny) {
  const b = bladZOdpowiedzi(odp);
  if (b.kod === "haslo-zablokowane") app.hasloZablokowane = true;
  if (b.kod === "logowanie-wygaslo") { wrocDoHasla(b.komunikat); return; }
  app.bladLogowania = b.kod === "zle-haslo" ? "Hasło jest nieprawidłowe. Wpisz je jeszcze raz." : (b.komunikat || domyslny) + (b.pomoc ? " " + b.pomoc : "");
  rysujLogowanie();
}

async function zaloguj() {
  if (app.logowanieTrwa) return;
  const pole = id("logowanie-haslo");
  const haslo = pole ? pole.value : "";
  if (!haslo) { app.bladLogowania = "Wpisz hasło właściciela."; rysujLogowanie(); return; }
  if (!app.adres) { const serwer = serwerLogowania(); app.bladLogowania = (serwer ? "Brak połączenia z serwerem " + serwer : "Brak połączenia z serwerem naprawczym") + ", więc nie można sprawdzić hasła."; rysujLogowanie(); return; }
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  const odp = await zadanieJson(app.adres, "/api/sesja/zaloguj", { metoda: "POST", cialo: { haslo }, limit: CZAS.limitAkcja, sesja: null });
  app.logowanieTrwa = false;
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.logowanie === "string") {
    const d = odp.dane;
    app.logowanie = {
      krok: "drugi", token: d.logowanie, klucz: d.klucz_dostepu && kluczeDostepuWPrzegladarce() ? d.klucz_dostepu : null,
      kodEmail: d.kod_email === true, email: typeof d.email === "string" ? d.email : null, kodWyslany: false,
    };
    rysujLogowanie();
    if (app.logowanie.klucz) zalogujKluczem();
    return;
  }
  bladLogowania(odp, "Nie udało się zalogować.");
  const nowe = id("logowanie-haslo");
  if (nowe) { nowe.value = ""; nowe.focus(); }
}

async function zalogujKluczem() {
  const l = app.logowanie;
  if (app.logowanieTrwa || !l.klucz) return;
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  let odpowiedz = null;
  try {
    const o = l.klucz;
    const poswiadczenie = await navigator.credentials.get({ publicKey: {
      challenge: b64DoBufora(o.challenge), rpId: o.rpId, timeout: o.timeout, userVerification: o.userVerification,
      allowCredentials: tablica(o.allowCredentials).map((c) => ({ type: "public-key", id: b64DoBufora(c.id) })),
    } });
    odpowiedz = {
      id: poswiadczenie.id, clientDataJSON: buforDoB64(poswiadczenie.response.clientDataJSON),
      authenticatorData: buforDoB64(poswiadczenie.response.authenticatorData), signature: buforDoB64(poswiadczenie.response.signature), rodzaj: poswiadczenie.authenticatorAttachment || null,
    };
  } catch (_) {
    app.logowanieTrwa = false;
    app.bladLogowania = l.kodEmail ? "Nie udało się potwierdzić twarzą ani odciskiem palca. Spróbuj jeszcze raz albo wyślij kod na e-mail." : "Nie udało się potwierdzić twarzą ani odciskiem palca. Spróbuj jeszcze raz.";
    rysujLogowanie();
    return;
  }
  const odp = await zadanieJson(app.adres, "/api/sesja/klucz", { metoda: "POST", cialo: { logowanie: l.token, odpowiedz }, limit: CZAS.limitAkcja, sesja: null });
  app.logowanieTrwa = false;
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.sesja === "string") { zakonczLogowanie(odp.dane.sesja); return; }
  if (odp.siec && odp.dane && odp.dane.kod === "logowanie-wygaslo") { wrocDoHasla(odp.dane.komunikat); return; }
  if (odp.siec && odp.dane && odp.dane.kod === "klucz-niepoprawny") {
    l.klucz = null;
    app.bladLogowania = odp.dane.komunikat + (l.kodEmail ? " Możesz zalogować się kodem z e-maila." : "");
    rysujLogowanie();
    return;
  }
  bladLogowania(odp, "Nie udało się zalogować.");
}

async function wyslijKod() {
  const l = app.logowanie;
  if (app.logowanieTrwa) return;
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  const odp = await zadanieJson(app.adres, "/api/sesja/kod/wyslij", { metoda: "POST", cialo: { logowanie: l.token }, limit: CZAS.limitAkcja, sesja: null });
  app.logowanieTrwa = false;
  if (odp.siec && odp.dane && odp.dane.ok === true) {
    l.kodWyslany = true;
    if (typeof odp.dane.email === "string") l.email = odp.dane.email;
    rysujLogowanie();
    return;
  }
  bladLogowania(odp, "Nie udało się wysłać kodu.");
}

async function zalogujKodem() {
  const l = app.logowanie;
  if (app.logowanieTrwa) return;
  const pole = id("logowanie-kod");
  const kod = pole ? pole.value.replace(/\s+/g, "") : "";
  if (!/^\d{6}$/.test(kod)) { app.bladLogowania = "Wpisz sześciocyfrowy kod z e-maila."; rysujLogowanie(); return; }
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  const odp = await zadanieJson(app.adres, "/api/sesja/kod", { metoda: "POST", cialo: { logowanie: l.token, kod }, limit: CZAS.limitAkcja, sesja: null });
  app.logowanieTrwa = false;
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.sesja === "string") {
    const adresPubliczny = normalizujAdres(pobierz(app.stanZPliku, "adres_publiczny") || "");
    if (kluczeDostepuWPrzegladarce() && adresPubliczny && location.origin === adresPubliczny) {
      app.logowanie = { krok: "urzadzenie", sesja: odp.dane.sesja };
      rysujLogowanie();
      return;
    }
    zakonczLogowanie(odp.dane.sesja);
    return;
  }
  if (odp.siec && odp.dane && odp.dane.kod === "kod-niewazny") { l.kodWyslany = false; }
  const nowe = id("logowanie-kod");
  bladLogowania(odp, "Nie udało się zalogować.");
  if (nowe && id("logowanie-kod")) { id("logowanie-kod").value = ""; id("logowanie-kod").focus(); }
}

export async function zarejestrujUrzadzenie(sesja) {
  const opcje = await zadanieJson(app.adres, "/api/profil/urzadzenie/opcje", { metoda: "POST", cialo: {}, limit: CZAS.limitStan, sesja });
  if (!(opcje.siec && opcje.dane && opcje.dane.ok === true)) return { ok: false, blad: bladZOdpowiedzi(opcje).komunikat };
  const o = opcje.dane.opcje;
  let odpowiedz;
  try {
    const poswiadczenie = await navigator.credentials.create({ publicKey: {
      challenge: b64DoBufora(o.challenge), rp: o.rp, timeout: o.timeout, attestation: o.attestation,
      user: { id: b64DoBufora(o.user.id), name: o.user.name, displayName: o.user.displayName },
      pubKeyCredParams: o.pubKeyCredParams, authenticatorSelection: o.authenticatorSelection, hints: o.hints,
      excludeCredentials: tablica(o.excludeCredentials).map((c) => ({ type: "public-key", id: b64DoBufora(c.id) })),
    } });
    odpowiedz = { id: poswiadczenie.id, clientDataJSON: buforDoB64(poswiadczenie.response.clientDataJSON), attestationObject: buforDoB64(poswiadczenie.response.attestationObject), rodzaj: poswiadczenie.authenticatorAttachment || null };
  } catch (blad) {
    const nazwa = blad && blad.name;
    // Przeglądarka zgłasza InvalidStateError, gdy to urządzenie ma już klucz z profilu (lista excludeCredentials).
    if (nazwa === "InvalidStateError") return { ok: true, juzDodane: true };
    if (nazwa === "NotAllowedError" || nazwa === "AbortError") return { ok: false, blad: "Dodawanie przerwano albo minął czas. Spróbuj jeszcze raz." };
    if (nazwa === "NotSupportedError") return { ok: false, blad: "To urządzenie albo przeglądarka nie obsługuje logowania twarzą ani odciskiem palca." };
    return { ok: false, blad: "Nie udało się dodać urządzenia. Spróbuj jeszcze raz." };
  }
  const odp = await zadanieJson(app.adres, "/api/profil/urzadzenie", { metoda: "POST", cialo: { odpowiedz, nazwa: nazwaUrzadzenia() }, limit: CZAS.limitAkcja, sesja });
  if (odp.siec && odp.dane && odp.dane.ok === true) return { ok: true };
  return { ok: false, blad: bladZOdpowiedzi(odp).komunikat };
}

export function pochodzenieKlucza(u) {
  if (u.synchronizowany === true) return "klucz z menedżera haseł";
  if (u.synchronizowany === false) return u.rodzaj === "cross-platform" ? "klucz sprzętowy" : "klucz tego urządzenia";
  return "pochodzenie klucza nieznane";
}

async function dodajUrzadzenie() {
  const sesja = app.logowanie.sesja;
  if (app.logowanieTrwa) return;
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  const wynik = await zarejestrujUrzadzenie(sesja);
  app.logowanieTrwa = false;
  if (wynik.ok) {
    zakonczLogowanie(sesja);
    powiadom((wynik.juzDodane ? "To urządzenie jest już dodane." : "Urządzenie dodane.") + " Następnym razem zaloguj się twarzą lub odciskiem palca.", "ok");
    return;
  }
  app.bladLogowania = wynik.blad + " Możesz kliknąć „Nie teraz”.";
  rysujLogowanie();
}

async function rozpocznijReset() {
  if (app.logowanieTrwa || !app.adres) return;
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  const odp = await zadanieJson(app.adres, "/api/sesja/reset/kod", { metoda: "POST", cialo: {}, limit: CZAS.limitAkcja, sesja: null });
  app.logowanieTrwa = false;
  if (odp.siec && odp.dane && odp.dane.ok === true) {
    const d = odp.dane;
    app.logowanie = { krok: "reset", token: d.logowanie, klucz: d.klucz_dostepu || null, email: d.email || null };
    rysujLogowanie();
    return;
  }
  bladLogowania(odp, "Nie udało się wysłać kodu.");
}

export async function uzyjBiletu() {
  const bilet = app.biletResetu;
  app.biletResetu = null;
  if (app.logowanieTrwa || !app.adres || !bilet) { rysujLogowanie(); return; }
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  const odp = await zadanieJson(app.adres, "/api/sesja/reset/bilet", { metoda: "POST", cialo: { bilet }, limit: CZAS.limitAkcja, sesja: null });
  app.logowanieTrwa = false;
  if (odp.siec && odp.dane && odp.dane.ok === true) {
    const d = odp.dane;
    app.logowanie = { krok: "reset", token: d.logowanie, klucz: d.klucz_dostepu || null, email: null, bezKodu: true };
    rysujLogowanie();
    return;
  }
  bladLogowania(odp, "Nie udało się otworzyć zmiany hasła.");
}

async function ustawZapomniane() {
  const l = app.logowanie;
  if (app.logowanieTrwa) return;
  const kod = (id("logowanie-kod") ? id("logowanie-kod").value : "").replace(/\s+/g, "");
  const nowe = id("logowanie-nowe") ? id("logowanie-nowe").value : "";
  const powtorz = id("logowanie-powtorz") ? id("logowanie-powtorz").value : "";
  if (!l.bezKodu && !/^\d{6}$/.test(kod)) { app.bladLogowania = "Wpisz sześciocyfrowy kod z e-maila."; rysujLogowanie(); return; }
  if (nowe.length < 8) { app.bladLogowania = "Nowe hasło musi mieć co najmniej 8 znaków."; rysujLogowanie(); return; }
  if (nowe !== powtorz) { app.bladLogowania = "Nowe hasło i jego powtórzenie się różnią."; rysujLogowanie(); return; }
  app.logowanieTrwa = true;
  app.bladLogowania = null;
  rysujLogowanie();
  let odpowiedz = null;
  if (l.klucz) {
    try {
      const o = l.klucz;
      const poswiadczenie = await navigator.credentials.get({ publicKey: {
        challenge: b64DoBufora(o.challenge), rpId: o.rpId, timeout: o.timeout, userVerification: o.userVerification,
        allowCredentials: tablica(o.allowCredentials).map((c) => ({ type: "public-key", id: b64DoBufora(c.id) })),
      } });
      odpowiedz = {
        id: poswiadczenie.id, clientDataJSON: buforDoB64(poswiadczenie.response.clientDataJSON),
        authenticatorData: buforDoB64(poswiadczenie.response.authenticatorData), signature: buforDoB64(poswiadczenie.response.signature), rodzaj: poswiadczenie.authenticatorAttachment || null,
      };
    } catch (_) {
      app.logowanieTrwa = false;
      app.bladLogowania = "Nie udało się potwierdzić twarzą ani odciskiem palca. Spróbuj jeszcze raz.";
      rysujLogowanie();
      return;
    }
  }
  const odp = await zadanieJson(app.adres, "/api/sesja/reset", { metoda: "POST", cialo: { logowanie: l.token, kod: l.bezKodu ? null : kod, nowe, odpowiedz }, limit: CZAS.limitAkcja, sesja: null });
  app.logowanieTrwa = false;
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.sesja === "string") {
    zakonczLogowanie(odp.dane.sesja);
    powiadom("Nowe hasło ustawione. Obowiązuje też w sesjach Claude.", "ok");
    return;
  }
  if (odp.siec && odp.dane && odp.dane.kod === "klucz-niepoprawny" && l.klucz) { wrocDoHasla(odp.dane.komunikat); return; }
  bladLogowania(odp, "Nie udało się ustawić hasła.");
}

function zakonczLogowanie(sesja) {
  app.logowanie = { krok: "haslo" };
  app.hasloZablokowane = false;
  app.ostatniaAktywnosc = Date.now();
  app.ostatniSygnalAktywnosci = Date.now();
  app.bladLogowania = null;
  ustawSesje(sesja);
  cyklTeraz();
}

export function zanotujAktywnosc() {
  if (!app.sesja) return;
  const teraz = Date.now();
  app.ostatniaAktywnosc = teraz;
  if (!app.adres || teraz - app.ostatniSygnalAktywnosci < ODSTEP_SYGNALU_AKTYWNOSCI_MS) return;
  app.ostatniSygnalAktywnosci = teraz;
  zadanieJson(app.adres, "/api/sesja/aktywnosc", { metoda: "POST", cialo: {}, limit: CZAS.limitStan }).then((r) => {
    if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  });
}

export function sprawdzBezczynnosc() {
  if (app.sesja && Date.now() - app.ostatniaAktywnosc > BEZCZYNNOSC_MS) {
    const klucz = app.sesja;
    wylogujLokalnie("Wylogowano po godzinie bez aktywności. Zaloguj się ponownie.");
    if (app.adres) zadanieJson(app.adres, "/api/sesja/wyloguj", { metoda: "POST", cialo: {}, limit: CZAS.limitStan, sesja: klucz });
  }
}

export function przygotujPrzyciskWylogowania() {
  const p = id("przycisk-wyloguj");
  p.replaceChildren(ikona("blokada"));
  p.setAttribute("aria-label", "Wyloguj");
  p.setAttribute("data-opis", OPISY.przyciski.wyloguj);
  p.onclick = () => { wyloguj(); };
}
