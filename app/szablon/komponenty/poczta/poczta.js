import { CZAS, app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { adresPulpitu, segment } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { pasujeDoTekstu } from "../filtry/filtry.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import { zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";

/* ---------- Poczta: domeny, konta, skrzynki i przekazywanie ---------- */
const KROK_WIADOMOSCI = 50;

const BAJTOW_W_MIB = 1048576;

const RODZAJE_DNS = [["mx", "Odbiór poczty (MX)"], ["spf", "Nadawcy (SPF)"], ["dkim", "Podpis (DKIM)"], ["dmarc", "Polityka (DMARC)"], ["dane", "Szyfrowanie połączeń (TLSA)"], ["usluga", "Adresy usług (SRV)"], ["inne", "Pozostałe"]];

const NAZWY_BRAKUJACYCH_DNS = { mx: "MX", spf: "SPF", dkim: "DKIM", dmarc: "DMARC" };

const ROLE_FOLDEROW = { inbox: "Odebrane", drafts: "Szkice", sent: "Wysłane", junk: "Spam", trash: "Kosz" };

// Ramka dziedziczy politykę strony (skrypty i style tylko ze skrótami, obrazy tylko z data:), więc treść wiadomości nie ładuje niczego z internetu.
const IFRAME_NAGLOWEK = "<!doctype html><meta charset=\"utf-8\"><meta name=\"referrer\" content=\"no-referrer\"><base target=\"_blank\">" +
  "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">";

export function adresPoczty() { return "#/poczta"; }

function adresKontaPoczty(idKonta) { return "#/poczta/konto/" + segment(idKonta); }

function adresDomenyPoczty(idDomeny) { return "#/poczta/domena/" + segment(idDomeny); }

function adresSkrzynki(konto, folder, wiadomosc) {
  return "#/poczta/skrzynka/" + segment(konto) + (folder ? "/" + segment(folder) + (wiadomosc ? "/" + segment(wiadomosc) : "") : "");
}

function odswiezWidokPoczty() {
  if (app.trasa && String(app.trasa.widok).startsWith("poczta")) odswiezWidok();
}

function domenyPoczty() {
  return Array.isArray(app.poczta.dane) ? app.poczta.dane : [];
}

function kontaPoczty() {
  return domenyPoczty().flatMap((d) => tablica(d.konta).map((k) => Object.assign({ domena: d.nazwa }, k)));
}

function kontoPoczty(idKonta) {
  return kontaPoczty().find((k) => k.id === idKonta) || null;
}

function domenaPoczty(idDomeny) {
  return domenyPoczty().find((d) => d.id === idDomeny) || null;
}

function mibNaBajty(tekst) {
  const t = String(tekst || "").trim().replace(",", ".");
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) && n > 0 ? Math.round(n * BAJTOW_W_MIB) : NaN;
}

/* Poczta działa, gdy na którymś serwerze jest usługa serwera pocztowego (`danaco-poczta.service`, Stalwart); stan serwerów wymienia wszystkie
   usługi `danaco-*`. Bez tej usługi strona nie pyta usługi diagnostyki o domeny, konta i przekazywanie (odpowiedź byłaby zawsze odmową). Dopóki stan
   nie jest wczytany, poczta jest uznawana za dostępną. */
const KOMUNIKAT_BEZ_POCZTY = "Na tym serwerze nie działa poczta: w stanie serwerów nie ma usługi serwera pocztowego (danaco-poczta), więc nie ma czego pokazać.";

function pocztaWStanie() {
  const serwery = app.stan && app.stan.serwery;
  if (!serwery || typeof serwery !== "object") return true;
  const listy = Object.values(serwery).map((s) => (s && Array.isArray(s.uslugi) ? s.uslugi : null)).filter(Boolean);
  if (!listy.length) return true;
  return listy.some((uslugi) => uslugi.some((u) => u && typeof u.jednostka === "string" && u.jednostka.startsWith("danaco-poczta.")));
}

function komunikatPoczty(ok, tekst, trasa) {
  app.poczta.komunikat = { ok, tekst, trasa: trasa || (app.trasa ? app.trasa.klucz : null) };
}

function komunikatBlokuPoczty(klucz) {
  const k = app.poczta.komunikat;
  if (!k || !app.trasa || k.trasa !== app.trasa.klucz) return null;
  return h("p", { klasa: k.ok ? "okno-sukces" : "pole-blad", rola: k.ok ? "status" : "alert", klucz: klucz || "poczta|komunikat" }, ikona(k.ok ? "ok" : "krytyczne"), h("span", null, k.tekst));
}

function zapytaniePoczty(sciezka, cialo, limit) {
  return zapytaniePlikow("/api/poczta/" + sciezka, cialo || {}, limit);
}

async function pobierzPoczte(wymus) {
  const pc = app.poczta;
  if (pc.trwa) { if (wymus) pc.ponow = true; return; }
  if (pc.pobrano && !wymus) return;
  pc.trwa = true;
  pc.ponow = false;
  odswiezWidokPoczty();
  const w = await zapytaniePoczty("przeglad", {}, CZAS.limitStan * 10);
  pc.trwa = false;
  pc.pobrano = true;
  if (w.ok) { pc.dane = w.dane.domeny; pc.blad = null; } else pc.blad = w.blad;
  odswiezWidokPoczty();
  if (pc.ponow) pobierzPoczte(true);
}

async function pobierzCloudflare(wymus) {
  const cf = app.poczta.cf;
  if (cf.trwa) { if (wymus) cf.ponow = true; return; }
  if (cf.pobrano && !wymus) return;
  cf.trwa = true;
  cf.ponow = false;
  const w = await zapytaniePoczty("cloudflare", {}, CZAS.limitStan * 10);
  cf.trwa = false;
  cf.pobrano = true;
  if (w.ok) { cf.dane = w.dane; cf.blad = null; } else cf.blad = w.blad;
  odswiezWidokPoczty();
  if (cf.ponow) pobierzCloudflare(true);
}

async function zmianaPoczty(klucz, sciezka, cialo, poSukcesie) {
  const pc = app.poczta;
  if (pc.zajete) return null;
  pc.zajete = klucz;
  pc.komunikat = null;
  odswiezWidok();
  const w = await zapytaniePoczty(sciezka, cialo);
  pc.zajete = null;
  if (w.ok) {
    if (poSukcesie) poSukcesie(w.dane);
    pobierzPoczte(true);
  } else if (w.blad) komunikatPoczty(false, w.blad);
  odswiezWidokPoczty();
  return w;
}

function polePoczty(o) {
  const klucz = "poczta|pole|" + o.nazwa + "|" + app.poczta.numerFormularza;
  const pokaz = !!app.poczta.pokazHaslo;
  return h("div", { klasa: "pole", klucz },
    h("label", { for: "poczta-" + o.nazwa }, o.etykieta),
    o.haslo ? h("button", { type: "button", klasa: "link-akcji poczta-pokaz-haslo", klucz: klucz + "|pokaz", "aria-pressed": pokaz ? "true" : "false", opis: pokaz ? "Ukrywa wpisywane hasło." : "Pokazuje wpisywane hasło, żeby sprawdzić, czy jest poprawne.",
      onclick: () => { app.poczta.pokazHaslo = !app.poczta.pokazHaslo; odswiezWidok(); } }, pokaz ? "Ukryj hasło" : "Pokaż hasło") : null,
    h("input", { id: "poczta-" + o.nazwa, type: o.haslo ? (pokaz ? "text" : "password") : (o.typ || "text"), klucz: klucz + "|wejscie", autocomplete: o.autouzupelnianie || "off", spellcheck: "false", autocapitalize: "off",
      inputmode: o.tryb || null, "aria-describedby": o.podpowiedz ? "poczta-" + o.nazwa + "-podpowiedz" : null, wartosc: o.wartosc || "", placeholder: o.wzor || null,
      oninput: (e) => { o.ustaw(e.target.value); } }),
    o.podpowiedz ? h("span", { klasa: "pole-podpowiedz", id: "poczta-" + o.nazwa + "-podpowiedz" }, o.podpowiedz) : null);
}

function wyborPoczty(o) {
  const klucz = "poczta|wybor|" + o.nazwa + "|" + app.poczta.numerFormularza;
  return h("div", { klasa: "pole", klucz },
    h("label", { for: "poczta-" + o.nazwa }, o.etykieta),
    h("select", { id: "poczta-" + o.nazwa, klucz: klucz + "|wybor", onchange: (e) => { o.ustaw(e.target.value); } },
      o.opcje.map((p) => h("option", { value: p.wartosc, selected: p.wartosc === o.wartosc ? true : null, klucz: klucz + "|" + p.wartosc }, p.tekst))));
}

function kopiujPoczty(tekst, przycisk) {
  const wynik = (t) => { przycisk.textContent = t; setTimeout(() => { przycisk.textContent = "Kopiuj"; }, 2000); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(tekst).then(() => wynik("Skopiowano"), () => wynik("Zaznacz i skopiuj ręcznie"));
  else wynik("Zaznacz i skopiuj ręcznie");
}

export function przyciskKopiuj(tekst, klucz, opis) {
  return h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz, opis: opis || "Kopiuje tekst do schowka.", onclick: (e) => kopiujPoczty(tekst, e.currentTarget) }, "Kopiuj");
}

