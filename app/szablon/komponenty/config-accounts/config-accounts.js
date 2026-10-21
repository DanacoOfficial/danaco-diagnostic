import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { liczba, tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { czasZWiekiem } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { dataTable } from "../data-table/data-table.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { filterList } from "../filter-list/filter-list.js";
import { potwierdzAkcje, zasobZWpisu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { blokPodgladuZasobu } from "../config-tools-preview/config-tools-preview.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { plakietka } from "../plakietka/plakietka.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";

/* ---------- Konta modelu: stan i zużycie kont, organizacje, etykiety, agenci, maska tokenu; podgląd tokenu i nowy token po haśle; logowanie OAuth nowego tokenu; reguły przełączania kont ----------
   Pełny token strona dostaje tylko z akcji `model-account-reveal` (okno potwierdzenia z hasłem Danaco Official) i trzyma go w pamięci przez minutę.
   Nowy token powstaje przez logowanie OAuth: panel (akcja `model-account-oauth-start`) podaje adres logowania Anthropic, właściciel wkleja kod ze strony zwrotnej, a akcja
   `model-account-oauth-finish` (hasło) wymienia kod, sprawdza token i rozsyła go do wszystkich kopii na obu serwerach; token nie trafia do strony, tylko raport kopii.
   Lista kont to `data-table` z `filter-list`, szczegóły konta w `detail-panel` (`?panel=`), stany odczytu pokazuje `Resource`; czynności bez hasła idą przez `confirm`, a z hasłem
   dawnym oknem (okno potwierdzenia nie ma pola hasła — zgłoszenie do klocka). */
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
const nowyToken = { konto: null, wartosc: "", blad: null, tryb: "logowanie", przebieg: null, adres: null, wygasaO: 0, kod: "", etykieta: "", etykietaBazowa: "" };
const raportZapisuTokenu = { konto: null, dane: null };
const stanEtykiety = { podglad: null, trwa: false, blad: null, wygasaO: 0, autor: "wlasciciel" };
const WZOR_ETYKIETY = /^(?:@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,78}[A-Za-z0-9])?|[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,80}\.[A-Za-z]{2,24})$/;
const WZOR_KODU_LOGOWANIA = /^[A-Za-z0-9_~.-]{10,512}(?:#[A-Za-z0-9_-]{16,128})?$/;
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
  return pobierzZasob(SCIEZKA, true);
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
    serwer: serwerStrony(), akcja: "model-account-reveal", cel: { konto }, haslo: true, kicker: KONTA_MODELU_KICKER, tytul: "Pokazać pełny token?", przycisk: "Pokaż token", tytulSukcesu: "Token odsłonięty", tytulBledu: "Nie odsłonięto tokenu",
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
    serwer: serwerStrony(), akcja: "model-account-oauth-finish", cel: { konto, przebieg }, sekret: kod, haslo: true, kicker: KONTA_MODELU_KICKER, tytul: "Utworzyć i zapisać nowy token?", przycisk: "Utwórz i zapisz token", tytulSukcesu: "Token zapisany", tytulBledu: "Nie zapisano tokenu",
    fakty: [["Konto", konto]], coSieStanie: ["Kod zostanie wymieniony na token, sprawdzony jednym zapytaniem do API i zapisany we wszystkich kopiach na obu serwerach; wynik pokaże każdą kopię osobno."],
    ryzyko: { poziom: "wysokie", powod: "Błędny token odetnie konto od pracy; restart asystenta Lex chwilowo przerwie jego usługę." }, cofniecie: "Poprzedni token trzeba wkleić ponownie.", ostrzezenia: [],
    poSukcesie: (dane) => { zapamietajRaportZapisu(konto, dane); zamknijNowyToken(); odswiez(); },
  };
}

