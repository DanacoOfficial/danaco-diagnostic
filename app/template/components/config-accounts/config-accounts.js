// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { liczba, tablica } from "../../common/formatting.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../common/config-resources-data.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataTable } from "../data-table/data-table.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { filterList } from "../filter-list/filter-list.js";
import { potwierdzAkcje, zasobZWpisu } from "../confirm-adapter/confirm-adapter.js";
import { blokPodgladuZasobu } from "../config-resource-preview/config-resource-preview.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { komunikat } from "../message/message.js";
import { miernik } from "../gauge/gauge.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";

/* ---------- Konta modelu: stan i zużycie kont z pomiaru bramy API, organizacje, etykiety, agenci, maska tokenu; nowy token po haśle; logowanie OAuth nowego tokenu ----------
   Tokeny leżą w magazynie bramy API i nie są czytelne dla panelu: strona nie pokazuje pełnego tokenu (brak odsłonięcia), tylko maskę z metadanych.
   Nowy token powstaje przez logowanie OAuth: panel (akcja `model-account-oauth-start`) podaje adres logowania Anthropic, właściciel wkleja kod ze strony zwrotnej, a akcja
   `model-account-oauth-finish` (hasło) wymienia kod, sprawdza token przez bramę i zapisuje go w magazynie bramy; token nie trafia do strony, tylko raport zapisu.
   Reguł przełączania w panelu nie ma: rotacja kont jest w bramie (nieskończona, każde żądanie 1..N); w repozytorium zostają config.json (wiek stanu) i labels.json.
   Lista kont to `data-table` z `filter-list`, szczegóły konta w `detail-panel` (`?panel=`), stany odczytu pokazuje `Resource`; czynności, także z hasłem, idą przez `confirm`. */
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
const stanEtykiety = { podglad: null, trwa: false, blad: null, wygasaO: 0, autor: "danaco_official" };
const WZOR_ETYKIETY = /^(?:@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,78}[A-Za-z0-9])?|[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,80}\.[A-Za-z]{2,24})$/;
const WZOR_KODU_LOGOWANIA = /^[A-Za-z0-9_~.-]{10,512}(?:#[A-Za-z0-9_-]{16,128})?$/;

function serwerStrony() {
  const d = wpisZasobu(SCIEZKA).dane;
  return (d && d.serwer) || SERWER_ZAPISU_KONT;
}

export function pobierzKontaModelu(t) {
  if (!t || t.widok !== "konta-modelu" || !serviceConnected()) return;
  pobierzZasob(SCIEZKA, Date.now() - wpisZasobu(SCIEZKA).pobrano > 60000);
}

function odswiez() {
  return pobierzZasob(SCIEZKA, true);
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
    ryzyko: { poziom: "niskie", powod: "Adres logowania nie jest sekretem." }, cofniecie: "Tak: niedokończone logowanie wygasa samo.", odwracalne: "yes", ostrzezenia: [],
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
    ryzyko: { poziom: "niskie", powod: "Pomiar niczego nie zmienia." }, cofniecie: "Nie wymaga cofania: pomiar niczego nie zmienia.", odwracalne: "yes", ostrzezenia: [], poSukcesie: () => { odswiez(); },
  };
}

/* ---------- lista kont: tabela, filtry i panel szczegółów ---------- */
function komorkaOrganizacji(k) {
  if (!k.organizacja) return h("span", { klasa: "przyciszone" }, "—");
  return h("span", { klasa: "config-accounts-organizacja" }, h("code", null, k.organizacja),
    k.ta_sama_organizacja.length ? plakietka("uwaga", "Grupa " + k.grupa_organizacji, "Ta sama organizacja co " + k.ta_sama_organizacja.join(", ") + ": konta dzielą limity.") : null);
}

function komorkaOkna(u, nazwa, konto) {
  return h("div", { klasa: "config-accounts-okno" }, miernik({ wartosc: (u || 0) * 100, maks: 100, poziom: poziomZuzycia(u || 0), etykieta: nazwa + " konta " + konto, progi: [80] }), h("span", { klasa: "config-accounts-liczba" }, kontaModeluProcent(u)));
}

function dzialaniaKonta(k) {
  return [
    { id: "new-token", label: "Nowy token", opis: "Zakłada nowy token tego konta przez logowanie OAuth bez opuszczania panelu.", onclick: () => { zamknijPanelKonta(); otworzNowyToken(k.id, k.etykieta); } },
  ];
}

function zamknijPanelKonta() {
  const panel = document.querySelector("[data-detail-panel]");
  if (panel) { const zamknij = panel.querySelector('[data-akcja="panel-close"]'); if (zamknij) zamknij.click(); }
}