function blokHasla() {
  const hs = app.poczta.haslo;
  if (!hs) return null;
  return h("section", { klasa: "blok blok-haslo", klucz: "poczta|haslo", rola: "status", "aria-labelledby": "poczta-haslo-tytul" },
    h("h2", { klasa: "k-h2", id: "poczta-haslo-tytul" }, hs.tytul),
    h("p", null, h("strong", null, hs.adres)),
    hs.haslo
      ? [h("p", { klasa: "przyciszone", klucz: "poczta|haslo|opis" }, "Hasło widać tylko teraz. Skopiuj je i przekaż właścicielowi konta."),
        h("div", { klasa: "przycisk-rzad", klucz: "poczta|haslo|wiersz" },
          h("input", { type: "text", readonly: true, klasa: "pole-plikow poczta-haslo-jednorazowe", id: "poczta-haslo-wartosc", wartosc: hs.haslo, "aria-label": "Nowe hasło konta " + hs.adres, spellcheck: "false", autocomplete: "off",
            onfocus: (e) => e.target.select() }),
          przyciskKopiuj(hs.haslo, "poczta|haslo|kopiuj", "Kopiuje nowe hasło do schowka. Strona nie zapisuje go nigdzie indziej."))]
      : h("p", { klasa: "przyciszone", klucz: "poczta|haslo|wpisane" }, "Hasło, które wpisałeś, zostało ustawione na koncie. Strona go nie pokazuje ani nie zapisuje, a dziennik akcji nie zawiera haseł."),
    h("p", { klasa: "przycisk-rzad" },
      hs.idKonta ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresKontaPoczty(hs.idKonta), klucz: "poczta|haslo|konto", opis: "Otwiera stronę konta." }, "Otwórz konto") : null,
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|haslo|gotowe", opis: "Chowa hasło. Nie da się go potem odczytać.", onclick: () => { app.poczta.haslo = null; odswiezWidok(); } }, "Gotowe")));
}

function plakietkaKontaPoczty(k) {
  if (k.administrator) return plakietka("info", "Administrator", "Konto administracyjne serwera pocztowego, którego używa diagnostyka.");
  if (k.wylaczone) return plakietka("uwaga", "Wyłączone", "Konto nie może się zalogować, ale nadal przyjmuje pocztę.");
  if (k.limit_b && k.rozmiar_b >= 0.9 * k.limit_b) return plakietka("uwaga", "Prawie pełne", "Skrzynka zajmuje ponad 90% limitu.");
  return plakietka("ok", "Aktywne", "Konto może się logować i odbierać pocztę.");
}

function rozmiarKontaPoczty(k) {
  if (!k.limit_b) return bajty(k.rozmiar_b);
  return bajty(k.rozmiar_b) + " z " + bajty(k.limit_b) + " (" + Math.round((100 * k.rozmiar_b) / k.limit_b) + "%)";
}

function opisAliasuPoczty(a) {
  return a.adres + (a.wlaczony ? "" : " (wyłączony)");
}

/* --- przegląd --- */
function formularzKontaPoczty() {
  const pc = app.poczta;
  const f = pc.formularz;
  const domeny = domenyPoczty();
  const wyslij = () => {
    const limit = mibNaBajty(f.limit);
    if (!f.nazwa.trim()) { komunikatPoczty(false, "Wpisz nazwę konta przed znakiem @."); odswiezWidok(); return; }
    if (Number.isNaN(limit)) { komunikatPoczty(false, "Limit skrzynki musi być liczbą MiB większą od zera."); odswiezWidok(); return; }
    const cialo = { nazwa: f.nazwa.trim(), domena_id: f.domena_id, opis: f.opis.trim() || null, limit_b: limit, haslo: f.haslo || null };
    zmianaPoczty("konto-utworz", "konto-utworz", cialo, (dane) => {
      pc.formularz = null;
      pc.numerFormularza += 1;
      pc.haslo = { tytul: "Konto utworzone", adres: dane.adres, haslo: dane.haslo, idKonta: dane.id };
    });
  };
  return h("form", { klasa: "blok poczta-formularz", klucz: "poczta|formularz-konta", novalidate: true, "aria-label": "Nowe konto pocztowe", onsubmit: (e) => { e.preventDefault(); wyslij(); } },
    h("h2", { klasa: "k-h2" }, "Nowe konto"),
    h("div", { klasa: "poczta-siatka-formularza" },
      polePoczty({ nazwa: "konto-nazwa", etykieta: "Nazwa przed @", wartosc: f.nazwa, ustaw: (v) => { f.nazwa = v; }, autouzupelnianie: "off" }),
      wyborPoczty({ nazwa: "konto-domena", etykieta: "Domena", wartosc: f.domena_id, opcje: domeny.map((d) => ({ wartosc: d.id, tekst: "@" + d.nazwa })), ustaw: (v) => { f.domena_id = v; } }),
      polePoczty({ nazwa: "konto-opis", etykieta: "Opis (nieobowiązkowy)", wartosc: f.opis, ustaw: (v) => { f.opis = v; } }),
      polePoczty({ nazwa: "konto-limit", etykieta: "Limit skrzynki w MiB (nieobowiązkowy)", wartosc: f.limit, tryb: "decimal", ustaw: (v) => { f.limit = v; } }),
      polePoczty({ nazwa: "konto-haslo", etykieta: "Hasło (nieobowiązkowe)", haslo: true, wartosc: f.haslo, ustaw: (v) => { f.haslo = v; }, autouzupelnianie: "new-password", podpowiedz: "Puste pole oznacza hasło wygenerowane przez stronę." })),
    komunikatBlokuPoczty("poczta|komunikat-formularza"),
    h("p", { klasa: "przycisk-rzad" },
      h("button", { type: "submit", klasa: "przycisk okno-przycisk", klucz: "poczta|utworz-konto", disabled: pc.zajete ? true : null, opis: "Tworzy konto na serwerze pocztowym. Hasło zobaczysz tylko raz." }, pc.zajete === "konto-utworz" ? "Chwileczkę…" : "Utwórz konto"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "poczta|anuluj-konto", opis: "Zamyka formularz bez zmian.", onclick: () => { pc.formularz = null; pc.komunikat = null; odswiezWidok(); } }, "Anuluj")));
}

function formularzDomenyPoczty() {
  const pc = app.poczta;
  const f = pc.formularz;
  const wyslij = () => {
    if (!f.nazwa.trim()) { komunikatPoczty(false, "Wpisz nazwę domeny, np. przyklad.pl."); odswiezWidok(); return; }
    zmianaPoczty("domena-dodaj", "domena-dodaj", { nazwa: f.nazwa.trim(), opis: f.opis.trim() || null }, (dane) => {
      pc.formularz = null;
      pc.numerFormularza += 1;
      komunikatPoczty(true, "Dodano domenę " + dane.nazwa + ". Ustaw rekordy DNS na jej stronie.", "poczta-domena|" + dane.id);
      location.hash = adresDomenyPoczty(dane.id);
    });
  };
  return h("form", { klasa: "blok poczta-formularz", klucz: "poczta|formularz-domeny", novalidate: true, "aria-label": "Nowa domena pocztowa", onsubmit: (e) => { e.preventDefault(); wyslij(); } },
    h("h2", { klasa: "k-h2" }, "Nowa domena"),
    h("div", { klasa: "poczta-siatka-formularza" },
      polePoczty({ nazwa: "domena-nazwa", etykieta: "Nazwa domeny", wartosc: f.nazwa, wzor: "przyklad.pl", ustaw: (v) => { f.nazwa = v; } }),
      polePoczty({ nazwa: "domena-opis", etykieta: "Opis (nieobowiązkowy)", wartosc: f.opis, ustaw: (v) => { f.opis = v; } })),
    komunikatBlokuPoczty("poczta|komunikat-formularza"),
    h("p", { klasa: "przycisk-rzad" },
      h("button", { type: "submit", klasa: "przycisk okno-przycisk", klucz: "poczta|dodaj-domene", disabled: pc.zajete ? true : null, opis: "Dodaje domenę do serwera pocztowego. Rekordów DNS nie zmienia: pokażemy, które trzeba ustawić." }, pc.zajete === "domena-dodaj" ? "Chwileczkę…" : "Dodaj domenę"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "poczta|anuluj-domene", opis: "Zamyka formularz bez zmian.", onclick: () => { pc.formularz = null; pc.komunikat = null; odswiezWidok(); } }, "Anuluj")));
}

function otworzFormularzKonta(idDomeny) {
  const pc = app.poczta;
  pc.komunikat = null;
  pc.formularz = { rodzaj: "konto", domena_id: idDomeny || (domenyPoczty()[0] || {}).id || "", nazwa: "", opis: "", limit: "", haslo: "" };
  pc.numerFormularza += 1;
  odswiezWidok();
  const pole = id("poczta-konto-nazwa");
  if (pole) pole.focus();
}

function otworzFormularzDomeny() {
  const pc = app.poczta;
  pc.komunikat = null;
  pc.formularz = { rodzaj: "domena", nazwa: "", opis: "" };
  pc.numerFormularza += 1;
  odswiezWidok();
  const pole = id("poczta-domena-nazwa");
  if (pole) pole.focus();
}

function pasujeDoSzukania(k, wzor) {
  if (!wzor) return true;
  return [k.adres, k.nazwa, k.opis].concat(tablica(k.aliasy).map((a) => a.adres)).some((t) => pasujeDoTekstu(t, wzor));
}