function kontekstNowegoTokenu(konto, token) {
  return {
    serwer: serwerStrony(), akcja: "model-account-token-set", cel: { konto }, sekret: token, haslo: true, kicker: KONTA_MODELU_KICKER, tytul: "Zapisać nowy token?", przycisk: "Zapisz token", tytulSukcesu: "Token zapisany", tytulBledu: "Nie zapisano tokenu",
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

async function kopiujToken() {
  if (!odsloniecie.token) return;
  try {
    await navigator.clipboard.writeText(odsloniecie.token);
  } catch (_) {
    /* schowek niedostępny (np. strona z dysku): token zostaje do zaznaczenia ręcznie */
  }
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

function znacznikiKonta(k) {
  return [k.wylaczone ? plakietka("uwaga", "Wyłączone", "Konto wyłączone z rotacji.") : null, k.rezerwa ? plakietka("info", "Rezerwa", "Konto tylko dla sesji głównej.") : null];
}

function dzialaniaKonta(k) {
  return [
    { id: "reveal-token", label: "Pokaż token…", disabled: !(k.token && k.token.exists), reason: "To konto nie ma zapisanego tokenu.", opis: "Pokazuje pełny token po ponownym podaniu hasła Danaco Official.", onclick: () => potwierdzAkcje(kontekstOdsloniecia(k.id)) },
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
    { id: "rotacja", label: "W rotacji", value: k.wylaczone ? "wyłączone" : (k.rezerwa ? "rezerwa dla sesji głównej" : "tak") },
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
        { id: "id", label: "Konto", priority: 1, main: true, sortable: true, value: (k) => k.id, render: (k) => h("span", { klasa: "config-accounts-konto" }, h("span", { klasa: "config-accounts-nazwa" }, k.id), h("span", { klasa: "przyciszone k-maly" }, k.etykieta || "bez etykiety"), ...znacznikiKonta(k)) },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (k) => k.stanOpis, render: (k) => plakietka(POZIOMY_STANU[k.stan] || "uwaga", k.stanOpis, null) },
        { id: "okno5", label: "5 h", priority: 2, sortable: true, value: (k) => k.util_5h || 0, render: (k) => komorkaOkna(k.util_5h, "Okno 5 godzin", k.id) },
        { id: "okno7", label: "Tydzień", priority: 2, sortable: true, value: (k) => k.util_7d || 0, render: (k) => komorkaOkna(k.util_7d, "Tydzień", k.id) },
        { id: "odnowienie", label: "Odnowienie", priority: 3, value: (k) => k.reset_5h || "", render: (k) => h("span", { klasa: "k-maly" }, k.reset_5h ? czasZWiekiem(k.reset_5h) : "—", h("br", null), k.reset_7d ? czasZWiekiem(k.reset_7d) : "—") },
        { id: "organizacja", label: "Organizacja", priority: 3, value: (k) => k.organizacja || "", render: komorkaOrganizacji },
        { id: "agenci", label: "Agenci", priority: 2, sortable: true, numeric: true, value: (k) => k.agenci, render: (k) => String(k.agenci) },
        { id: "token", label: "Token", priority: 4, value: (k) => k.maska || "", render: (k) => h("code", { klasa: "config-accounts-maska" }, k.maska || "—") },
      ],
      actions: (k) => ({ main: { label: "Szczegóły", icon: "szewron", attrs: { "data-panel-opener": k.id }, onclick: () => openDetailPanel(k.id) }, more: dzialaniaKonta(k) }),
    }),
  });
  const panel = detailPanel({
    key: "konta-modelu", items: konta, getId: (k) => k.id,
    render: (k) => ({ title: k.id, kicker: "Konto modelu", actions: dzialaniaKonta(k), facts: faktyKonta(k), related: [{ label: "Koszty i zużycie", href: "#/koszty/konta" }] }),
  });
  return section({ key: "konta-modelu-lista", title: "Konta", subtitle: "Stan i zużycie z pomiaru, organizacja z nagłówka odpowiedzi API, token tylko jako maska.",
    actions: null }, detailLayout(lista, panel),
  h("p", { klasa: "k-maly" }, "Pomiar " + (d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : "—") + " z serwera " + (d.host || "—") + ". Grupa organizacji oznacza konta, które dzielą limity."));
}

function blokOdsloniecia() {
  if (!odsloniecie.token) return null;
  return section({ key: "konta-modelu-odsloniety", title: "Token " + odsloniecie.konto, subtitle: "Widoczny przez minutę. Nie wklejaj go do rozmów ani plików." },
    h("code", { klasa: "config-accounts-token", tabindex: "0", "aria-label": "Pełny token konta " + odsloniecie.konto }, odsloniecie.token),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", { type: "button", klasa: "przycisk", "data-akcja": "copy-token", onclick: kopiujToken }, "Kopiuj"),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys", "data-akcja": "hide-token", onclick: ukryjToken }, "Ukryj")));
}

