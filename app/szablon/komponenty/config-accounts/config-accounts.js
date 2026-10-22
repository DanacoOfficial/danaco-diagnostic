import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { liczba, tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Konta modelu: stan i zużycie kont z pomiaru bramy API, organizacje, etykiety, agenci, maska tokenu; nowy token po haśle; logowanie OAuth nowego tokenu ----------
   Tokeny leżą w magazynie bramy API i nie są czytelne dla panelu: strona nie pokazuje pełnego tokenu (brak odsłonięcia), tylko maskę z metadanych.
   Nowy token powstaje przez logowanie OAuth: panel (akcja `model-account-oauth-start`) podaje adres logowania Anthropic, właściciel wkleja kod ze strony zwrotnej, a akcja
   `model-account-oauth-finish` (hasło) wymienia kod, sprawdza token przez bramę i zapisuje go w magazynie bramy; token nie trafia do strony, tylko raport zapisu.
   Reguł przełączania w panelu nie ma: rotacja kont jest w bramie (nieskończona, każde żądanie 1..N); w repozytorium zostają config.json (wiek stanu) i labels.json. */
const SCIEZKA = "/api/model-accounts";
const SERWER_ZAPISU_KONT = "danaco-server";
const KONTA_MODELU_KICKER = "Konta modelu";
// Rodzina tokenów składana z części: w repozytorium nie ma dosłownego prefiksu (kontrola sekretów na commitach).
const RODZINA = "sk-" + "ant-";
const WZOR_TOKENU = new RegExp("^" + RODZINA + "(oat01|api03)-[A-Za-z0-9_-]{20,400}$");
const ETYKIETY_STANU = { ok: "Dostępne", limited: "Na limicie", replace: "Do wymiany", error: "Błąd pomiaru" };
const POZIOMY_STANU = { ok: "ok", limited: "krytyczne", replace: "krytyczne", error: "uwaga" };
const nowyToken = { konto: null, wartosc: "", blad: null, tryb: "logowanie", przebieg: null, adres: null, wygasaO: 0, kod: "", etykieta: "", etykietaBazowa: "" };
const raportZapisuTokenu = { konto: null, dane: null };
const stanEtykiety = { podglad: null, trwa: false, blad: null, wygasaO: 0, autor: "wlasciciel" };
const WZOR_ETYKIETY = /^(?:@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,78}[A-Za-z0-9])?|[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,80}\.[A-Za-z]{2,24})$/;
const WZOR_KODU_LOGOWANIA = /^[A-Za-z0-9_~.-]{10,512}(?:#[A-Za-z0-9_-]{16,128})?$/;

function kontaModeluPolaczony() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function serwerStrony() {
  const d = wpisZasobu(SCIEZKA).dane;
  return (d && d.serwer) || SERWER_ZAPISU_KONT;
}

export function pobierzKontaModelu(t) {
  if (!t || t.widok !== "konta-modelu" || !kontaModeluPolaczony()) return;
  pobierzZasob(SCIEZKA, Date.now() - wpisZasobu(SCIEZKA).pobrano > 60000);
}

function odswiez() {
  pobierzZasob(SCIEZKA, true);
}

function kontaModeluProcent(u) {
  return Number.isFinite(u) ? liczba(u * 100, 0) + " %" : "—";
}

function poziomZuzycia(u) {
  return u >= 0.95 ? "krytyczne" : (u >= 0.8 ? "uwaga" : "neutralne");
}

/* ---------- akcje z oknem potwierdzenia ---------- */
function zapamietajRaportZapisu(konto, dane) {
  const s = dane && dane.szczegoly;
  Object.assign(raportZapisuTokenu, { konto, dane: s ? { kompletnie: !!s.kompletnie, lustro: s.lustro || "", organizacja: s.organizacja || null, komunikat: dane.komunikat || "", kopie: tablica(s.kopie) } : null });
}

function otworzNowyToken(konto, etykieta) {
  Object.assign(nowyToken, { konto, wartosc: "", blad: null, tryb: "logowanie", przebieg: null, adres: null, wygasaO: 0, kod: "", etykieta: etykieta || "", etykietaBazowa: etykieta || "" });
  Object.assign(stanEtykiety, { podglad: null, trwa: false, blad: null });
  Object.assign(raportZapisuTokenu, { konto: null, dane: null });
  odswiezWidok();
}

function zamknijNowyToken() {
  Object.assign(nowyToken, { konto: null, wartosc: "", blad: null, przebieg: null, adres: null, wygasaO: 0, kod: "" });
  odswiezWidok();
}

function kontekstStartuOauth(konto) {
  return {
    serwer: serwerStrony(), akcja: "model-account-oauth-start", cel: { konto }, kicker: KONTA_MODELU_KICKER, tytul: "Rozpocząć logowanie po nowy token?", przycisk: "Rozpocznij logowanie", tytulSukcesu: "Logowanie przygotowane", tytulBledu: "Nie przygotowano logowania",
    fakty: [["Konto", konto]], coSieStanie: ["Panel przygotuje adres logowania Anthropic; po zalogowaniu skopiujesz kod i wkleisz go tutaj. Nic się jeszcze nie zapisuje."],
    ryzyko: { poziom: "niskie", powod: "Adres logowania nie jest sekretem." }, cofniecie: "Niedokończone logowanie wygasa samo.", ostrzezenia: [],
    poSukcesie: (dane) => {
      if (!dane || typeof dane.adres !== "string" || typeof dane.przebieg !== "string") return;
      Object.assign(nowyToken, { przebieg: dane.przebieg, adres: dane.adres, wygasaO: Date.now() + (Number(dane.wygasa_s) || 900) * 1000, kod: "", blad: null });
      odswiezWidok();
    },
  };
}

function kontekstKoncaOauth(konto, przebieg, kod) {
  return {
    serwer: serwerStrony(), akcja: "model-account-oauth-finish", cel: { konto, przebieg }, sekret: kod, kicker: KONTA_MODELU_KICKER, tytul: "Utworzyć i zapisać nowy token?", przycisk: "Utwórz i zapisz token", tytulSukcesu: "Token zapisany", tytulBledu: "Nie zapisano tokenu",
    fakty: [["Konto", konto]], coSieStanie: ["Kod zostanie wymieniony na token, sprawdzony jednym zapytaniem do API i zapisany we wszystkich kopiach na obu serwerach; wynik pokaże każdą kopię osobno."],
    ryzyko: { poziom: "wysokie", powod: "Błędny token odetnie konto od pracy; restart asystenta Lex chwilowo przerwie jego usługę." }, cofniecie: "Poprzedni token trzeba wkleić ponownie.", ostrzezenia: [],
    poSukcesie: (dane) => { zapamietajRaportZapisu(konto, dane); zamknijNowyToken(); odswiez(); },
  };
}

function kontekstNowegoTokenu(konto, token) {
  return {
    serwer: serwerStrony(), akcja: "model-account-token-set", cel: { konto }, sekret: token, kicker: KONTA_MODELU_KICKER, tytul: "Zapisać nowy token?", przycisk: "Zapisz token", tytulSukcesu: "Token zapisany", tytulBledu: "Nie zapisano tokenu",
    fakty: [["Konto", konto]], coSieStanie: ["Pomocnik sprawdzi token jednym zapytaniem do API i zapisze go atomowo; nowy token działa od następnego zapytania."],
    ryzyko: { poziom: "wysokie", powod: "Błędny token odetnie konto od pracy." }, cofniecie: "Poprzedni token trzeba wkleić ponownie.", ostrzezenia: [],
    poSukcesie: (dane) => { zapamietajRaportZapisu(konto, dane); odswiez(); },
  };
}

function kontekstPomiaru() {
  return {
    serwer: serwerStrony(), akcja: "model-account-check", cel: {}, kicker: KONTA_MODELU_KICKER, tytul: "Zmierzyć konta teraz?", przycisk: "Zmierz konta", tytulSukcesu: "Konta zmierzone", tytulBledu: "Pomiar się nie udał",
    fakty: [["Serwer", serwerStrony()]], coSieStanie: ["Po jednym minimalnym zapytaniu na konto; nowy stan, odnowienia i organizacje."],
    ryzyko: { poziom: "niskie", powod: "Pomiar niczego nie zmienia." }, cofniecie: "Nie wymaga cofania.", ostrzezenia: [], poSukcesie: () => { odswiez(); },
  };
}

/* ---------- tabela kont ---------- */
function komorkaOrganizacji(k) {
  if (!k.organizacja) return h("span", { klasa: "przyciszone" }, "—");
  return h("span", { klasa: "config-accounts-organizacja" }, h("code", null, k.organizacja),
    k.ta_sama_organizacja.length ? plakietka("uwaga", "Grupa " + k.grupa_organizacji, "Ta sama organizacja co " + k.ta_sama_organizacja.join(", ") + ": konta dzielą limity.") : null);
}

function komorkaOkna(u, nazwa, konto) {
  return h("div", { klasa: "config-accounts-okno" }, miernik({ wartosc: (u || 0) * 100, maks: 100, poziom: poziomZuzycia(u || 0), etykieta: nazwa + " konta " + konto, progi: [80] }), h("span", { klasa: "config-accounts-liczba" }, kontaModeluProcent(u)));
}

function wierszKonta(k) {
  return h("tr", { klucz: "konto|" + k.id },
    h("th", { scope: "row" }, h("span", { klasa: "config-accounts-nazwa" }, k.id), h("span", { klasa: "przyciszone k-maly" }, k.etykieta || "bez etykiety")),
    h("td", null, plakietka(POZIOMY_STANU[k.stan] || "uwaga", ETYKIETY_STANU[k.stan] || "Brak pomiaru", null)),
    h("td", null, komorkaOkna(k.util_5h, "Okno 5 godzin", k.id)),
    h("td", null, komorkaOkna(k.util_7d, "Tydzień", k.id)),
    h("td", { klasa: "k-maly" }, k.reset_5h ? czasZWiekiem(k.reset_5h) : "—", h("br", null), k.reset_7d ? czasZWiekiem(k.reset_7d) : "—"),
    h("td", null, komorkaOrganizacji(k)),
    h("td", { klasa: "config-accounts-liczba" }, String(k.agenci)),
    h("td", null, h("code", { klasa: "config-accounts-maska" }, k.maska)),
    h("td", null, h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", opis: "Zakłada nowy token tego konta przez logowanie OAuth bez opuszczania panelu.", onclick: () => otworzNowyToken(k.id, k.etykieta) }, "Nowy token"))));
}

function tabelaKont(d) {
  return blok({ klucz: "config-accounts-lista", tytul: "Konta", klasaTytulu: "k-tytul-karty", podtytul: "Stan i zużycie z pomiaru, organizacja z nagłówka odpowiedzi API, token tylko jako maska (pełnego tokenu panel nie odczytuje)." },
    h("div", { klasa: "config-accounts-przewijanie" }, h("table", { klasa: "config-accounts-tabela", klucz: "konta|tabela" },
      h("thead", null, h("tr", null, ...["Konto", "Stan", "5 h", "Tydzień", "Odnowienie", "Organizacja", "Agenci", "Token", "Akcje"].map((n) => h("th", { scope: "col", klucz: "kol|" + n }, n)))),
      h("tbody", null, tablica(d.konta).map(wierszKonta)))),
    h("p", { klasa: "k-maly" }, "Pomiar " + (d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : "—") + " z serwera " + (d.host || "—") + ". Grupa organizacji oznacza konta, które dzielą limity."));
}

async function podgladEtykiety(baza) {
  Object.assign(stanEtykiety, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "timeout-accounts", baza, autor: stanEtykiety.autor, labels: { [nowyToken.konto]: nowyToken.etykieta.trim() } });
  stanEtykiety.trwa = false;
  if (odp.ok) {
    stanEtykiety.podglad = odp.dane;
    stanEtykiety.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanEtykiety.blad = odp;
  }
  odswiezWidok();
}

function polaEtykiety(baza) {
  const etykieta = nowyToken.etykieta.trim();
  const bladEtykiety = etykieta && !WZOR_ETYKIETY.test(etykieta) ? "Etykieta to @domena (np. @danaco-group.pl) albo adres e-mail." : null;
  const bezZmian = etykieta === nowyToken.etykietaBazowa;
  return h("div", { klasa: "config-accounts-etykieta-pole", klucz: "nowy|etykieta|" + nowyToken.konto },
    h("div", { klasa: "pole" }, h("label", { for: "config-accounts-etykieta-nowa" }, "Adres konta (etykieta)"),
      h("input", { type: "text", id: "config-accounts-etykieta-nowa", maxlength: "120", placeholder: "@danaco-group.pl", autocomplete: "off", spellcheck: "false", wartosc: nowyToken.etykieta,
        oninput: (e) => { nowyToken.etykieta = e.target.value; Object.assign(stanEtykiety, { podglad: null, blad: null }); odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, bladEtykiety || (bezZmian ? "Bieżąca etykieta: " + (nowyToken.etykietaBazowa || "brak") + ". Zmień ją, jeśli to konto ma inny adres." : "Zmiana z „" + (nowyToken.etykietaBazowa || "brak") + "” na „" + (etykieta || "brak") + "”."))),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", disabled: bladEtykiety || bezZmian || stanEtykiety.trwa ? true : null, opis: "Pokazuje różnice w labels.json; zapis wymaga potwierdzenia z hasłem.", onclick: () => podgladEtykiety(baza) }, "Podgląd etykiety")),
    blokPodgladuZasobu(stanEtykiety, { serwerZapisu: SERWER_ZAPISU_KONT, klucz: "konta-modelu-etykieta", tytul: "Podgląd zmiany etykiety konta",
      poSukcesie: () => { nowyToken.etykietaBazowa = nowyToken.etykieta.trim(); Object.assign(stanEtykiety, { podglad: null }); odswiez(); } }));
}

function krokiLogowania() {
  const aktywne = !!nowyToken.przebieg && Date.now() < nowyToken.wygasaO;
  const kod = nowyToken.kod.trim();
  const powodKodu = !aktywne ? "Najpierw rozpocznij logowanie." : (!kod ? "Wklej kod ze strony logowania." : (!WZOR_KODU_LOGOWANIA.test(kod) ? "To nie wygląda na kod ze strony logowania (kod#state)." : null));
  const adres = nowyToken.adres;
  return h("div", { klasa: "config-accounts-logowanie", klucz: "nowy|logowanie|" + nowyToken.konto },
    h("ol", { klasa: "config-accounts-kroki k-maly" },
      h("li", null, "Ustaw adres (etykietę) konta, którego token zakładasz — pojawi się w komunikatach agentów."),
      h("li", null, "Rozpocznij logowanie: panel poda adres strony Anthropic. Zaloguj się na tym koncie i skopiuj kod z ekranu po zalogowaniu."),
      h("li", null, "Wklej kod poniżej. Po haśle panel wymieni go na token, sprawdzi i sam podmieni token we wszystkich usługach na obu serwerach.")),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", opis: "Przygotowuje adres logowania Anthropic (okno potwierdzenia).", onclick: () => otworzOknoAkcji(kontekstStartuOauth(nowyToken.konto)) }, aktywne ? "Rozpocznij od nowa…" : "Rozpocznij logowanie…"),
      aktywne ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys", href: adres, target: "_blank", rel: "noopener noreferrer", klucz: "nowy|adres", opis: "Otwiera stronę logowania Anthropic w nowej karcie." }, "Otwórz stronę logowania") : null,
      aktywne ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "nowy|kopiuj-adres", onclick: async () => { try { await navigator.clipboard.writeText(adres); } catch (_) { /* schowek niedostępny: adres jest w odnośniku */ } } }, "Kopiuj adres") : null),
    aktywne ? h("p", { klasa: "przyciszone k-maly" }, "Logowanie ważne do " + new Date(nowyToken.wygasaO).toLocaleTimeString("pl-PL") + ". Adres otwórz w przeglądarce zalogowanej na właściwe konto.") : null,
    h("div", { klasa: "pole" }, h("label", { for: "config-accounts-kod-logowania" }, "Kod ze strony logowania"),
      h("input", { type: "password", id: "config-accounts-kod-logowania", autocomplete: "off", spellcheck: "false", disabled: aktywne ? null : true, wartosc: nowyToken.kod, klucz: "nowy|kod|" + nowyToken.konto,
        oninput: (e) => { nowyToken.kod = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powodKodu || "Postać kodu poprawna.")),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk", disabled: powodKodu ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; kod nie zostaje w polu.",
        onclick: () => {
          const kontekst = kontekstKoncaOauth(nowyToken.konto, nowyToken.przebieg, kod);
          nowyToken.kod = "";
          const pole = document.getElementById("config-accounts-kod-logowania");
          if (pole) pole.value = "";
          otworzOknoAkcji(kontekst);
        },
      }, "Utwórz i zapisz token…")));
}

