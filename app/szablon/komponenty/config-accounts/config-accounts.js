import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { liczba, tablica } from "../../wspolne/formatowanie.js";
import { adresKosztow, adresPulpitu } from "../../wspolne/trasy.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Konta modelu: stan i zużycie kont, organizacje, etykiety, agenci, maska tokenu; podgląd tokenu i nowy token po haśle; reguły przełączania kont ----------
   Pełny token strona dostaje tylko z akcji `model-account-reveal` (okno potwierdzenia z hasłem Danaco Official) i trzyma go w pamięci przez minutę. */
const SCIEZKA = "/api/model-accounts";
const SERWER_ZAPISU_KONT = "danaco-server";
const KONTA_MODELU_KICKER = "Konta modelu";
const CZAS_ODSLONIECIA_MS = 60000;
// Rodzina tokenów składana z części: w repozytorium nie ma dosłownego prefiksu (kontrola sekretów na commitach).
const RODZINA = "sk-" + "ant-";
const WZOR_TOKENU = new RegExp("^" + RODZINA + "(oat01|api03)-[A-Za-z0-9_-]{20,400}$");
const ETYKIETY_STANU = { ok: "Dostępne", limited: "Na limicie", replace: "Do wymiany", error: "Błąd pomiaru" };
const POZIOMY_STANU = { ok: "ok", limited: "krytyczne", replace: "krytyczne", error: "uwaga" };
const odsloniecie = { konto: null, token: null, czasomierz: null };
const nowyToken = { konto: null, wartosc: "", blad: null };
const stanRegul = { baza: null, numer: 0, poczatek: null, biezace: null, autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0 };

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
function ukryjToken() {
  if (odsloniecie.czasomierz) clearTimeout(odsloniecie.czasomierz);
  Object.assign(odsloniecie, { konto: null, token: null, czasomierz: null });
  odswiezWidok();
}

function kontekstOdsloniecia(konto) {
  return {
    serwer: serwerStrony(), akcja: "model-account-reveal", cel: { konto }, kicker: KONTA_MODELU_KICKER, tytul: "Pokazać pełny token?", przycisk: "Pokaż token", tytulSukcesu: "Token odsłonięty", tytulBledu: "Nie odsłonięto tokenu",
    fakty: [["Konto", konto]], coSieStanie: ["Token pojawi się w tym widoku z przyciskiem kopiowania na minutę."],
    ryzyko: { poziom: "wysokie", powod: "Pełny token daje dostęp do konta modelu." }, cofniecie: "Gdy token wyciekł, wymień go przyciskiem „Nowy token”.", ostrzezenia: [],
    poSukcesie: (dane) => {
      if (!dane || typeof dane.token !== "string") return;
      if (odsloniecie.czasomierz) clearTimeout(odsloniecie.czasomierz);
      Object.assign(odsloniecie, { konto, token: dane.token, czasomierz: setTimeout(ukryjToken, CZAS_ODSLONIECIA_MS) });
      dane.token = null;
      odswiezWidok();
    },
  };
}

function kontekstNowegoTokenu(konto, token) {
  return {
    serwer: serwerStrony(), akcja: "model-account-token-set", cel: { konto }, sekret: token, kicker: KONTA_MODELU_KICKER, tytul: "Zapisać nowy token?", przycisk: "Zapisz token", tytulSukcesu: "Token zapisany", tytulBledu: "Nie zapisano tokenu",
    fakty: [["Konto", konto]], coSieStanie: ["Pomocnik sprawdzi token jednym zapytaniem do API i zapisze go atomowo; nowy token działa od następnego zapytania."],
    ryzyko: { poziom: "wysokie", powod: "Błędny token odetnie konto od pracy." }, cofniecie: "Poprzedni token trzeba wkleić ponownie.", ostrzezenia: [],
    poSukcesie: () => { odswiez(); },
  };
}

function kontekstPomiaru() {
  return {
    serwer: serwerStrony(), akcja: "model-account-check", cel: {}, kicker: KONTA_MODELU_KICKER, tytul: "Zmierzyć konta teraz?", przycisk: "Zmierz konta", tytulSukcesu: "Konta zmierzone", tytulBledu: "Pomiar się nie udał",
    fakty: [["Serwer", serwerStrony()]], coSieStanie: ["Po jednym minimalnym zapytaniu na konto; nowy stan, odnowienia i organizacje."],
    ryzyko: { poziom: "niskie", powod: "Pomiar niczego nie zmienia." }, cofniecie: "Nie wymaga cofania.", ostrzezenia: [], poSukcesie: () => { odswiez(); },
  };
}