function wierszKontaPoczty(k) {
  return h("tr", { klucz: "poczta|konto|" + k.id },
    h("td", { klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, h("a", { klasa: "tabela-plikow-nazwa", href: adresKontaPoczty(k.id), opis: "Otwiera stronę konta: hasło, limit, aliasy, wyłączenie i usunięcie." }, h("span", null, k.adres)),
      k.opis ? h("span", { klasa: "tabela-plikow-cel-dowiazania" }, k.opis) : null),
    h("td", { klasa: "tabela-plikow-kol-data poczta-kol-data", "data-etykieta": "Zajęte" }, rozmiarKontaPoczty(k)),
    h("td", { klasa: "tabela-plikow-kol-prawa poczta-kol-prawa", "data-etykieta": "Aliasy" }, k.aliasy.length ? ilosc(k.aliasy.length, "alias", "aliasy", "aliasów") : "—"),
    h("td", { "data-etykieta": "Stan" }, plakietkaKontaPoczty(k)),
    h("td", { klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, h("a", { klasa: "link-akcji", href: adresSkrzynki(k.id), opis: "Pokazuje wiadomości z tej skrzynki, tylko do odczytu." }, "Skrzynka")));
}

function blokDomenyPoczty(d, wzor) {
  const pc = app.poczta;
  const konta = tablica(d.konta).filter((k) => pasujeDoSzukania(k, wzor));
  if (wzor && !konta.length) return null;
  return h("section", { klasa: "blok", klucz: "poczta|domena|" + d.id, "aria-labelledby": "poczta-domena-" + d.id },
    h("div", { klasa: "eksplorator-pasek" },
      h("h2", { klasa: "k-h2", id: "poczta-domena-" + d.id }, d.nazwa, " ", d.wlaczona ? null : plakietka("uwaga", "Wyłączona", "Domena nie przyjmuje poczty.")),
      h("span", { klasa: "przycisk-rzad" },
        h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresDomenyPoczty(d.id), klucz: "poczta|dns|" + d.id, opis: "Pokazuje rekordy DNS (MX, SPF, DKIM, DMARC), które trzeba ustawić u dostawcy domeny." }, "Rekordy DNS"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|nowe-konto|" + d.id, disabled: pc.zajete ? true : null, opis: "Otwiera formularz nowego konta w tej domenie.", onclick: () => otworzFormularzKonta(d.id) }, ikona("plus"), "Dodaj konto"))),
    konta.length
      ? h("div", { klasa: "tabela-plikow-ramka", klucz: "poczta|ramka|" + d.id },
        h("table", { klasa: "tabela-plikow poczta-tabela", "aria-label": "Konta w domenie " + d.nazwa },
          h("thead", null, h("tr", null, h("th", { scope: "col", klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, "Adres"), h("th", { scope: "col", klasa: "tabela-plikow-kol-data poczta-kol-data" }, "Zajęte"), h("th", { scope: "col", klasa: "tabela-plikow-kol-prawa poczta-kol-prawa" }, "Aliasy"),
            h("th", { scope: "col" }, "Stan"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
          h("tbody", null, konta.map(wierszKontaPoczty))))
      : pustyKomunikat("W tej domenie nie ma jeszcze kont.", "info"));
}

function adresyCloudflare() {
  const cf = app.poczta.cf;
  return cf.dane && Array.isArray(cf.dane.adresy) ? cf.dane.adresy : [];
}

function otworzFormularzReguly(strefa) {
  const cf = app.poczta.cf;
  cf.komunikat = null;
  cf.formularz = { rodzaj: "regula", strefa_id: strefa.id, lokalna: "", nazwa: "", cele: new Set() };
  app.poczta.numerFormularza += 1;
  odswiezWidok();
}

function formularzReguly(strefa) {
  const pc = app.poczta;
  const cf = pc.cf;
  const f = cf.formularz;
  const cele = adresyCloudflare().filter((a) => a.konto_id === strefa.konto_id && a.zweryfikowany);
  const wyslij = () => {
    if (!f.lokalna.trim()) { cf.komunikat = { ok: false, tekst: "Wpisz nazwę adresu przed znakiem @." }; odswiezWidok(); return; }
    if (!f.cele.size) { cf.komunikat = { ok: false, tekst: "Zaznacz co najmniej jeden adres docelowy." }; odswiezWidok(); return; }
    zmianaCloudflare("regula", "regula-dodaj", { strefa_id: strefa.id, adres: f.lokalna.trim() + "@" + strefa.nazwa, cele: Array.from(f.cele), nazwa: f.nazwa.trim() || null }, () => {
      cf.formularz = null;
      cf.komunikat = { ok: true, tekst: "Dodano regułę przekazywania dla " + f.lokalna.trim() + "@" + strefa.nazwa + "." };
    });
  };
  return h("form", { klasa: "poczta-formularz poczta-formularz-wciety", klucz: "poczta|cf|formularz|" + strefa.id, novalidate: true, "aria-label": "Nowa reguła przekazywania w domenie " + strefa.nazwa, onsubmit: (e) => { e.preventDefault(); wyslij(); } },
    h("div", { klasa: "poczta-siatka-formularza" },
      polePoczty({ nazwa: "regula-lokalna", etykieta: "Adres w domenie @" + strefa.nazwa, wartosc: f.lokalna, ustaw: (v) => { f.lokalna = v; }, wzor: "biuro" }),
      polePoczty({ nazwa: "regula-nazwa", etykieta: "Nazwa reguły (nieobowiązkowa)", wartosc: f.nazwa, ustaw: (v) => { f.nazwa = v; } })),
    cele.length
      ? h("fieldset", { klasa: "pole-wyboru", klucz: "poczta|cf|cele|" + strefa.id },
        h("legend", null, "Przekazuj na adresy"),
        cele.map((a) => h("label", { klasa: "poczta-wybor-adresu", klucz: "poczta|cf|cel|" + a.id }, h("input", { type: "checkbox", klucz: "poczta|cf|cel-pole|" + a.id + "|" + pc.numerFormularza, checked: f.cele.has(a.email) ? true : null,
          onchange: (e) => { if (e.target.checked) f.cele.add(a.email); else f.cele.delete(a.email); } }), h("span", null, a.email))))
      : komunikat("info", "Najpierw dodaj i potwierdź adres docelowy w sekcji „Adresy docelowe”."),
    cf.komunikat && !cf.komunikat.ok ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "poczta|cf|blad-formularza" }, ikona("krytyczne"), h("span", null, cf.komunikat.tekst)) : null,
    h("p", { klasa: "przycisk-rzad" },
      h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|cf|dodaj-regule|" + strefa.id, disabled: cf.zajete ? true : null, opis: "Dodaje regułę w Cloudflare: poczta na ten adres będzie przekazywana na wskazane adresy." }, cf.zajete === "regula" ? "Chwileczkę…" : "Dodaj regułę"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|cf|anuluj-regule|" + strefa.id, opis: "Zamyka formularz bez zmian.", onclick: () => { cf.formularz = null; cf.komunikat = null; odswiezWidok(); } }, "Anuluj")));
}

async function zmianaCloudflare(klucz, sciezka, cialo, poSukcesie) {
  const cf = app.poczta.cf;
  if (cf.zajete) return;
  cf.zajete = klucz;
  cf.komunikat = null;
  odswiezWidok();
  const w = await zapytaniePoczty("cloudflare/" + sciezka, cialo);
  cf.zajete = null;
  cf.usuwanie = null;
  if (w.ok) {
    if (poSukcesie) poSukcesie(w.dane);
    pobierzCloudflare(true);
  } else if (w.blad) cf.komunikat = { ok: false, tekst: w.blad };
  odswiezWidok();
}

function przyciskUsunieciaCloudflare(klucz, etykieta, opis, wykonaj) {
  const cf = app.poczta.cf;
  if (cf.usuwanie !== klucz) return h("button", { type: "button", klasa: "link-akcji link-akcji-niebezpieczny", klucz: "poczta|cf|usun|" + klucz, disabled: cf.zajete ? true : null, opis, onclick: () => { cf.usuwanie = klucz; cf.komunikat = null; odswiezWidok(); } }, "Usuń");
  return h("span", { klasa: "przycisk-rzad", klucz: "poczta|cf|potwierdz|" + klucz },
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: cf.zajete ? true : null, opis: "Usuwa na stałe: " + etykieta + ". Nie da się tego cofnąć.", onclick: wykonaj }, cf.zajete === klucz ? "Usuwam…" : "Usuń na stałe"),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Rezygnuje z usunięcia.", onclick: () => { cf.usuwanie = null; odswiezWidok(); } }, "Anuluj"));
}

function opisAkcjiReguly(r) {
  if (r.akcja === "forward") return "→ " + r.cele.join(", ");
  if (r.akcja === "drop") return "Odrzucana";
  return tekstLub(r.akcja, "—");
}

function wierszReguly(strefa, r) {
  const cf = app.poczta.cf;
  const usun = () => zmianaCloudflare("regula|" + r.id, "regula-usun", { strefa_id: strefa.id, regula_id: r.id }, () => { cf.komunikat = { ok: true, tekst: "Usunięto regułę." }; });
  return h("tr", { klucz: "poczta|cf|regula|" + r.id },
    h("td", { klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, h("span", { klasa: "tabela-plikow-nazwa" }, h("span", null, tekstLub(r.adres, "(wiele adresów)"))), r.nazwa ? h("span", { klasa: "tabela-plikow-cel-dowiazania" }, r.nazwa) : null),
    h("td", { "data-etykieta": "Dokąd" }, opisAkcjiReguly(r), r.wlaczona ? null : [" ", plakietka("neutralna", "Wyłączona")]),
    h("td", { klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, przyciskUsunieciaCloudflare("regula|" + r.id, "reguła " + tekstLub(r.adres, r.nazwa), "Usuwa regułę przekazywania. Poczta na ten adres przestanie być przekazywana.", usun)));
}

function blokStrefyCloudflare(strefa) {
  const cf = app.poczta.cf;
  const aktywny = cf.formularz && cf.formularz.rodzaj === "regula" && cf.formularz.strefa_id === strefa.id;
  const reguly = tablica(strefa.reguly);
  return h("section", { klasa: "blok", klucz: "poczta|cf|strefa|" + strefa.id, "aria-labelledby": "poczta-cf-" + strefa.id },
    h("div", { klasa: "eksplorator-pasek" },
      h("h3", { klasa: "k-h3", id: "poczta-cf-" + strefa.id }, strefa.nazwa, " ",
        strefa.blad ? plakietka("uwaga", "Brak dostępu", strefa.blad)
          : (!strefa.routing ? plakietka("neutralna", "Stan nieznany", "Klucz dostępu do Cloudflare nie czyta ustawień przekazywania, ale reguły są widoczne.")
            : (strefa.routing.wlaczony ? plakietka("ok", "Przekazywanie włączone", "Cloudflare przyjmuje pocztę tej domeny i przekazuje ją według reguł.") : plakietka("neutralna", "Przekazywanie wyłączone", "Cloudflare nie obsługuje poczty tej domeny.")))),
      strefa.blad ? null : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|cf|nowa-regula|" + strefa.id, disabled: cf.zajete ? true : null, opis: "Otwiera formularz nowej reguły przekazywania.", onclick: () => otworzFormularzReguly(strefa) }, ikona("plus"), "Dodaj regułę")),
    strefa.blad ? komunikat("uwaga", strefa.blad) : [
      aktywny ? formularzReguly(strefa) : null,
      reguly.length
        ? h("div", { klasa: "tabela-plikow-ramka", klucz: "poczta|cf|ramka|" + strefa.id },
          h("table", { klasa: "tabela-plikow poczta-tabela", "aria-label": "Reguły przekazywania w domenie " + strefa.nazwa },
            h("thead", null, h("tr", null, h("th", { scope: "col", klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, "Adres"), h("th", { scope: "col" }, "Dokąd"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
            h("tbody", null, reguly.map((r) => wierszReguly(strefa, r)))))
        : pustyKomunikat("Ta domena nie ma jeszcze reguł przekazywania.", "info"),
      strefa.catch_all ? h("p", { klasa: "przyciszone", klucz: "poczta|cf|catch|" + strefa.id }, "Pozostała poczta: " + (strefa.catch_all.wlaczona ? opisAkcjiReguly(strefa.catch_all) : "nieobsługiwana (reguła ogólna wyłączona)") + ".") : null]);
}

function blokAdresowDocelowych() {
  const cf = app.poczta.cf;
  const adresy = adresyCloudflare();
  const f = cf.formularz && cf.formularz.rodzaj === "adres" ? cf.formularz : null;
  const dodaj = () => {
    const kontoId = (tablica(cf.dane && cf.dane.strefy).find((s) => s.konto_id) || {}).konto_id;
    const email = f ? f.email.trim() : "";
    if (!email) { cf.komunikat = { ok: false, tekst: "Wpisz adres e-mail." }; odswiezWidok(); return; }
    zmianaCloudflare("adres", "adres-dodaj", { konto_id: kontoId, email }, () => {
      cf.formularz = null;
      app.poczta.numerFormularza += 1;
      cf.komunikat = { ok: true, tekst: "Cloudflare wysłał na adres " + email + " wiadomość z linkiem potwierdzającym. Reguły mogą używać adresu po potwierdzeniu." };
    });
  };
  return h("section", { klasa: "blok", klucz: "poczta|cf|adresy", "aria-labelledby": "poczta-cf-adresy" },
    h("h3", { klasa: "k-h3", id: "poczta-cf-adresy" }, "Adresy docelowe"),
    adresy.length
      ? h("div", { klasa: "tabela-plikow-ramka", klucz: "poczta|cf|ramka-adresow" },
        h("table", { klasa: "tabela-plikow poczta-tabela", "aria-label": "Adresy docelowe przekazywania" },
          h("thead", null, h("tr", null, h("th", { scope: "col", klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, "Adres"), h("th", { scope: "col" }, "Stan"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
          h("tbody", null, adresy.map((a) => h("tr", { klucz: "poczta|cf|adres|" + a.id },
            h("td", { klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, h("span", { klasa: "tabela-plikow-nazwa" }, h("span", null, a.email))),
            h("td", { "data-etykieta": "Stan" }, a.zweryfikowany ? plakietka("ok", "Potwierdzony", "Adres potwierdził odbiór i może być celem reguł.") : plakietka("uwaga", "Czeka na potwierdzenie", "Właściciel adresu musi kliknąć link z wiadomości od Cloudflare.")),
            h("td", { klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, przyciskUsunieciaCloudflare("adres|" + a.id, "adres " + a.email,
              "Usuwa adres docelowy. Reguły, które go używają, przestaną przekazywać pocztę na ten adres.", () => zmianaCloudflare("adres|" + a.id, "adres-usun", { konto_id: a.konto_id, adres_id: a.id }, () => { cf.komunikat = { ok: true, tekst: "Usunięto adres " + a.email + "." }; }))))))))
      : pustyKomunikat("Nie ma jeszcze adresów docelowych.", "info"),
    f
      ? h("form", { klasa: "przycisk-rzad eksplorator-idz-do", klucz: "poczta|cf|formularz-adresu", novalidate: true, "aria-label": "Nowy adres docelowy", onsubmit: (e) => { e.preventDefault(); dodaj(); } },
        polePoczty({ nazwa: "adres-email", etykieta: "Adres e-mail", typ: "email", wartosc: f.email, ustaw: (v) => { f.email = v; }, autouzupelnianie: "off" }),
        h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|cf|dodaj-adres", disabled: cf.zajete ? true : null, opis: "Dodaje adres w Cloudflare i wysyła na niego link potwierdzający." }, cf.zajete === "adres" ? "Chwileczkę…" : "Dodaj adres"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Zamyka formularz bez zmian.", onclick: () => { cf.formularz = null; cf.komunikat = null; odswiezWidok(); } }, "Anuluj"))
      : h("p", null, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|cf|nowy-adres", disabled: cf.zajete ? true : null, opis: "Otwiera formularz nowego adresu docelowego.",
        onclick: () => { cf.formularz = { rodzaj: "adres", email: "" }; cf.komunikat = null; app.poczta.numerFormularza += 1; odswiezWidok(); } }, ikona("plus"), "Dodaj adres docelowy")));
}

function blokCloudflare() {
  const cf = app.poczta.cf;
  const d = cf.dane;
  let tresc;
  if (!cf.pobrano || (cf.trwa && !d)) tresc = h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|cf|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję strefy Cloudflare…");
  else if (cf.blad && !d) tresc = komunikat("krytyczne", cf.blad);
  else if (d && !d.dostepny) tresc = komunikat("uwaga", d.powod || "Przekazywanie poczty w Cloudflare jest niedostępne.");
  else if (d && !tablica(d.strefy).length) tresc = pustyKomunikat("Klucz dostępu do Cloudflare nie widzi żadnej strefy.", "info");
  else tresc = [tablica(d.strefy).map(blokStrefyCloudflare), blokAdresowDocelowych()];
  const komunikatCf = cf.komunikat && (cf.komunikat.ok || !cf.formularz) ? h("p", { klasa: cf.komunikat.ok ? "okno-sukces" : "pole-blad", rola: cf.komunikat.ok ? "status" : "alert", klucz: "poczta|cf|komunikat" }, ikona(cf.komunikat.ok ? "ok" : "krytyczne"), h("span", null, cf.komunikat.tekst)) : null;
  return h("section", { klasa: "poczta-cloudflare", klucz: "poczta|cloudflare", "aria-labelledby": "poczta-cloudflare-tytul" },
    h("div", { klasa: "eksplorator-pasek" },
      h("div", null, h("p", { klasa: "k-kicker" }, "Domeny bez własnych skrzynek"), h("h2", { klasa: "k-h2", id: "poczta-cloudflare-tytul" }, "Przekazywanie poczty (Cloudflare)")),
      h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "poczta|cf|odswiez", etykieta: "Odśwież przekazywanie", opis: "Wczytuje reguły i adresy z Cloudflare od nowa.", onclick: () => pobierzCloudflare(true) }, ikona("odswiez"))),
    komunikatCf, tresc);
}

export function widokPoczta() {
  const pc = app.poczta;
  const baza = { tytul: "Poczta", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Poczta" }], kicker: "Serwer pocztowy", h1: "Poczta", lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!pocztaWStanie()) return Object.assign(baza, { tresc: [komunikat("info", KOMUNIKAT_BEZ_POCZTY)] });
  if (!pc.pobrano) pobierzPoczte(false);
  if (!pc.cf.pobrano) pobierzCloudflare(false);
  const konta = kontaPoczty();
  const akcjePasma = [
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|dodaj-konto", disabled: !domenyPoczty().length || pc.zajete ? true : null, opis: "Otwiera formularz nowego konta pocztowego.", onclick: () => otworzFormularzKonta(null) }, ikona("plus"), "Dodaj konto"),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|dodaj-domene-przycisk", disabled: pc.zajete ? true : null, opis: "Otwiera formularz nowej domeny pocztowej.", onclick: () => otworzFormularzDomeny() }, ikona("plus"), "Dodaj domenę"),
    h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "poczta|odswiez", etykieta: "Odśwież pocztę", opis: "Wczytuje domeny i konta z serwera pocztowego od nowa.", onclick: () => { pobierzPoczte(true); pobierzCloudflare(true); } }, ikona("odswiez")),
  ];
  const statystykiPoczty = pc.dane ? [
    { etykieta: "Domeny", wartosc: String(domenyPoczty().length), opis: "Domeny obsługiwane przez serwer pocztowy." },
    { etykieta: "Konta", wartosc: String(konta.length), opis: "Wszystkie konta pocztowe, także administracyjne." },
    { etykieta: "Zajęte miejsce", wartosc: bajty(konta.reduce((suma, k) => suma + (k.rozmiar_b || 0), 0)), slowna: true, opis: "Suma miejsca zajętego przez skrzynki." },
    { etykieta: "Wyłączone", wartosc: String(konta.filter((k) => k.wylaczone).length), opis: "Konta, które nie mogą się zalogować." },
  ] : null;
  let zawartosc;
  if (!pc.pobrano || (pc.trwa && !pc.dane)) zawartosc = h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję domeny i konta…");
  else if (pc.blad && !pc.dane) zawartosc = komunikat("krytyczne", pc.blad, h("p", null, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Próbuje wczytać dane jeszcze raz.", onclick: () => pobierzPoczte(true) }, "Spróbuj ponownie")));
  else if (!domenyPoczty().length) zawartosc = pustyKomunikat("Serwer pocztowy nie ma jeszcze żadnej domeny.", "info");
  else {
    const wzor = pc.szukaj.trim();
    const bloki = domenyPoczty().map((d) => blokDomenyPoczty(d, wzor)).filter(Boolean);
    zawartosc = bloki.length ? bloki : h("p", { klasa: "komunikat-pusty", klucz: "poczta|brak-wynikow" }, ikona("info"), "Żadne konto nie pasuje do wyszukiwania.");
  }
  const szukanie = pc.dane ? h("div", { klasa: "przycisk-rzad eksplorator-idz-do", klucz: "poczta|szukanie" },
    h("div", { klasa: "pole-szukaj-opakowanie" }, ikona("lupa"), h("input", { type: "search", klasa: "pole-szukaj", klucz: "poczta|szukaj", placeholder: "Szukaj konta, aliasu lub opisu", "aria-label": "Szukaj konta, aliasu lub opisu", opis: "Filtruje konta po adresie, aliasie i opisie.", wartosc: pc.szukaj, autocomplete: "off",
      oninput: (e) => { pc.szukaj = e.target.value; odswiezWidok(); } }))) : null;
  const formularz = pc.formularz && pc.formularz.rodzaj === "konto" ? formularzKontaPoczty() : (pc.formularz && pc.formularz.rodzaj === "domena" ? formularzDomenyPoczty() : null);
  return Object.assign(baza, {
    statystyki: statystykiPoczty, akcjePasma,
    tresc: [blokHasla(), formularz ? null : komunikatBlokuPoczty("poczta|komunikat"), formularz, szukanie, pc.blad && pc.dane ? komunikat("uwaga", pc.blad) : null, zawartosc, blokCloudflare()],
  });
}

/* --- strona konta --- */
function stanFormularzaKonta(k) {
  const pc = app.poczta;
  if (!pc.formularz || pc.formularz.rodzaj !== "konto-ustawienia" || pc.formularz.id !== k.id) {
    pc.formularz = { rodzaj: "konto-ustawienia", id: k.id, haslo: "", limit: k.limit_b ? String(Math.round((k.limit_b / BAJTOW_W_MIB) * 100) / 100) : "", alias: "", aliasDomena: k.domena_id, usuwanie: false };
    pc.numerFormularza += 1;
  }
  return pc.formularz;
}

function blokHaslaKonta(k, f) {
  const pc = app.poczta;
  const ustaw = (haslo) => zmianaPoczty("konto-haslo", "konto-haslo", { id: k.id, haslo: haslo || null }, (dane) => {
    pc.haslo = { tytul: "Hasło zmienione", adres: dane.adres, haslo: dane.haslo, idKonta: null };
    f.haslo = "";
    pc.numerFormularza += 1;
  });
  return blok({ klucz: "poczta|konto|haslo", tytul: "Hasło" },
    h("form", { klasa: "profil-formularz-profilu", klucz: "poczta|konto|haslo-form", novalidate: true, "aria-label": "Zmiana hasła konta", onsubmit: (e) => { e.preventDefault(); ustaw(f.haslo); } },
      polePoczty({ nazwa: "konto-nowe-haslo", etykieta: "Własne hasło (co najmniej 12 znaków)", haslo: true, wartosc: f.haslo, ustaw: (v) => { f.haslo = v; }, autouzupelnianie: "new-password" }),
      h("p", { klasa: "przycisk-rzad" },
        h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|konto|ustaw-haslo", disabled: pc.zajete ? true : null, opis: "Ustawia hasło, które wpisałeś. Strona go nie zapisuje." }, "Ustaw to hasło"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|konto|generuj-haslo", disabled: pc.zajete ? true : null, opis: "Ustawia losowe hasło i pokazuje je raz do skopiowania. Dotychczasowe hasło przestaje działać.", onclick: () => ustaw("") },
          pc.zajete === "konto-haslo" ? "Chwileczkę…" : "Wygeneruj nowe hasło"))));
}

function blokLimituKonta(k, f) {
  const pc = app.poczta;
  const zapisz = (limit) => {
    if (Number.isNaN(limit)) { komunikatPoczty(false, "Limit skrzynki musi być liczbą MiB większą od zera."); odswiezWidok(); return; }
    zmianaPoczty("konto-limit", "konto-limit", { id: k.id, limit_b: limit }, () => { komunikatPoczty(true, limit ? "Ustawiono limit " + bajty(limit) + "." : "Zdjęto limit skrzynki."); if (!limit) { f.limit = ""; pc.numerFormularza += 1; } });
  };
  return blok({ klucz: "poczta|konto|limit", tytul: "Limit skrzynki" },
    h("form", { klasa: "profil-formularz-profilu", klucz: "poczta|konto|limit-form", novalidate: true, "aria-label": "Limit skrzynki", onsubmit: (e) => { e.preventDefault(); zapisz(mibNaBajty(f.limit)); } },
      polePoczty({ nazwa: "konto-limit-mb", etykieta: "Limit w MiB", wartosc: f.limit, tryb: "decimal", ustaw: (v) => { f.limit = v; }, podpowiedz: k.limit_b ? "Teraz: " + bajty(k.limit_b) + "." : "Teraz: bez limitu." }),
      h("p", { klasa: "przycisk-rzad" },
        h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|konto|zapisz-limit", disabled: pc.zajete ? true : null, opis: "Ustawia największy rozmiar skrzynki." }, "Zapisz limit"),
        k.limit_b ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|konto|zdejmij-limit", disabled: pc.zajete ? true : null, opis: "Usuwa limit: skrzynka może rosnąć bez ograniczenia.", onclick: () => zapisz(null) }, "Zdejmij limit") : null)));
}

function blokAliasowKonta(k, f) {
  const pc = app.poczta;
  const dodaj = () => {
    if (!f.alias.trim()) { komunikatPoczty(false, "Wpisz nazwę aliasu przed znakiem @."); odswiezWidok(); return; }
    zmianaPoczty("alias-dodaj", "alias-dodaj", { id: k.id, nazwa: f.alias.trim(), domena_id: f.aliasDomena }, (dane) => { f.alias = ""; pc.numerFormularza += 1; komunikatPoczty(true, "Dodano alias " + dane.alias + "."); });
  };
  const usun = (a) => zmianaPoczty("alias-usun|" + a.adres, "alias-usun", { id: k.id, nazwa: a.nazwa, domena_id: a.domena_id }, () => { pc.usuwanie = null; komunikatPoczty(true, "Usunięto alias " + a.adres + "."); });
  return blok({ klucz: "poczta|konto|aliasy", tytul: "Aliasy" },
    k.aliasy.length
      ? h("ul", { klasa: "poczta-lista-aliasow", klucz: "poczta|konto|lista-aliasow" }, k.aliasy.map((a) => h("li", { klucz: "poczta|konto|alias|" + a.adres },
        h("span", { klasa: "mono okno-mono" }, opisAliasuPoczty(a)),
        pc.usuwanie === "alias|" + a.adres
          ? h("span", { klasa: "przycisk-rzad" },
            h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", disabled: pc.zajete ? true : null, opis: "Usuwa alias " + a.adres + ". Poczta wysłana na ten adres przestanie dochodzić.", onclick: () => usun(a) }, "Usuń alias"),
            h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Rezygnuje z usunięcia.", onclick: () => { pc.usuwanie = null; odswiezWidok(); } }, "Anuluj"))
          : h("button", { type: "button", klasa: "link-akcji link-akcji-niebezpieczny", disabled: pc.zajete ? true : null, opis: "Usuwa alias " + a.adres + ".", onclick: () => { pc.usuwanie = "alias|" + a.adres; pc.komunikat = null; odswiezWidok(); } }, "Usuń"))))
      : h("p", { klasa: "przyciszone", klucz: "poczta|konto|brak-aliasow" }, "To konto nie ma aliasów."),
    h("form", { klasa: "przycisk-rzad eksplorator-idz-do", klucz: "poczta|konto|alias-form", novalidate: true, "aria-label": "Nowy alias", onsubmit: (e) => { e.preventDefault(); dodaj(); } },
      polePoczty({ nazwa: "konto-alias", etykieta: "Nazwa aliasu", wartosc: f.alias, ustaw: (v) => { f.alias = v; } }),
      wyborPoczty({ nazwa: "konto-alias-domena", etykieta: "Domena", wartosc: f.aliasDomena, opcje: domenyPoczty().map((d) => ({ wartosc: d.id, tekst: "@" + d.nazwa })), ustaw: (v) => { f.aliasDomena = v; } }),
      h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "poczta|konto|dodaj-alias", disabled: pc.zajete ? true : null, opis: "Dodaje drugi adres, z którego poczta trafia do tej skrzynki." }, pc.zajete === "alias-dodaj" ? "Chwileczkę…" : "Dodaj alias")));
}

function blokWylaczeniaKonta(k) {
  const pc = app.poczta;
  const wlaczone = !k.wylaczone;
  return blok({ klucz: "poczta|konto|wylaczenie", tytul: "Logowanie" },
    h("p", null, wlaczone ? "Konto może się logować." : "Konto jest wyłączone: nie można się zalogować, ale poczta nadal dochodzi."),
    h("p", null, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|konto|przelacz", disabled: pc.zajete ? true : null,
      opis: wlaczone ? "Blokuje logowanie na to konto. Poczta nadal dochodzi, a konto można włączyć z powrotem." : "Pozwala znowu logować się na to konto.",
      onclick: () => zmianaPoczty("konto-wlacz", "konto-wlacz", { id: k.id, wlaczone: !wlaczone }, () => { komunikatPoczty(true, wlaczone ? "Wyłączono konto." : "Włączono konto."); }) },
    pc.zajete === "konto-wlacz" ? "Chwileczkę…" : (wlaczone ? "Wyłącz konto" : "Włącz konto"))));
}

function blokUsunieciaKonta(k, f) {
  const pc = app.poczta;
  return blok({ klucz: "poczta|konto|usuniecie", tytul: "Usunięcie konta" },
    !f.usuwanie
      ? h("p", null, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", klucz: "poczta|konto|usun", disabled: pc.zajete ? true : null, opis: "Zaczyna usuwanie konta. Przed usunięciem poprosi o potwierdzenie.", onclick: () => { f.usuwanie = true; pc.komunikat = null; pc.numerFormularza += 1; odswiezWidok(); } }, "Usuń konto…"))
      : h("form", { klasa: "profil-formularz-profilu", klucz: "poczta|konto|usun-form", novalidate: true, "aria-label": "Potwierdzenie usunięcia konta", onsubmit: (e) => {
        e.preventDefault();
        zmianaPoczty("konto-usun", "konto-usun", { id: k.id }, () => { pc.formularz = null; komunikatPoczty(true, "Usunięto konto " + k.adres + ".", "poczta"); location.hash = adresPoczty(); });
      } },
      h("p", { klasa: "pole-blad", klucz: "poczta|konto|ostrzezenie" }, ikona("krytyczne"), h("span", null, "Konto i wszystkie jego wiadomości zostaną usunięte. Nie da się tego cofnąć.")),
      h("p", { klasa: "przycisk-rzad" },
        h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-niebezpieczny", klucz: "poczta|konto|usun-na-stale", "aria-disabled": pc.zajete ? "true" : null, disabled: pc.zajete ? true : null,
          opis: "Usuwa konto " + k.adres + " na stałe razem z wszystkimi wiadomościami. Tego nie da się cofnąć." }, pc.zajete === "konto-usun" ? "Usuwam…" : "Usuń konto na stałe"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "poczta|konto|anuluj-usuniecie", opis: "Rezygnuje z usunięcia konta.", onclick: () => { f.usuwanie = false; pc.numerFormularza += 1; odswiezWidok(); } }, "Anuluj"))));
}

export function widokKontaPoczty(t) {
  const pc = app.poczta;
  const k = kontoPoczty(t.id);
  const baza = { tytul: k ? k.adres : "Konto pocztowe", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Poczta", adres: adresPoczty() }, { tekst: k ? k.adres : "Konto" }], kicker: "Konto pocztowe", h1: k ? k.adres : "Konto pocztowe", lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!pocztaWStanie()) return Object.assign(baza, { tresc: [komunikat("info", KOMUNIKAT_BEZ_POCZTY)] });
  if (!pc.pobrano) pobierzPoczte(false);
  if (!k) {
    return Object.assign(baza, { tresc: [!pc.pobrano || pc.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję konto…")
      : (pc.blad ? komunikat("krytyczne", pc.blad) : komunikat("info", "Nie ma takiego konta. Mogło zostać usunięte.", h("p", null, h("a", { href: adresPoczty() }, "Wróć do poczty"))))] });
  }
  const f = stanFormularzaKonta(k);
  const kafle = [
    { etykieta: "Zajęte", wartosc: bajty(k.rozmiar_b), slowna: true, kontekst: k.limit_b ? "z " + bajty(k.limit_b) : "bez limitu" },
    { etykieta: "Aliasy", wartosc: String(k.aliasy.length) },
    { etykieta: "Stan", wartosc: k.administrator ? "Administrator" : (k.wylaczone ? "Wyłączone" : (k.limit_b && k.rozmiar_b >= 0.9 * k.limit_b ? "Prawie pełne" : "Aktywne")), slowna: true },
    { etykieta: "Utworzone", wartosc: dataGodzina(k.utworzono) || "—", slowna: true },
  ];
  const zmiany = [
    k.administrator ? komunikat("krytyczne", "To konto administracyjne serwera pocztowego, którego używa diagnostyka. Zmiana jego hasła, wyłączenie albo usunięcie odetnie diagnostykę od serwera pocztowego: strona Poczta przestanie działać, dopóki konta nie naprawisz w konsoli serwera pocztowego.") : null,
    blokHaslaKonta(k, f), blokLimituKonta(k, f), blokAliasowKonta(k, f), blokWylaczeniaKonta(k), blokUsunieciaKonta(k, f),
  ];
  return Object.assign(baza, {
    statystyki: kafle,
    akcjePasma: [h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresSkrzynki(k.id), klucz: "poczta|konto|skrzynka", opis: "Pokazuje wiadomości z tej skrzynki, tylko do odczytu." }, "Otwórz skrzynkę")],
    tresc: [blokHasla(), komunikatBlokuPoczty("poczta|komunikat"), k.opis ? h("p", { klasa: "przyciszone", klucz: "poczta|konto|opis" }, k.opis) : null].concat(zmiany),
  });
}

/* --- strona domeny: rekordy DNS --- */
async function pobierzDnsDomeny(idDomeny) {
  const pc = app.poczta;
  const wpis = pc.dns[idDomeny] || (pc.dns[idDomeny] = { dane: null, blad: null, trwa: false });
  if (wpis.trwa || wpis.dane) return;
  wpis.trwa = true;
  const w = await zapytaniePoczty("domena-dns", { id: idDomeny });
  wpis.trwa = false;
  if (w.ok) { wpis.dane = w.dane; wpis.blad = null; } else wpis.blad = w.blad || "Nie udało się wczytać rekordów DNS.";
  odswiezWidokPoczty();
}

function tabelaDns(rekordy) {
  return h("div", { klasa: "tabela-plikow-ramka" },
    h("table", { klasa: "tabela-plikow poczta-tabela poczta-tabela-dns", "aria-label": "Rekordy DNS" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Typ"), h("th", { scope: "col", klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, "Nazwa"), h("th", { scope: "col" }, "Wartość"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
      h("tbody", null, rekordy.map((r, i) => h("tr", { klucz: "poczta|dns|" + r.nazwa + "|" + r.typ + "|" + i },
        h("td", { "data-etykieta": "Typ" }, r.typ),
        h("td", { klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa mono okno-mono", "data-etykieta": "Nazwa" }, r.nazwa),
        h("td", { klasa: "mono okno-mono poczta-wartosc-dns", "data-etykieta": "Wartość" }, r.wartosc),
        h("td", { klasa: "tabela-plikow-kol-akcje poczta-kol-akcje" }, przyciskKopiuj(r.wartosc, "poczta|dns|kopiuj|" + i + r.nazwa, "Kopiuje wartość rekordu do schowka.")))))));
}

function blokUsunieciaDomeny(d) {
  const pc = app.poczta;
  const f = pc.formularz && pc.formularz.rodzaj === "domena-usuniecie" && pc.formularz.id === d.id ? pc.formularz : null;
  const konta = tablica(d.konta).length;
  if (konta) return blok({ klucz: "poczta|domena|usuniecie", tytul: "Usunięcie domeny" }, komunikat("info", "Domena ma jeszcze " + ilosc(konta, "konto", "konta", "kont") + ". Usuń je najpierw."));
  return blok({ klucz: "poczta|domena|usuniecie", tytul: "Usunięcie domeny" },
    !f
      ? h("p", null, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", klucz: "poczta|domena|usun", disabled: pc.zajete ? true : null, opis: "Zaczyna usuwanie domeny. Przed usunięciem poprosi o potwierdzenie.", onclick: () => { pc.formularz = { rodzaj: "domena-usuniecie", id: d.id }; pc.komunikat = null; pc.numerFormularza += 1; odswiezWidok(); } }, "Usuń domenę…"))
      : h("form", { klasa: "profil-formularz-profilu", klucz: "poczta|domena|usun-form", novalidate: true, "aria-label": "Potwierdzenie usunięcia domeny", onsubmit: (e) => {
        e.preventDefault();
        zmianaPoczty("domena-usun", "domena-usun", { id: d.id }, () => { pc.formularz = null; komunikatPoczty(true, "Usunięto domenę " + d.nazwa + ".", "poczta"); location.hash = adresPoczty(); });
      } },
      h("p", { klasa: "pole-blad" }, ikona("krytyczne"), h("span", null, "Domena przestanie przyjmować pocztę. Rekordów DNS nie zmieniamy.")),
      h("p", { klasa: "przycisk-rzad" },
        h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-niebezpieczny", klucz: "poczta|domena|usun-na-stale", "aria-disabled": pc.zajete ? "true" : null, disabled: pc.zajete ? true : null, opis: "Usuwa domenę " + d.nazwa + " na stałe. Tego nie da się cofnąć." }, pc.zajete === "domena-usun" ? "Usuwam…" : "Usuń domenę na stałe"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", opis: "Rezygnuje z usunięcia domeny.", onclick: () => { pc.formularz = null; pc.numerFormularza += 1; odswiezWidok(); } }, "Anuluj"))));
}

export function widokDomenyPoczty(t) {
  const pc = app.poczta;
  const d = domenaPoczty(t.id);
  const baza = { tytul: d ? d.nazwa : "Domena pocztowa", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Poczta", adres: adresPoczty() }, { tekst: d ? d.nazwa : "Domena" }], kicker: "Domena pocztowa", h1: d ? d.nazwa : "Domena pocztowa", lead: null };
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!pocztaWStanie()) return Object.assign(baza, { tresc: [komunikat("info", KOMUNIKAT_BEZ_POCZTY)] });
  if (!pc.pobrano) pobierzPoczte(false);
  if (!d) {
    return Object.assign(baza, { tresc: [!pc.pobrano || pc.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję domenę…")
      : (pc.blad ? komunikat("krytyczne", pc.blad) : komunikat("info", "Nie ma takiej domeny.", h("p", null, h("a", { href: adresPoczty() }, "Wróć do poczty"))))] });
  }
  pobierzDnsDomeny(d.id);
  const dns = pc.dns[d.id];
  let rekordy;
  if (!dns || (!dns.dane && !dns.blad)) rekordy = h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|dns|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję rekordy DNS…");
  else if (!dns.dane) rekordy = komunikat("krytyczne", dns.blad, h("p", null, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Próbuje wczytać rekordy jeszcze raz.", onclick: () => { dns.blad = null; odswiezWidok(); pobierzDnsDomeny(d.id); } }, "Spróbuj ponownie")));
  else {
    const brakuje = tablica(dns.dane.brakuje).map((r) => NAZWY_BRAKUJACYCH_DNS[r] || r);
    rekordy = [
      brakuje.length ? komunikat("uwaga", "Serwer pocztowy nie podaje rekordów: " + brakuje.join(", ") + ". Dopisz je w konsoli serwera.") : null,
      RODZAJE_DNS.map(([rodzaj, tytul]) => {
        const lista = tablica(dns.dane.rekordy).filter((r) => r.rodzaj === rodzaj);
        return lista.length ? blok({ klucz: "poczta|dns|grupa|" + rodzaj, tytul, poziom: "h3", klasaTytulu: "k-h3" }, tabelaDns(lista)) : null;
      })];
  }
  return Object.assign(baza, {
    statystyki: [{ etykieta: "Konta", wartosc: String(tablica(d.konta).length) }, { etykieta: "Stan", wartosc: d.wlaczona ? "Włączona" : "Wyłączona", slowna: true }],
    tresc: [komunikatBlokuPoczty("poczta|komunikat"), blok({ klucz: "poczta|dns", kicker: "Ustaw u dostawcy domeny", tytul: "Rekordy DNS" }, rekordy), blokUsunieciaDomeny(d)],
  });
}

/* --- skrzynka: foldery, wiadomości, treść --- */
async function pobierzFolderySkrzynki(konto) {
  const sk = app.poczta.skrzynka;
  if (sk.trwaFolderow === konto) return;
  sk.trwaFolderow = konto;
  const w = await zapytaniePoczty("foldery", { konto }, CZAS.limitStan * 10);
  if (sk.trwaFolderow !== konto) return;
  sk.trwaFolderow = false;
  sk.konto = konto;
  sk.foldery = w.ok ? w.dane.foldery : null;
  sk.bladFolderow = w.ok ? null : w.blad;
  odswiezWidokPoczty();
}

async function pobierzListeSkrzynki(klucz, parametry) {
  const sk = app.poczta.skrzynka;
  if (sk.trwaListy === klucz) return;
  sk.trwaListy = klucz;
  const w = await zapytaniePoczty("wiadomosci", parametry, CZAS.limitStan * 10);
  if (sk.trwaListy !== klucz) return;
  sk.trwaListy = false;
  sk.kluczListy = klucz;
  sk.lista = w.ok ? w.dane : null;
  sk.bladListy = w.ok ? null : w.blad;
  odswiezWidokPoczty();
}

async function pobierzWiadomosc(klucz, konto, wiadomosc) {
  const sk = app.poczta.skrzynka;
  if (sk.trwaWiadomosci === klucz) return;
  sk.trwaWiadomosci = klucz;
  const w = await zapytaniePoczty("wiadomosc", { konto, id: wiadomosc }, CZAS.limitStan * 10);
  if (sk.trwaWiadomosci !== klucz) return;
  sk.trwaWiadomosci = false;
  sk.kluczWiadomosci = klucz;
  sk.wiadomosc = w.ok ? w.dane : null;
  sk.bladWiadomosci = w.ok ? null : w.blad;
  sk.jakoTekst = false;
  odswiezWidokPoczty();
}

async function pobierzZalacznikPoczty(konto, z) {
  const w = await zapytaniePoczty("zalacznik", { konto, blob: z.blob, nazwa: z.nazwa, typ: z.typ });
  if (!w.ok) { if (w.blad) { komunikatPoczty(false, w.blad); odswiezWidok(); } return; }
  const a = document.createElement("a");
  a.href = app.adres + "/api/poczta/zalacznik/plik?t=" + encodeURIComponent(w.dane.token);
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function adresyWiadomosci(lista) {
  const l = tablica(lista);
  return l.length ? l.map((a) => (a.nazwa ? a.nazwa + " <" + a.adres + ">" : a.adres)).join(", ") : "—";
}

function skrocAdresy(lista) {
  const l = tablica(lista);
  if (!l.length) return "—";
  return l[0].nazwa || l[0].adres;
}

function nazwaFolderu(f) {
  return ROLE_FOLDEROW[f.rola] || f.nazwa;
}

function ramkaWiadomosci(html) {
  return h("iframe", { klasa: "poczta-wiadomosc-ramka", klucz: "poczta|ramka", sandbox: "allow-popups allow-popups-to-escape-sandbox", referrerpolicy: "no-referrer", title: "Treść wiadomości", srcdoc: IFRAME_NAGLOWEK + html });
}

function trescWiadomosci(konto, m, folder) {
  const sk = app.poczta.skrzynka;
  const html = m.html !== null && m.html !== undefined ? m.html : null;
  const tekst = m.tekst !== null && m.tekst !== undefined ? m.tekst : null;
  const pokazHtml = html !== null && !(sk.jakoTekst && tekst !== null);
  return h("article", { klasa: "wiadomosc", klucz: "poczta|wiadomosc|" + m.id, "aria-label": "Wiadomość: " + (m.temat || "(bez tematu)") },
    h("p", null, h("a", { klasa: "link-strzalka", href: adresSkrzynki(konto, folder), klucz: "poczta|wiadomosc|wroc", opis: "Wraca do listy wiadomości w tym folderze." }, "Wróć do listy")),
    h("h2", { klasa: "k-h2" }, m.temat || "(bez tematu)"),
    h("dl", { klasa: "poczta-fakty-wiadomosci" },
      h("div", null, h("dt", null, "Od"), h("dd", null, adresyWiadomosci(m.od))),
      h("div", null, h("dt", null, "Do"), h("dd", null, adresyWiadomosci(m.do))),
      tablica(m.kopia).length ? h("div", null, h("dt", null, "Kopia"), h("dd", null, adresyWiadomosci(m.kopia))) : null,
      h("div", null, h("dt", null, "Odebrano"), h("dd", null, dataGodzina(m.data) || "—")),
      h("div", null, h("dt", null, "Rozmiar"), h("dd", null, bajty(m.rozmiar_b)))),
    tablica(m.zalaczniki).length
      ? h("ul", { klasa: "poczta-lista-zalacznikow", klucz: "poczta|wiadomosc|zalaczniki", "aria-label": "Załączniki" }, m.zalaczniki.map((z, i) => h("li", { klucz: "poczta|zalacznik|" + i },
        h("span", null, z.nazwa, " ", h("span", { klasa: "przyciszone" }, "(" + bajty(z.rozmiar_b) + ")")),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Pobiera załącznik " + z.nazwa + ". Plik nie jest otwierany na stronie.", onclick: () => pobierzZalacznikPoczty(konto, z) }, "Pobierz"))))
      : null,
    m.obciete ? komunikat("info", "Wiadomość jest bardzo długa, pokazano jej początek.") : null,
    html !== null && tekst !== null ? h("p", { klasa: "przycisk-rzad" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "poczta|wiadomosc|tryb",
      opis: pokazHtml ? "Pokazuje treść jako zwykły tekst." : "Pokazuje treść z formatowaniem. Skrypty i obrazy z internetu są zablokowane.", onclick: () => { sk.jakoTekst = !sk.jakoTekst; odswiezWidok(); } }, pokazHtml ? "Pokaż jako tekst" : "Pokaż z formatowaniem")) : null,
    pokazHtml ? ramkaWiadomosci(html) : (tekst !== null ? h("pre", { klasa: "poczta-wiadomosc-tekst", klucz: "poczta|wiadomosc|tekst", tabindex: "0", "aria-label": "Treść wiadomości" }, tekst) : pustyKomunikat("Wiadomość nie ma treści.", "info")));
}

function listaWiadomosci(konto, folder, d, szukaj) {
  const sk = app.poczta.skrzynka;
  if (!d.wiadomosci.length) return pustyKomunikat(szukaj ? "Żadna wiadomość nie pasuje do wyszukiwania." : "Ten folder jest pusty.", "info");
  const od = d.pozycja + 1;
  const doPozycji = d.pozycja + d.wiadomosci.length;
  const poprzednia = Math.max(0, d.pozycja - KROK_WIADOMOSCI);
  return [h("div", { klasa: "tabela-plikow-ramka", klucz: "poczta|lista-ramka" },
    h("table", { klasa: "tabela-plikow poczta-tabela poczta-tabela-wiadomosci", "aria-label": "Wiadomości" },
      h("thead", null, h("tr", null, h("th", { scope: "col", klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, "Temat"), h("th", { scope: "col" }, "Od"), h("th", { scope: "col", klasa: "tabela-plikow-kol-data poczta-kol-data" }, "Data"), h("th", { scope: "col", klasa: "tabela-plikow-kol-liczba poczta-kol-liczba" }, "Rozmiar"))),
      h("tbody", null, d.wiadomosci.map((m) => h("tr", { klucz: "poczta|msg|" + m.id, klasa: m.nieprzeczytana ? "poczta-nieprzeczytana" : null },
        h("td", { klasa: "tabela-plikow-kol-nazwa poczta-kol-nazwa" }, h("a", { klasa: "tabela-plikow-nazwa", href: adresSkrzynki(konto, folder, m.id), opis: "Otwiera wiadomość, tylko do odczytu." }, h("span", null, m.temat || "(bez tematu)"), m.zalaczniki ? h("span", { klasa: "przyciszone" }, " · załącznik") : null)),
        h("td", { "data-etykieta": "Od" }, skrocAdresy(m.od)),
        h("td", { klasa: "tabela-plikow-kol-data poczta-kol-data", "data-etykieta": "Data" }, dataGodzina(m.data) || "—"),
        h("td", { klasa: "tabela-plikow-kol-liczba poczta-kol-liczba", "data-etykieta": "Rozmiar" }, bajty(m.rozmiar_b))))))),
  h("p", { klasa: "przycisk-rzad", klucz: "poczta|stronicowanie" },
    h("span", { klasa: "przyciszone" }, "Wiadomości " + od + "–" + doPozycji + " z " + d.razem),
    d.pozycja > 0 ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Pokazuje nowsze wiadomości.", onclick: () => { sk.pozycja = poprzednia; odswiezWidok(); } }, "Nowsze") : null,
    doPozycji < d.razem ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Pokazuje starsze wiadomości.", onclick: () => { sk.pozycja = doPozycji; odswiezWidok(); } }, "Starsze") : null)];
}

export function widokSkrzynki(t) {
  const pc = app.poczta;
  const sk = pc.skrzynka;
  const k = kontoPoczty(t.konto);
  const adres = k ? k.adres : "Skrzynka";
  const okr = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Poczta", adres: adresPoczty() }].concat(k ? [{ tekst: k.adres, adres: adresKontaPoczty(k.id) }] : []).concat([{ tekst: "Skrzynka" }]);
  const baza = { tytul: "Skrzynka · " + adres, okruszki: okr, kicker: "Podgląd skrzynki", h1: adres, lead: "Tylko do odczytu: wiadomości nie są oznaczane jako przeczytane." };
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!pocztaWStanie()) return Object.assign(baza, { tresc: [komunikat("info", KOMUNIKAT_BEZ_POCZTY)] });
  if (!pc.pobrano) pobierzPoczte(false);
  if (sk.konto !== t.konto && sk.trwaFolderow !== t.konto) {
    Object.assign(sk, { foldery: null, bladFolderow: null, kluczListy: null, lista: null, bladListy: null, kluczWiadomosci: null, wiadomosc: null, bladWiadomosci: null, szukaj: "", pozycja: 0, jakoTekst: false });
    pobierzFolderySkrzynki(t.konto);
  }
  if (sk.konto !== t.konto) return Object.assign(baza, { tresc: [h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję foldery…")] });
  if (!sk.foldery) return Object.assign(baza, { tresc: [komunikat("krytyczne", sk.bladFolderow || "Nie udało się wczytać folderów.", h("p", null, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Próbuje wczytać foldery jeszcze raz.", onclick: () => { sk.konto = null; odswiezWidok(); } }, "Spróbuj ponownie")))] });
  const wybrany = sk.foldery.find((f) => f.id === t.folder) || sk.foldery.find((f) => f.rola === "inbox") || sk.foldery[0] || null;
  const nav = h("nav", { klasa: "poczta-skrzynka-foldery", "aria-label": "Foldery skrzynki", klucz: "poczta|foldery" }, h("ul", null, sk.foldery.map((f) => h("li", { klucz: "poczta|folder|" + f.id },
    h("a", { klasa: "poczta-glebokosc-" + Math.min(f.glebokosc, 3), href: adresSkrzynki(t.konto, f.id), "aria-current": wybrany && f.id === wybrany.id && !t.wiadomosc ? "page" : null, opis: "Pokazuje wiadomości z folderu " + nazwaFolderu(f) + "." },
      h("span", null, nazwaFolderu(f)), f.nieprzeczytane ? h("span", { klasa: "naglowek-znacznik-liczby", etykieta: ilosc(f.nieprzeczytane, "nieprzeczytana", "nieprzeczytane", "nieprzeczytanych") }, String(f.nieprzeczytane)) : null)))));
  let glowna;
  if (!wybrany) glowna = pustyKomunikat("Skrzynka nie ma folderów.", "info");
  else if (t.wiadomosc) {
    const klucz = t.konto + "|" + t.wiadomosc;
    if (sk.kluczWiadomosci !== klucz && sk.trwaWiadomosci !== klucz) pobierzWiadomosc(klucz, t.konto, t.wiadomosc);
    if (sk.kluczWiadomosci !== klucz) glowna = h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|ladowanie-wiadomosci" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję wiadomość…");
    else if (!sk.wiadomosc) glowna = [komunikat("krytyczne", sk.bladWiadomosci || "Nie udało się wczytać wiadomości."), h("p", null, h("a", { href: adresSkrzynki(t.konto, wybrany.id) }, "Wróć do listy"))];
    else glowna = trescWiadomosci(t.konto, sk.wiadomosc, wybrany.id);
  } else {
    const klucz = [t.konto, wybrany.id, sk.pozycja, sk.szukaj].join("|");
    if (sk.kluczListy !== klucz && sk.trwaListy !== klucz) pobierzListeSkrzynki(klucz, { konto: t.konto, folder: wybrany.id, pozycja: sk.pozycja, limit: KROK_WIADOMOSCI, szukaj: sk.szukaj || null });
    let lista;
    if (sk.kluczListy !== klucz) lista = sk.lista && sk.kluczListy && sk.kluczListy.startsWith(t.konto + "|" + wybrany.id + "|") ? listaWiadomosci(t.konto, wybrany.id, sk.lista, sk.szukaj) : h("p", { klasa: "ladowanie", rola: "status", klucz: "poczta|ladowanie-listy" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję wiadomości…");
    else if (!sk.lista) lista = komunikat("krytyczne", sk.bladListy || "Nie udało się wczytać wiadomości.");
    else lista = listaWiadomosci(t.konto, wybrany.id, sk.lista, sk.szukaj);
    glowna = [h("div", { klasa: "przycisk-rzad eksplorator-idz-do", klucz: "poczta|szukanie-wiadomosci" },
      h("div", { klasa: "pole-szukaj-opakowanie" }, ikona("lupa"), h("input", { type: "search", klasa: "pole-szukaj", klucz: "poczta|szukaj-wiadomosci", placeholder: "Szukaj w folderze", "aria-label": "Szukaj w folderze", opis: "Szuka w nadawcy, temacie i treści wiadomości w tym folderze.", wartosc: sk.szukaj, autocomplete: "off",
        oninput: (e) => { clearTimeout(sk.czasSzukania); const v = e.target.value; sk.czasSzukania = setTimeout(() => { sk.szukaj = v; sk.pozycja = 0; odswiezWidok(); }, 350); } }))),
    h("h2", { klasa: "k-h2", klucz: "poczta|nazwa-folderu" }, nazwaFolderu(wybrany)), lista];
  }
  return Object.assign(baza, { tresc: [komunikatBlokuPoczty("poczta|komunikat"), h("div", { klasa: "poczta-skrzynka-uklad", klucz: "poczta|uklad" }, nav, h("div", { klasa: "poczta-skrzynka-glowna", klucz: "poczta|glowna" }, glowna))] });
}