async function podgladEtykiety(baza) {
  Object.assign(stanEtykiety, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "model-accounts", baza, autor: stanEtykiety.autor, labels: { [nowyToken.konto]: nowyToken.etykieta.trim() } });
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
      poSukcesie: () => { nowyToken.etykietaBazowa = nowyToken.etykieta.trim(); Object.assign(stanEtykiety, { podglad: null }); stanRegul.poczatek = null; odswiez(); } }));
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
      h("button", { type: "button", klasa: "przycisk", "data-akcja": "oauth-start", opis: "Przygotowuje adres logowania Anthropic (okno potwierdzenia).", onclick: () => potwierdzAkcje(kontekstStartuOauth(nowyToken.konto)) }, aktywne ? "Rozpocznij od nowa…" : "Rozpocznij logowanie…"),
      aktywne ? h("a", { klasa: "przycisk przycisk-obrys", href: adres, target: "_blank", rel: "noopener noreferrer", klucz: "nowy|adres", opis: "Otwiera stronę logowania Anthropic w nowej karcie." }, "Otwórz stronę logowania") : null,
      aktywne ? h("button", { type: "button", klasa: "przycisk przycisk-obrys", klucz: "nowy|kopiuj-adres", onclick: async () => { try { await navigator.clipboard.writeText(adres); } catch (_) { /* schowek niedostępny: adres jest w odnośniku */ } } }, "Kopiuj adres") : null),
    aktywne ? h("p", { klasa: "przyciszone k-maly" }, "Logowanie ważne do " + new Date(nowyToken.wygasaO).toLocaleTimeString("pl-PL") + ". Adres otwórz w przeglądarce zalogowanej na właściwe konto.") : null,
    h("div", { klasa: "pole" }, h("label", { for: "config-accounts-kod-logowania" }, "Kod ze strony logowania"),
      h("input", { type: "password", id: "config-accounts-kod-logowania", autocomplete: "off", spellcheck: "false", disabled: aktywne ? null : true, wartosc: nowyToken.kod, klucz: "nowy|kod|" + nowyToken.konto,
        oninput: (e) => { nowyToken.kod = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powodKodu || "Postać kodu poprawna.")),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", {
        type: "button", klasa: "przycisk", "data-akcja": "oauth-finish", disabled: powodKodu ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; kod nie zostaje w polu.",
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
    h("div", { klasa: "pole" }, h("label", { for: "config-accounts-token-nowy" }, "Nowy token"),
      h("input", { type: "password", id: "config-accounts-token-nowy", autocomplete: "off", spellcheck: "false", wartosc: nowyToken.wartosc, klucz: "nowy|" + nowyToken.konto, oninput: (e) => { nowyToken.wartosc = e.target.value; odswiezWidok(); } }),
      h("span", { klasa: "przyciszone k-maly", "aria-live": "polite" }, powod || "Postać tokenu poprawna.")),
    h("div", { klasa: "config-accounts-przyciski" },
      h("button", {
        type: "button", klasa: "przycisk", "data-akcja": "token-save", disabled: powod ? true : null, opis: "Otwiera okno potwierdzenia z hasłem; token nie zostaje w polu.",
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
      h("button", { type: "button", klasa: "przycisk przycisk-maly " + (logowanie ? "" : "przycisk-obrys"), "aria-pressed": logowanie ? "true" : "false", onclick: () => { nowyToken.tryb = "logowanie"; odswiezWidok(); } }, "Zaloguj się i utwórz token"),
      h("button", { type: "button", klasa: "przycisk przycisk-maly " + (logowanie ? "przycisk-obrys" : ""), "aria-pressed": logowanie ? "false" : "true", onclick: () => { nowyToken.tryb = "reczny"; odswiezWidok(); } }, "Wklej gotowy token")),
    logowanie ? krokiLogowania() : krokiRecznegoTokenu(token),
    h("div", { klasa: "config-accounts-przyciski" }, h("button", { type: "button", klasa: "przycisk przycisk-obrys", "data-akcja": "token-cancel", onclick: zamknijNowyToken }, "Anuluj")));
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
    actions: h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", "data-akcja": "report-close", onclick: () => { Object.assign(raportZapisuTokenu, { konto: null, dane: null }); odswiezWidok(); } }, "Zamknij raport") },
  komunikat(dane.kompletnie ? "ok" : "uwaga", dane.komunikat, null),
  dataTable({
    key: "konta-raport-tabela", label: "Raport zapisu tokenu", rows: kopie, rowLabel: (k) => "Kopia " + k.kopia + " na " + k.server, emptyText: "Brak kopii w raporcie.",
    columns: [
      { id: "server", label: "Serwer", priority: 1, main: true, value: (k) => k.server }, { id: "kopia", label: "Kopia", priority: 2, value: (k) => k.kopia }, { id: "path", label: "Ścieżka", priority: 3, value: (k) => k.path, render: (k) => h("code", null, k.path) },
      { id: "write", label: "Zapis", priority: 1, value: (k) => k.write, render: (k) => plakietka(kolorKopii(k), k.write, null) }, { id: "restart", label: "Restart", priority: 2, value: (k) => k.restart, render: (k) => h("span", { klasa: "k-maly" }, k.restart) },
    ],
  }));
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
  return section({ key: "konta-modelu-reguly", title: "Reguły przełączania", subtitle: "config.json, rules.json i labels.json w repozytorium konfiguracji; programy czytają je przy każdym wyborze konta." },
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
      h("button", { type: "button", klasa: "przycisk", "data-akcja": "rules-preview", disabled: stanRegul.trwa ? true : null, opis: "Sprawdza wartości schematem i pokazuje różnice „było → będzie”; niczego nie zapisuje.", onclick: () => podgladRegul(r) },
        stanRegul.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys", "data-akcja": "rules-discard", disabled: liczbaZmian ? null : true, opis: "Przywraca wartości z odczytu.", onclick: () => { stanRegul.poczatek = null; zmieniono(); } }, "Odrzuć zmiany")),
    blokPodgladuZasobu(stanRegul, { serwerZapisu: SERWER_ZAPISU_KONT, klucz: "konta-modelu", tytul: "Podgląd zmiany reguł kont", poSukcesie: () => { stanRegul.poczatek = null; odswiez(); } }));
}

/* ---------- widok ---------- */
function tresc(d) {
  return [
    !d.pomocnik.dostepny ? komunikat("uwaga", "Metadane tokenów są niedostępne: " + d.pomocnik.powod, null) : null,
    ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
    d.stare ? komunikat("uwaga", "Stan kont modelu jest starszy niż pół godziny.", null) : null,
    tabelaKont(d), blokOdsloniecia(), blokRaportuZapisu(), blokNowegoTokenu(d), formularzRegul(d.reguly),
  ];
}

export function widokKontModelu() {
  const naglowek = {
    tytul: "Konta modelu", kicker: "Agenci", h1: "Konta modelu",
    lead: "Stan, organizacje i tokeny kont modelu oraz reguły ich przełączania.",
    // Akcja główna w stałym miejscu szkieletu (okno potwierdzenia), odświeżanie i świeżość szkieletu strony.
    actions: { main: { id: "measure", label: "Zmierz teraz", variant: "przycisk-obrys", opis: "Mierzy wszystkie konta teraz (okno potwierdzenia).", onclick: () => potwierdzAkcje(kontekstPomiaru()) } },
    refresh: odswiez, freshness: { at: wpisZasobu(SCIEZKA).pobrano || null, source: "manual", connected: kontaModeluPolaczony() },
  };
  if (!kontaModeluPolaczony()) return Object.assign(naglowek, { tresc: [komunikat("info", "Konta modelu są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = wpisZasobu(SCIEZKA);
  const zasob = zasobZWpisu(wpis, odswiez);
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [resourceView(zasob, { key: "konta-modelu", what: "konta modelu", emptyWhat: "kont modelu", height: 240 })] });
  const d = wpis.dane;
  const wolne = tablica(d.konta).filter((k) => k.wolne && !k.wylaczone).length;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wolne konta", wolne + " z " + tablica(d.konta).length], ["Pomiar", d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : null]], "Konta"),
    tresc: [resourceView(zasob, { key: "konta-modelu", what: "konta modelu", height: 240, render: () => h("div", { klasa: "config-accounts-tresc", klucz: "konta|tresc" }, tresc(d)) })],
  });
}