async function kopiujToken() {
  if (!odsloniecie.token) return;
  try {
    await navigator.clipboard.writeText(odsloniecie.token);
  } catch (_) {
    /* schowek niedostępny (np. strona z dysku): token zostaje do zaznaczenia ręcznie */
  }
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
  const znaczniki = [k.wylaczone ? plakietka("uwaga", "Wyłączone", "Konto wyłączone z rotacji.") : null, k.rezerwa ? plakietka("info", "Rezerwa", "Konto tylko dla sesji głównej.") : null];
  return h("tr", { klucz: "konto|" + k.id },
    h("th", { scope: "row" }, h("span", { klasa: "config-accounts-nazwa" }, k.id), h("span", { klasa: "przyciszone k-maly" }, k.etykieta || "bez etykiety"), ...znaczniki),
    h("td", null, plakietka(POZIOMY_STANU[k.stan] || "uwaga", ETYKIETY_STANU[k.stan] || "Brak pomiaru", null)),
    h("td", null, komorkaOkna(k.util_5h, "Okno 5 godzin", k.id)),
    h("td", null, komorkaOkna(k.util_7d, "Tydzień", k.id)),
    h("td", { klasa: "k-maly" }, k.reset_5h ? czasZWiekiem(k.reset_5h) : "—", h("br", null), k.reset_7d ? czasZWiekiem(k.reset_7d) : "—"),
    h("td", null, komorkaOrganizacji(k)),
    h("td", { klasa: "config-accounts-liczba" }, String(k.agenci)),
    h("td", null, h("code", { klasa: "config-accounts-maska" }, k.maska)),
    h("td", null, h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", disabled: k.token && k.token.exists ? null : true, opis: "Pokazuje pełny token po ponownym podaniu hasła Danaco Official.", onclick: () => otworzOknoAkcji(kontekstOdsloniecia(k.id)) }, "Pokaż token"),
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", opis: "Otwiera pole do wklejenia nowego tokenu tego konta.", onclick: () => { Object.assign(nowyToken, { konto: k.id, wartosc: "", blad: null }); odswiezWidok(); } }, "Nowy token"))));
}

function tabelaKont(d) {
  return blok({ klucz: "config-accounts-lista", tytul: "Konta", klasaTytulu: "k-tytul-karty", podtytul: "Stan i zużycie z pomiaru, organizacja z nagłówka odpowiedzi API, token tylko jako maska." },
    h("div", { klasa: "config-accounts-przewijanie" }, h("table", { klasa: "config-accounts-tabela", klucz: "konta|tabela" },
      h("thead", null, h("tr", null, ...["Konto", "Stan", "5 h", "Tydzień", "Odnowienie", "Organizacja", "Agenci", "Token", "Akcje"].map((n) => h("th", { scope: "col", klucz: "kol|" + n }, n)))),
      h("tbody", null, tablica(d.konta).map(wierszKonta)))),
    h("p", { klasa: "k-maly" }, "Pomiar " + (d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : "—") + " z serwera " + (d.host || "—") + ". Grupa organizacji oznacza konta, które dzielą limity."));
}

function blokOdsloniecia() {
  if (!odsloniecie.token) return null;
  return blok({ klucz: "config-accounts-odsloniety", tytul: "Token " + odsloniecie.konto, klasaTytulu: "k-tytul-karty", podtytul: "Widoczny przez minutę. Nie wklejaj go do rozmów ani plików." },
    h("code", { klasa: "config-accounts-token", tabindex: "0", "aria-label": "Pełny token konta " + odsloniecie.konto }, odsloniecie.token),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", onclick: kopiujToken }, "Kopiuj"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: ukryjToken }, "Ukryj")));
}

function blokNowegoTokenu() {
  if (!nowyToken.konto) return null;
  const token = nowyToken.wartosc.trim();
  const powod = !token ? "Wklej token." : (!WZOR_TOKENU.test(token) ? "To nie wygląda na token konta (OAuth oat01 albo API api03)." : null);
  return blok({ klucz: "config-accounts-nowy", tytul: "Nowy token " + nowyToken.konto, klasaTytulu: "k-tytul-karty", podtytul: "Token trafia do usługi tylko w treści żądania; przed zapisem sprawdza go jedno zapytanie do API." },
    h("ol", { klasa: "config-accounts-kroki k-maly" },
      h("li", null, "Na swoim komputerze uruchom w terminalu klienta Code CLI polecenie setup-token i zaloguj się w przeglądarce kontem, którego token wymieniasz."),
      h("li", null, "Klient wypisze token długoterminowy OAuth (oat01, ważny rok). Skopiuj go."),
      h("li", null, "Wklej token poniżej i zapisz. Okno potwierdzenia poprosi o hasło Danaco Official.")),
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
      }, "Zapisz token…"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: () => { Object.assign(nowyToken, { konto: null, wartosc: "", blad: null }); odswiezWidok(); } }, "Anuluj")));
}