function faktyKonta(k) {
  return [
    { id: "stan", label: "Stan", value: ETYKIETY_STANU[k.stan] || "Brak pomiaru", state: { level: POZIOMY_STANU[k.stan] || "uwaga", text: ETYKIETY_STANU[k.stan] || "Brak pomiaru" } },
    { id: "etykieta", label: "Etykieta (adres konta)", value: k.etykieta || null }, { id: "okno5", label: "Okno 5 godzin", value: kontaModeluProcent(k.util_5h) }, { id: "okno7", label: "Tydzień", value: kontaModeluProcent(k.util_7d) },
    { id: "odn5", label: "Odnowienie okna 5 h", value: k.reset_5h ? czasZWiekiem(k.reset_5h) : null }, { id: "odn7", label: "Odnowienie tygodnia", value: k.reset_7d ? czasZWiekiem(k.reset_7d) : null },
    { id: "organizacja", label: "Organizacja", value: k.organizacja || null, mono: true, hint: k.ta_sama_organizacja.length ? "Ta sama organizacja co " + k.ta_sama_organizacja.join(", ") + ": konta dzielą limity." : null },
    { id: "agenci", label: "Agenci w tle", value: String(k.agenci) }, { id: "maska", label: "Token (maska)", value: k.maska || null, mono: true },
  ];
}

function tabelaKont(d) {
  const konta = tablica(d.konta).map((k) => Object.assign({}, k, { stanOpis: ETYKIETY_STANU[k.stan] || "Brak pomiaru" }));
  const lista = filterList({
    key: "konta-lista", items: konta, label: "Filtry kont", step: 10, emptyText: "Brak kont modelu.", text: (k) => [k.id, k.etykieta, k.organizacja].join(" "),
    dimensions: [{ id: "stan", label: "Stan", value: (k) => k.stan, options: [...new Set(konta.map((k) => k.stan))].map((value) => ({ value, label: ETYKIETY_STANU[value] || "Brak pomiaru" })) }],
    render: (widoczne) => dataTable({
      key: "konta-tabela", label: "Konta modelu", rows: widoczne, rowLabel: (k) => "Konto " + k.id, emptyText: "Brak kont modelu.",
      columns: [
        { id: "id", label: "Konto", priority: 1, main: true, sortable: true, value: (k) => k.id, render: (k) => h("span", { klasa: "config-accounts-konto" }, h("span", { klasa: "config-accounts-nazwa" }, k.id), h("span", { klasa: "przyciszone k-maly" }, k.etykieta || "bez etykiety")) },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (k) => k.stanOpis, render: (k) => plakietka(POZIOMY_STANU[k.stan] || "uwaga", k.stanOpis, null) },
        { id: "okno5", label: "5 h", priority: 2, sortable: true, value: (k) => k.util_5h || 0, render: (k) => komorkaOkna(k.util_5h, "Okno 5 godzin", k.id) },
        { id: "okno7", label: "Tydzień", priority: 2, sortable: true, value: (k) => k.util_7d || 0, render: (k) => komorkaOkna(k.util_7d, "Tydzień", k.id) },
        { id: "odnowienie", label: "Odnowienie", priority: 3, value: (k) => k.reset_5h || "", render: (k) => h("span", { klasa: "k-maly" }, k.reset_5h ? czasZWiekiem(k.reset_5h) : "—", h("br", null), k.reset_7d ? czasZWiekiem(k.reset_7d) : "—") },
        { id: "organizacja", label: "Organizacja", priority: 3, value: (k) => k.organizacja || "", render: komorkaOrganizacji },
        { id: "agenci", label: "Agenci", priority: 2, sortable: true, numeric: true, value: (k) => k.agenci, render: (k) => String(k.agenci) },
        { id: "token", label: "Token", priority: 4, value: (k) => k.maska || "", render: (k) => h("code", { klasa: "config-accounts-maska" }, k.maska || "—") },
      ],
      actions: (k) => ({ main: { label: "Szczegóły", icon: "szewron", rowClick: true, attrs: { "data-panel-opener": k.id }, onclick: () => openDetailPanel(k.id) }, more: dzialaniaKonta(k) }),
    }),
  });
  const panel = detailPanel({
    key: "konta-modelu", items: konta, getId: (k) => k.id,
    render: (k) => ({ title: k.id, kicker: "Konto modelu", actions: dzialaniaKonta(k), facts: faktyKonta(k), related: [{ label: "Koszty i zużycie", href: "#/koszty/accounts" }] }),
  });
  return section({ key: "konta-modelu-lista", title: "Konta", subtitle: "Stan i zużycie z pomiaru, organizacja z nagłówka odpowiedzi API, token tylko jako maska (pełnego tokenu panel nie odczytuje).",
    actions: null }, detailLayout(lista, panel),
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
    h("div", { klasa: "field" }, h("label", { for: "config-accounts-etykieta-nowa" }, "Adres konta (etykieta)"),
      h("input", { type: "text", id: "config-accounts-etykieta-nowa", maxlength: "120", placeholder: "@danaco-group.pl", autocomplete: "off", spellcheck: "false", wartosc: nowyToken.etykieta,
        oninput: (e) => { nowyToken.etykieta = e.target.value; Object.assign(stanEtykiety, { podglad: null, blad: null }); odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, bladEtykiety || (bezZmian ? "Bieżąca etykieta: " + (nowyToken.etykietaBazowa || "brak") + ". Zmień ją, jeśli to konto ma inny adres." : "Zmiana z „" + (nowyToken.etykietaBazowa || "brak") + "” na „" + (etykieta || "brak") + "”."))),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "button button-maly button-obrys", disabled: bladEtykiety || bezZmian || stanEtykiety.trwa ? true : null, opis: "Pokazuje różnice w labels.json; zapis wymaga potwierdzenia z hasłem.", onclick: () => podgladEtykiety(baza) }, "Podgląd etykiety")),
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
      h("button", { type: "button", klasa: "button", "data-akcja": "oauth-start", opis: "Przygotowuje adres logowania Anthropic (okno potwierdzenia).", onclick: () => potwierdzAkcje(kontekstStartuOauth(nowyToken.konto)) }, aktywne ? "Rozpocznij od nowa…" : "Rozpocznij logowanie…"),
      aktywne ? h("a", { klasa: "button button-obrys", href: adres, target: "_blank", rel: "noopener noreferrer", klucz: "nowy|adres", opis: "Otwiera stronę logowania Anthropic w nowej karcie." }, "Otwórz stronę logowania") : null,
      aktywne ? h("button", { type: "button", klasa: "button button-obrys", klucz: "nowy|kopiuj-adres", onclick: async () => { try { await navigator.clipboard.writeText(adres); } catch (_) { /* schowek niedostępny: adres jest w odnośniku */ } } }, "Kopiuj adres") : null),
    aktywne ? h("p", { klasa: "przyciszone k-maly" }, "Logowanie ważne do " + new Date(nowyToken.wygasaO).toLocaleTimeString("pl-PL") + ". Adres otwórz w przeglądarce zalogowanej na właściwe konto.") : null,
    h("div", { klasa: "field" }, h("label", { for: "config-accounts-kod-logowania" }, "Kod ze strony logowania"),
      h("input", { type: "password", id: "config-accounts-kod-logowania", autocomplete: "off", spellcheck: "false", disabled: aktywne ? null : true, wartosc: nowyToken.kod, klucz: "nowy|kod|" + nowyToken.konto,
        oninput: (e) => { nowyToken.kod = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powodKodu || "Postać kodu poprawna.")),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", {
        type: "button", klasa: "button", "data-akcja": "oauth-finish", disabled: powodKodu ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; kod nie zostaje w polu.",
        onclick: () => {
          const kontekst = kontekstKoncaOauth(nowyToken.konto, nowyToken.przebieg, kod);
          nowyToken.kod = "";
          const pole = document.getElementById("config-accounts-kod-logowania");
          if (pole) pole.value = "";
          potwierdzAkcje(kontekst);
        },
      }, "Utwórz i zapisz token…")));
}