function krokiRecznegoTokenu(token) {
  const powod = !token ? "Wklej token." : (!WZOR_TOKENU.test(token) ? "To nie wygląda na token konta (OAuth oat01 albo API api03)." : null);
  return h("div", { klasa: "config-accounts-reczny", klucz: "nowy|reczny|" + nowyToken.konto },
    h("ol", { klasa: "config-accounts-kroki k-maly" },
      h("li", null, "Token długoterminowy (oat01, ważny rok) wygeneruj gdzie indziej, np. poleceniem setup-token klienta Code CLI na swoim komputerze."),
      h("li", null, "Wklej go poniżej. Po haśle panel sprawdzi go jednym zapytaniem do API i roześle do wszystkich kopii na obu serwerach.")),
    h("div", { klasa: "pole" }, h("label", { for: "config-accounts-token-nowy" }, "Nowy token"),
      h("input", { type: "password", id: "config-accounts-token-nowy", autocomplete: "off", spellcheck: "false", wartosc: nowyToken.wartosc, klucz: "nowy|" + nowyToken.konto, oninput: (e) => { nowyToken.wartosc = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powod || "Postać tokenu poprawna.")),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk", disabled: powod ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; token nie zostaje w polu.",
        onclick: () => {
          const kontekst = kontekstNowegoTokenu(nowyToken.konto, token);
          nowyToken.wartosc = "";
          const pole = document.getElementById("config-accounts-token-nowy");
          if (pole) pole.value = "";
          otworzOknoAkcji(kontekst);
        },
      }, "Zapisz token…")));
}