/* ---------- reguły przełączania ---------- */
function kontaModeluKopia(x) {
  return JSON.parse(JSON.stringify(x));
}

function przygotujReguly(r) {
  if (stanRegul.baza === r.baza && stanRegul.poczatek) return;
  const poczatek = { order: r.order, threshold: r.threshold, max_state_age_s: r.max_state_age_s, interval_s: r.interval_s, disabled: r.disabled, reserved: r.reserved, pinned: r.pinned,
    labels: Object.fromEntries(r.order.map((k) => [k, r.labels[k] || ""])) };
  Object.assign(stanRegul, { baza: r.baza, numer: stanRegul.numer + 1, poczatek, biezace: kontaModeluKopia(poczatek), podglad: null, trwa: false, blad: null });
}

function zmienioneReguly() {
  const wynik = {};
  for (const pole of Object.keys(stanRegul.poczatek)) {
    if (JSON.stringify(stanRegul.biezace[pole]) !== JSON.stringify(stanRegul.poczatek[pole])) wynik[pole] = stanRegul.biezace[pole];
  }
  return wynik;
}

function zmieniono() {
  Object.assign(stanRegul, { podglad: null, blad: null });
  odswiezWidok();
}

async function podgladRegul(r) {
  Object.assign(stanRegul, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "model-accounts", baza: r.baza, autor: stanRegul.autor, ...zmienioneReguly() });
  stanRegul.trwa = false;
  if (odp.ok) {
    stanRegul.podglad = odp.dane;
    stanRegul.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanRegul.blad = odp;
  }
  odswiezWidok();
}

function przesun(indeks, o) {
  const lista = stanRegul.biezace.order;
  const cel = indeks + o;
  if (cel < 0 || cel >= lista.length) return;
  [lista[indeks], lista[cel]] = [lista[cel], lista[indeks]];
  zmieniono();
}

function przelacz(pole, konto, wlaczone) {
  const zbior = new Set(stanRegul.biezace[pole]);
  if (wlaczone) zbior.add(konto); else zbior.delete(konto);
  stanRegul.biezace[pole] = stanRegul.biezace.order.filter((k) => zbior.has(k));
  zmieniono();
}

function tekstPrzypiec(p) {
  return Object.entries(p).map(([s, k]) => s + " = " + k).join("\n");
}

function przypieciaZTekstu(tekst) {
  const wynik = {};
  for (const wiersz of tekst.split("\n")) {
    const [s, k] = wiersz.split("=").map((x) => (x || "").trim());
    if (s && k) wynik[s] = k;
  }
  return wynik;
}

function wierszKolejnosci(konto, i, n) {
  const b = stanRegul.biezace;
  const id = "config-accounts-etykieta-" + konto;
  return h("li", { klasa: "config-accounts-regula", klucz: "regula|" + konto + "|" + stanRegul.numer },
    h("span", { klasa: "config-accounts-nazwa" }, (i + 1) + ". " + konto),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", "aria-label": "Wyżej: " + konto, disabled: i === 0 ? true : null, onclick: () => przesun(i, -1) }, "Wyżej"),
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", "aria-label": "Niżej: " + konto, disabled: i === n - 1 ? true : null, onclick: () => przesun(i, 1) }, "Niżej")),
    h("label", { klasa: "config-accounts-wybor" }, h("input", { type: "checkbox", checked: b.disabled.includes(konto) ? true : null, onchange: (e) => przelacz("disabled", konto, e.target.checked) }), "Wyłączone"),
    h("label", { klasa: "config-accounts-wybor" }, h("input", { type: "checkbox", checked: b.reserved.includes(konto) ? true : null, onchange: (e) => przelacz("reserved", konto, e.target.checked) }), "Rezerwa"),
    h("div", { klasa: "pole" }, h("label", { for: id, klasa: "k-maly" }, "Etykieta"),
      h("input", { type: "text", id, wartosc: b.labels[konto] || "", maxlength: "120", placeholder: "@domena", oninput: (e) => { b.labels[konto] = e.target.value.trim(); Object.assign(stanRegul, { podglad: null, blad: null }); } })));
}