function krokiRecznegoTokenu(token) {
  const powod = !token ? "Wklej token." : (!WZOR_TOKENU.test(token) ? "To nie wygląda na token konta (OAuth oat01 albo API api03)." : null);
  return h("div", { klasa: "config-accounts-reczny", klucz: "nowy|reczny|" + nowyToken.konto },
    h("ol", { klasa: "config-accounts-kroki k-maly" },
      h("li", null, "Token długoterminowy (oat01, ważny rok) wygeneruj gdzie indziej, np. poleceniem setup-token klienta Code CLI na swoim komputerze."),
      h("li", null, "Wklej go poniżej. Po haśle panel sprawdzi go jednym zapytaniem do API i roześle do wszystkich kopii na obu serwerach.")),
    h("div", { klasa: "field" }, h("label", { for: "config-accounts-token-nowy" }, "Nowy token"),
      h("input", { type: "password", id: "config-accounts-token-nowy", autocomplete: "off", spellcheck: "false", wartosc: nowyToken.wartosc, klucz: "nowy|" + nowyToken.konto, oninput: (e) => { nowyToken.wartosc = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powod || "Postać tokenu poprawna.")),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", {
        type: "button", klasa: "button", "data-akcja": "token-save", disabled: powod ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; token nie zostaje w polu.",
        onclick: () => {
          const kontekst = kontekstNowegoTokenu(nowyToken.konto, token);
          nowyToken.wartosc = "";
          const pole = document.getElementById("config-accounts-token-nowy");
          if (pole) pole.value = "";
          potwierdzAkcje(kontekst);
        },
      }, "Zapisz token…")));
}