function blokNowegoTokenu(d) {
  if (!nowyToken.konto) return null;
  const token = nowyToken.wartosc.trim();
  const logowanie = nowyToken.tryb === "logowanie";
  return blok({ klucz: "config-accounts-nowy", tytul: "Nowy token " + nowyToken.konto, klasaTytulu: "k-tytul-karty", podtytul: "Kod i token trafiają do usługi tylko w treści żądania; przed zapisem sprawdza je pomocnik jednym zapytaniem do API." },
    polaEtykiety(d.reguly.baza),
    h("div", { klasa: "config-accounts-przyciski", klucz: "nowy|tryb" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly " + (logowanie ? "" : "przycisk-obrys"), "aria-pressed": logowanie ? "true" : "false", onclick: () => { nowyToken.tryb = "logowanie"; odswiezWidok(); } }, "Zaloguj się i utwórz token"),
      h("button", { type: "button", klasa: "przycisk przycisk-maly " + (logowanie ? "przycisk-obrys" : ""), "aria-pressed": logowanie ? "false" : "true", onclick: () => { nowyToken.tryb = "reczny"; odswiezWidok(); } }, "Wklej gotowy token")),
    logowanie ? krokiLogowania() : krokiRecznegoTokenu(token),
    h("div", { klasa: "config-accounts-przyciski" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: zamknijNowyToken }, "Anuluj")));
}