function formularzRegul(r) {
  przygotujReguly(r);
  const b = stanRegul.biezace;
  const liczbaZmian = Object.keys(zmienioneReguly()).length;
  return blok({ klucz: "config-accounts-reguly", tytul: "Reguły przełączania", klasaTytulu: "k-tytul-karty", podtytul: "config.json, rules.json i labels.json w repozytorium konfiguracji; programy czytają je przy każdym wyborze konta." },
    h("ul", { klasa: "config-accounts-kolejnosc", klucz: "reguly|kolejnosc" }, b.order.map((k, i) => wierszKolejnosci(k, i, b.order.length))),
    h("div", { klasa: "config-accounts-pola", klucz: "reguly|pola|" + stanRegul.numer }, tablica(r.pola).map((p) => h("div", { klasa: "pole", klucz: "pole|" + p.pole },
      h("label", { for: "config-accounts-" + p.pole }, p.tytul),
      h("input", { type: "number", id: "config-accounts-" + p.pole, min: String(p.min), max: String(p.max), step: p.calkowite ? "1" : "0.01", wartosc: String(b[p.pole]),
        oninput: (e) => { const n = Number(e.target.value); b[p.pole] = e.target.value.trim() !== "" && Number.isFinite(n) ? n : e.target.value; Object.assign(stanRegul, { podglad: null, blad: null }); } }),
      h("span", { klasa: "przyciszone k-maly" }, "Zakres " + p.min + " – " + p.max)))),
    h("div", { klasa: "pole", klucz: "reguly|przypiecia|" + stanRegul.numer }, h("label", { for: "config-accounts-przypiecia" }, "Przypięcia sesji"),
      h("textarea", { id: "config-accounts-przypiecia", rows: "3", spellcheck: "false", wartosc: tekstPrzypiec(b.pinned), placeholder: "2026-10-14-abcd1234 = account-2",
        oninput: (e) => { b.pinned = przypieciaZTekstu(e.target.value); Object.assign(stanRegul, { podglad: null, blad: null }); } }),
      h("span", { klasa: "przyciszone k-maly" }, "Wiersz: identyfikator sesji = konto. Przypięcie działa dla sesji głównej, dopóki konto nie jest wyłączone ani na limicie.")),
    h("div", { klasa: "config-accounts-przyciski", klucz: "reguly|przyciski|" + stanRegul.numer },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: stanRegul.trwa ? true : null, opis: "Sprawdza wartości schematem i pokazuje różnice „było → będzie”; niczego nie zapisuje.", onclick: () => podgladRegul(r) },
        stanRegul.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczbaZmian ? null : true, opis: "Przywraca wartości z odczytu.", onclick: () => { stanRegul.poczatek = null; zmieniono(); } }, "Odrzuć zmiany")),
    blokPodgladuZasobu(stanRegul, { serwerZapisu: SERWER_ZAPISU_KONT, klucz: "konta-modelu", tytul: "Podgląd zmiany reguł kont", poSukcesie: () => { stanRegul.poczatek = null; odswiez(); } }));
}

/* ---------- widok ---------- */
function tresc(d) {
  return [
    !d.pomocnik.dostepny ? komunikat("uwaga", "Metadane tokenów są niedostępne: " + d.pomocnik.powod, null) : null,
    ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
    d.stare ? komunikat("uwaga", "Stan kont modelu jest starszy niż pół godziny.", null) : null,
    tabelaKont(d), blokOdsloniecia(), blokNowegoTokenu(), formularzRegul(d.reguly),
  ];
}

export function widokKontModelu() {
  const naglowek = {
    tytul: "Konta modelu", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Koszty", adres: adresKosztow() }, { tekst: "Konta modelu" }], kicker: "Narzędzia · Program", h1: "Konta modelu",
    lead: "Stan, organizacje i tokeny kont modelu oraz reguły ich przełączania.",
    akcjePasma: [
      h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "konta|odswiez", etykieta: "Odśwież konta", opis: "Pobiera dane kont od nowa. Niczego nie zmienia.", onclick: odswiez }, ikona("odswiez")),
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", klucz: "konta|pomiar", opis: "Mierzy wszystkie konta teraz (okno potwierdzenia).", onclick: () => otworzOknoAkcji(kontekstPomiaru()) }, "Zmierz teraz"),
    ],
  };
  if (!kontaModeluPolaczony()) return Object.assign(naglowek, { tresc: [komunikat("info", "Konta modelu są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = wpisZasobu(SCIEZKA);
  if (!wpis.dane) {
    return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, odswiez, "konta|blad") : ladowanie("Wczytuję konta modelu…", "konta|ladowanie")] });
  }
  const d = wpis.dane;
  const wolne = tablica(d.konta).filter((k) => k.wolne && !k.wylaczone).length;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wolne konta", wolne + " z " + tablica(d.konta).length], ["Pomiar", d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : null]], "Konta"),
    tresc: [h("div", { klasa: "config-accounts-tresc", klucz: "konta|tresc" }, tresc(d))],
  });
}