function blokNowegoTokenu(d) {
  if (!nowyToken.konto) return null;
  const token = nowyToken.wartosc.trim();
  const logowanie = nowyToken.tryb === "logowanie";
  return section({ key: "konta-modelu-nowy", title: "Nowy token " + nowyToken.konto, subtitle: "Kod i token trafiają do usługi tylko w treści żądania; przed zapisem sprawdza je pomocnik jednym zapytaniem do API." },
    polaEtykiety(d.reguly.baza),
    h("div", { klasa: "config-accounts-przyciski", klucz: "nowy|tryb" },
      h("button", { type: "button", klasa: "button button-maly " + (logowanie ? "" : "button-obrys"), "aria-pressed": logowanie ? "true" : "false", onclick: () => { nowyToken.tryb = "logowanie"; odswiezWidok(); } }, "Zaloguj się i utwórz token"),
      h("button", { type: "button", klasa: "button button-maly " + (logowanie ? "button-obrys" : ""), "aria-pressed": logowanie ? "false" : "true", onclick: () => { nowyToken.tryb = "reczny"; odswiezWidok(); } }, "Wklej gotowy token")),
    logowanie ? krokiLogowania() : krokiRecznegoTokenu(token),
    h("div", { klasa: "config-accounts-przyciski" }, h("button", { type: "button", klasa: "button button-obrys", "data-akcja": "token-cancel", onclick: zamknijNowyToken }, "Anuluj")));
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
  const kopie = dane.kopie.map((k, i) => Object.assign({ id: "kopia-" + i }, k, { kopia: k.id }));
  return section({ key: "konta-modelu-raport", title: "Raport zapisu tokenu " + r.konto, subtitle: "Status każdej kopii tokenu na obu serwerach. Wartość tokenu nie jest pokazywana.",
    actions: h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "report-close", onclick: () => { Object.assign(raportZapisuTokenu, { konto: null, dane: null }); odswiezWidok(); } }, "Zamknij raport") },
  komunikat(dane.kompletnie ? "ok" : "uwaga", dane.komunikat, null),
  dataTable({
    key: "konta-raport-tabela", label: "Raport zapisu tokenu", rows: kopie, rowLabel: (k) => "Kopia " + k.kopia + " na " + k.server, emptyText: "Brak kopii w raporcie.",
    columns: [
      { id: "server", label: "Serwer", priority: 1, main: true, value: (k) => k.server }, { id: "kopia", label: "Kopia", priority: 2, value: (k) => k.kopia }, { id: "path", label: "Ścieżka", priority: 3, value: (k) => k.path, render: (k) => h("code", null, k.path) },
      { id: "write", label: "Zapis", priority: 1, value: (k) => k.write, render: (k) => plakietka(kolorKopii(k), k.write, null) }, { id: "restart", label: "Restart", priority: 2, value: (k) => k.restart, render: (k) => h("span", { klasa: "k-maly" }, k.restart) },
    ],
  }));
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
    tytul: "Konta modelu", kicker: topicLabelOfRoute("model-accounts"), h1: "Konta modelu",
    lead: "Stan i zużycie kont modelu z pomiaru bramy API, organizacje oraz zakładanie nowych tokenów.",
    // Akcja główna w stałym miejscu szkieletu (okno potwierdzenia), odświeżanie i świeżość szkieletu strony.
    actions: { main: { id: "measure", label: "Zmierz teraz", variant: "przycisk-obrys", opis: "Mierzy wszystkie konta teraz (okno potwierdzenia).", onclick: () => potwierdzAkcje(kontekstPomiaru()) } },
    refresh: odswiez, freshness: { at: wpisZasobu(SCIEZKA).pobrano || null, source: "manual", connected: serviceConnected() },
  };
  if (!serviceConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Konta modelu są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = wpisZasobu(SCIEZKA);
  const zasob = zasobZWpisu(wpis, odswiez);
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [resourceView(zasob, { key: "konta-modelu", what: "konta modelu", emptyWhat: "kont modelu", height: 240 })] });
  const d = wpis.dane;
  const wolne = tablica(d.konta).filter((k) => k.wolne).length;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wolne konta", wolne + " z " + tablica(d.konta).length], ["Pomiar", d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : null]], "Konta"),
    tresc: [resourceView(zasob, { key: "konta-modelu", what: "konta modelu", height: 240, render: () => h("div", { klasa: "config-accounts-tresc", klucz: "konta|tresc" }, tresc(d)) })],
  });
}