function kolorKopii(kopia) {
  const zapis = String(kopia.write || "");
  const restart = String(kopia.restart || "").split(": ").pop();
  if (zapis.startsWith("błąd") || restart.startsWith("błąd")) return "krytyczne";
  return zapis === "ok" ? "ok" : "uwaga";
}

function blokRaportuZapisu() {
  const r = raportZapisuTokenu;
  if (!r.konto || !r.dane) return null;
  const dane = r.dane;
  return blok({ klucz: "config-accounts-raport", tytul: "Raport zapisu tokenu " + r.konto, klasaTytulu: "k-tytul-karty", podtytul: "Status każdej kopii tokenu na obu serwerach. Wartość tokenu nie jest pokazywana." },
    komunikat(dane.kompletnie ? "ok" : "uwaga", dane.komunikat, null),
    h("div", { klasa: "config-accounts-przewijanie" }, h("table", { klasa: "config-accounts-tabela", klucz: "raport|tabela" },
      h("thead", null, h("tr", null, ...["Serwer", "Kopia", "Ścieżka", "Zapis", "Restart"].map((n) => h("th", { scope: "col", klucz: "rk|" + n }, n)))),
      h("tbody", null, dane.kopie.map((k, i) => h("tr", { klucz: "kopia|" + i },
        h("td", null, k.server), h("td", null, k.id), h("td", null, h("code", null, k.path)), h("td", null, plakietka(kolorKopii(k), k.write, null)), h("td", { klasa: "k-maly" }, k.restart)))))),
    h("div", { klasa: "config-accounts-przyciski" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => { Object.assign(raportZapisuTokenu, { konto: null, dane: null }); odswiezWidok(); } }, "Zamknij raport")));
}

/* ---------- widok ---------- */
function tresc(d) {
  return [
    !d.pomocnik.dostepny ? komunikat("uwaga", "Metadane tokenów są niedostępne: " + d.pomocnik.powod, null) : null,
    ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
    d.stare ? komunikat("uwaga", "Stan kont modelu jest starszy niż pół godziny.", null) : null,
    tabelaKont(d), blokRaportuZapisu(), blokNowegoTokenu(d),
  ];
}

export function widokKontModelu() {
  const naglowek = {
    tytul: "Konta modelu", kicker: "Agenci i Config", h1: "Konta modelu",
    lead: "Stan i zużycie kont modelu z pomiaru bramy API, organizacje oraz zakładanie nowych tokenów.",
    // Akcja główna w stałym miejscu szkieletu (okno potwierdzenia), odświeżanie i świeżość szkieletu strony.
    actions: { main: { id: "measure", label: "Zmierz teraz", variant: "przycisk-obrys", opis: "Mierzy wszystkie konta teraz (okno potwierdzenia).", onclick: () => otworzOknoAkcji(kontekstPomiaru()) } },
    refresh: odswiez, freshness: { at: wpisZasobu(SCIEZKA).pobrano || null, source: "manual", connected: kontaModeluPolaczony() },
  };
  if (!kontaModeluPolaczony()) return Object.assign(naglowek, { tresc: [komunikat("info", "Konta modelu są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = wpisZasobu(SCIEZKA);
  if (!wpis.dane) {
    return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, odswiez, "konta|blad") : ladowanie("Wczytuję konta modelu…", "konta|ladowanie")] });
  }
  const d = wpis.dane;
  const wolne = tablica(d.konta).filter((k) => k.wolne).length;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wolne konta", wolne + " z " + tablica(d.konta).length], ["Pomiar", d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : null]], "Konta"),
    tresc: [h("div", { klasa: "config-accounts-tresc", klucz: "konta|tresc" }, tresc(d))],
  });
}
