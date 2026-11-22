// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { h } from "../../common/dom-tree.js";
import { ilosc, liczba, tablica } from "../../common/formatting.js";
import { zadanieJson } from "../../common/communication.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { bindResource, createResource, hasData, resourceFreshness } from "../../common/resource-model.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { potwierdzAkcje } from "../confirm-adapter/confirm-adapter.js";
import { komunikat } from "../message/message.js";
import { miernik } from "../gauge/gauge.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { wylogujLokalnie } from "../login/login.js";

/* ---------- Wydania z panelu: kontrola → przygotowanie → podgląd → wydanie → po wydaniu; cofnięcie jednym przyciskiem; push main osobno ----------
   Akcje stoją w jednym miejscu szkieletu strony (główna + „Więcej ▾”), historia to `data-table` z `filter-list`, a stany odczytów pokazuje `Resource`. */
/* Moduły strony są sklejane w jeden skrypt, więc nazwy najwyższego poziomu muszą być unikalne w całej stronie (stąd przyrostki „Wydan”). */
const SERWER_WYDAN = "danaco-nexus";
const OKRES_ODPYTYWANIA_MS = 2000;
const MAKS_BLEDOW_POLACZENIA = 150;
const stanWydan = { kontrola: { trwa: false, blad: null }, podglad: null, zrzuty: {}, zadanie: null, postep: null, bledyPolaczenia: 0, czasomierz: null };
const zasobWydan = bindResource(createResource({ source: "manual" }), pobierzDaneWydan, { onChange: () => odswiezWidok() });

function opisBleduWydan(r) {
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return b.komunikat + (b.pomoc ? " " + b.pomoc : "");
}

function daneWydan() {
  return hasData(zasobWydan) ? zasobWydan.data : null;
}

async function pobierzDaneWydan() {
  const r = await zadanieJson(app.adres, "/api/releases/state", { limit: 30000 });
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  throw new Error(opisBleduWydan(r));
}

/* Po każdym odczycie stanu: wznowienie odpytywania trwającego zadania i odczyt podglądu przygotowanej wersji. */
async function odswiezWydania() {
  await zasobWydan.reload();
  const d = daneWydan();
  if (!d || zasobWydan.state === "error") return;
  if (d.zadanie && d.zadanie.stan === "w-toku" && !stanWydan.zadanie) rozpocznijOdpytywanieWydan(d.zadanie.id);
  if (d.gotowa && (!stanWydan.podglad || stanWydan.podglad.wersja !== d.gotowa.wersja)) pobierzPodgladWydania(d.gotowa.wersja);
  if (!d.gotowa) Object.assign(stanWydan, { podglad: null, zrzuty: {} });
}

function pobierzPodgladWydania(wersja) {
  const zasob = createResource({ source: "manual" });
  stanWydan.podglad = { wersja, zasob };
  bindResource(zasob, () => odczytajPodglad(wersja), { onChange: () => odswiezWidok() });
  zasob.reload();
}

async function odczytajPodglad(wersja) {
  const r = await zadanieJson(app.adres, "/api/releases/preview?version=" + encodeURIComponent(wersja), { limit: 30000 });
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  throw new Error(opisBleduWydan(r));
}

async function pobierzZrzutWydania(wersja, nazwa) {
  stanWydan.zrzuty[nazwa] = { trwa: true };
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/releases/screenshot?version=" + encodeURIComponent(wersja) + "&name=" + encodeURIComponent(nazwa), { limit: 30000 });
  stanWydan.zrzuty[nazwa] = r.siec && r.dane && r.dane.ok === true ? { adres: "data:image/png;base64," + r.dane.dane } : { blad: opisBleduWydan(r) };
  odswiezWidok();
}

async function sprawdzWydania() {
  stanWydan.kontrola = { trwa: true, blad: null };
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/releases/check", { metoda: "POST", cialo: {}, limit: 90000 });
  stanWydan.kontrola = { trwa: false, blad: r.siec && r.dane && r.dane.ok === true ? null : opisBleduWydan(r) };
  await odswiezWydania();
}

/* Odpytywanie postępu zadania. Instalacja restartuje usługę panelu, więc chwilowy brak odpowiedzi jest oczekiwany: zadanie działa poza usługą i stan wraca z plików. */
function rozpocznijOdpytywanieWydan(identyfikator) {
  clearTimeout(stanWydan.czasomierz);
  Object.assign(stanWydan, { zadanie: identyfikator, bledyPolaczenia: 0, postep: { id: identyfikator, stan: "w-toku", etap: "Start zadania", procent: 0, ogon: [], pamiec: {} } });
  odswiezWidok();
  stanWydan.czasomierz = setTimeout(odpytajPostepWydan, 600);
}

async function odpytajPostepWydan() {
  const identyfikator = stanWydan.zadanie;
  if (!identyfikator) return;
  const r = await zadanieJson(app.adres, "/api/releases/progress?id=" + encodeURIComponent(identyfikator), { limit: 8000 });
  if (stanWydan.zadanie !== identyfikator) return;
  if (r.siec && r.dane && r.dane.ok === true) {
    stanWydan.bledyPolaczenia = 0;
    stanWydan.postep = r.dane;
    if (r.dane.stan !== "w-toku") {
      stanWydan.zadanie = null;
      odswiezWidok();
      await odswiezWydania();
      return;
    }
  } else if (++stanWydan.bledyPolaczenia > MAKS_BLEDOW_POLACZENIA) {
    stanWydan.zadanie = null;
    stanWydan.postep = Object.assign({}, stanWydan.postep, { stan: "blad", etap: "Utracono połączenie z usługą na dłużej niż 5 minut. Sprawdź wersję na obu serwerach." });
  }
  odswiezWidok();
  stanWydan.czasomierz = setTimeout(odpytajPostepWydan, OKRES_ODPYTYWANIA_MS);
}

/* Zasób zmienia stan i przerysowuje widok jeszcze przed ustawieniem `pending`, więc o trwającym pobraniu decyduje stan zasobu (inaczej przerysowanie ruszałoby pobranie bez końca). */
function pobieranieWydanTrwa() {
  return zasobWydan.state === "loading" || zasobWydan.state === "refreshing";
}

export function pobierzWydania(t) {
  if (!t || t.widok !== "wydania" || !serviceConnected()) return;
  if (!pobieranieWydanTrwa() && zasobWydan.state !== "error" && (!zasobWydan.fetchedAt || Date.now() - zasobWydan.fetchedAt > 20000)) odswiezWydania();
}

/* ---------- potwierdzenia ---------- */
function poSukcesieWydan(odp) {
  const id = odp && odp.szczegoly && odp.szczegoly.id;
  if (id) rozpocznijOdpytywanieWydan(id);
}

function kontekstAkcjiWydan(akcja, cel, opisy) {
  return Object.assign({ serwer: SERWER_WYDAN, akcja, cel, kicker: "Wydania", ostrzezenia: [], poSukcesie: poSukcesieWydan }, opisy);
}

function kontekstPrzygotowania() {
  return kontekstAkcjiWydan("release-prepare", {}, {
    tytul: "Przygotować wersję do wydania?", przycisk: "Przygotuj", tytulSukcesu: "Przygotowanie rozpoczęte", tytulBledu: "Nie rozpoczęto przygotowania",
    fakty: [["Kroki", "walidator, testy jednostkowe, wersja, przeglądarka i staging"], ["Czas", "ok. 2 min 25 s"], ["Produkcja", "bez zmian"]],
    coSieStanie: ["Narzędzie wydań sprawdza kod z gałęzi main i zostawia wersję „gotową”. Produkcja się nie zmienia, a wydanie to osobny krok."],
    ryzyko: { poziom: "niskie", powod: "przygotowanie uruchamia tylko testy i próbną usługę (staging)." }, cofniecie: "Tak: przygotowaną wersję można zostawić albo przygotować od nowa.", odwracalne: "yes",
  });
}

function kontekstWydania(g, p) {
  const ryzyko = p ? p.ryzyko : { poziom: "srednie", powod: "nie wczytano podglądu zmian." };
  const d = daneWydan();
  return kontekstAkcjiWydan("release-run", { wersja: g.wersja }, {
    tytul: "Wydać wersję " + g.wersja + " na produkcję?", przycisk: "Wydaj", tytulSukcesu: "Wydanie rozpoczęte", tytulBledu: "Nie rozpoczęto wydania",
    fakty: [["Wersja", g.wersja], ["Obecna produkcja", d.produkcja ? d.produkcja.wersja : "—"], ["Serwery", "danaco-nexus"], ["Commity", p ? String(p.liczba_commitow) : "—"], ["Czas", "ok. 1 min"]],
    coSieStanie: ["Wersja zostanie zainstalowana na obu serwerach, a usługa panelu uruchomi się ponownie: strona rozłączy się na kilka sekund i połączy sama.",
      "Po instalacji: zdrowie obu usług, strona 200 i pamięć (3 pomiary co minutę). Przy błędzie albo pamięci powyżej 95 % limitu produkcja wraca sama do poprzedniej wersji."],
    ryzyko, cofniecie: "Tak: przycisk „Cofnij” przywraca poprzednią wersję (" + (d.poprzednia || "brak") + ") na obu serwerach w ok. 40 s.", odwracalne: "yes",
  });
}

function kontekstCofnieciaWydania(wersja) {
  const d = daneWydan();
  return kontekstAkcjiWydan("release-rollback", wersja ? { wersja } : {}, {
    tytul: wersja ? "Cofnąć do wersji " + wersja + "?" : "Cofnąć produkcję do poprzedniej wersji?", przycisk: "Cofnij", tytulSukcesu: "Cofnięcie rozpoczęte", tytulBledu: "Nie rozpoczęto cofnięcia", danger: true,
    fakty: [["Do wersji", wersja || d.poprzednia || "—"], ["Z wersji", d.produkcja ? d.produkcja.wersja : "—"], ["Serwery", "danaco-nexus"], ["Czas", "ok. 40 s"]],
    coSieStanie: ["Produkcja wróci do starszego kodu na obu serwerach, a usługa panelu uruchomi się ponownie. Cofnięcie pomija testy staging, a po nim idzie ta sama kontrola co po wydaniu."],
    ryzyko: { poziom: "srednie", powod: "produkcja wraca do starszego kodu, który nie zna najnowszych zmian." }, cofniecie: "Tak: wersję, z której cofasz, można wydać ponownie albo przygotować od nowa.", odwracalne: "yes",
  });
}

function kontekstPushu() {
  const d = daneWydan();
  return kontekstAkcjiWydan("push-main", {}, {
    tytul: "Wypchnąć main do GitHuba?", przycisk: "Wypchnij", tytulSukcesu: "Push rozpoczęty", tytulBledu: "Nie rozpoczęto pushu",
    fakty: [["Commity do wysłania", d.przed_githubem === null ? "?" : String(d.przed_githubem)], ["Gałąź", "main"], ["Poświadczenia", "gh konta wydań"]],
    coSieStanie: ["Commity gałęzi main trafią na GitHub bez nadpisywania historii (bez --force). Push nigdy nie idzie sam."],
    ryzyko: { poziom: "niskie", powod: "push tylko dodaje commity do zdalnego repozytorium." }, cofniecie: "Nie przez panel: wysłane commity poprawia się nowym commitem (git revert).", odwracalne: "no",
  });
}

/* ---------- akcje szkieletu strony ---------- */
function zajeteWydania(d) {
  return d.blokada_zajeta || !!stanWydan.zadanie;
}

function akcjeWydan(d) {
  const g = d.gotowa;
  const zajete = zajeteWydania(d);
  const podglad = stanWydan.podglad && stanWydan.podglad.wersja === (g && g.wersja) ? stanWydan.podglad.zasob.data : null;
  const trwa = "Inne wydanie albo przygotowanie właśnie trwa.";
  const main = g
    ? { id: "release-run", label: "Wydaj", disabled: zajete, opis: zajete ? trwa : "Instaluje przygotowaną wersję na obu serwerach z kontrolą pamięci i powrotem przy błędzie.", onclick: () => potwierdzAkcje(kontekstWydania(g, podglad)) }
    : { id: "release-prepare", label: "Przygotuj", disabled: zajete, opis: zajete ? trwa : "Walidator, testy i staging dla kodu z gałęzi main; produkcja się nie zmienia.", onclick: () => potwierdzAkcje(kontekstPrzygotowania()) };
  const more = [
    g ? { id: "release-prepare", label: "Przygotuj od nowa", disabled: zajete, reason: trwa, hint: "Walidator, testy i staging dla main.", onclick: () => potwierdzAkcje(kontekstPrzygotowania()) } : null,
    { id: "release-check", label: stanWydan.kontrola.trwa ? "Sprawdzam…" : "Sprawdź teraz", disabled: stanWydan.kontrola.trwa, reason: "Kontrola właśnie trwa.", hint: "Drzewo, gałąź, miejsce, blokada, nexus, rozmiar i pamięć.", onclick: sprawdzWydania },
    { id: "release-push", label: "Wypchnij main", disabled: zajete || (d.przed_githubem || 0) <= 0, reason: zajete ? trwa : "Nie ma commitów do wysłania na GitHub.", hint: "Commity main na GitHub, tylko po potwierdzeniu.", onclick: () => potwierdzAkcje(kontekstPushu()) },
    { id: "release-rollback", label: "Cofnij", danger: true, disabled: zajete || !d.poprzednia, reason: zajete ? trwa : "Nie ma poprzedniej wersji produkcji.", hint: "Przywraca poprzednią wersję produkcji na obu serwerach.", onclick: () => potwierdzAkcje(kontekstCofnieciaWydania(null)) },
  ].filter(Boolean);
  return { main, more };
}

/* ---------- widok ---------- */
const POZIOMY_KONTROLI = { ok: "ok", uwaga: "uwaga", blad: "krytyczne", info: "info", neutralne: "neutralna" };

function krokiWydania(kroki) {
  return h("ol", { klasa: "config-releases-kroki", "aria-label": "Kroki wydania", klucz: "kroki" }, tablica(kroki).map((k) => h("li", { klasa: "config-releases-krok", "data-stan": k.stan, klucz: "krok|" + k.id, "aria-current": k.stan === "biezacy" ? "step" : null }, k.etykieta)));
}

function sekcjaKontroli(dane) {
  const k = dane.kontrola;
  const pozycje = k ? tablica(k.pozycje) : [];
  return section({ key: "wydania-kontrola", title: "Kontrola", subtitle: k ? "Sprawdzono " + czasZWiekiem(k.zmierzono) : "Kontrola jeszcze nie była uruchamiana." },
    stanWydan.kontrola.blad ? komunikat("krytyczne", stanWydan.kontrola.blad, null) : null,
    stanWydan.kontrola.trwa ? h("p", { klasa: "przyciszone", rola: "status" }, "Sprawdzam…") : null,
    pozycje.length ? factList({ key: "wydania-kontrola", label: "Wynik kontroli", items: pozycje.map((p) => ({ id: p.klucz, label: p.nazwa, value: plakietka(POZIOMY_KONTROLI[p.stan] || "neutralna", p.tekst, null) })) }) : null);
}

function zrzutyTestu(p) {
  const zrzuty = tablica(p.staging.zrzuty);
  if (!zrzuty.length) return null;
  return h("div", { klasa: "config-releases-zrzuty", klucz: "podglad|zrzuty", "aria-label": "Zrzuty ekranu z testu staging" }, zrzuty.map((z) => {
    const w = stanWydan.zrzuty[z.nazwa];
    return h("figure", { klasa: "config-releases-zrzut", klucz: "zrzut|" + z.nazwa },
      w && w.adres ? h("img", { klasa: "config-releases-miniatura", src: w.adres, alt: "Zrzut ekranu: " + z.podpis }) : h("button", {
        type: "button", klasa: "config-releases-miniatura config-releases-miniatura-pusta", disabled: w && w.trwa ? true : null, opis: w && w.blad ? w.blad : "Wczytuje zrzut ekranu z testu staging.",
        onclick: () => pobierzZrzutWydania(p.wersja, z.nazwa),
      }, w && w.trwa ? "Wczytuję…" : (w && w.blad ? "Nie wczytano" : "Pokaż")),
      h("figcaption", null, z.podpis));
  }));
}

function commityPodgladu(p) {
  const commity = tablica(p.commity).map((c) => Object.assign({ id: c.sha }, c));
  return filterList({
    key: "wydania-commity", items: commity, label: "Filtry commitów", step: 10, emptyText: "Brak commitów od produkcji.", text: (c) => c.sha + " " + c.temat, dimensions: [],
    render: (widoczne) => dataTable({
      key: "wydania-commity-tabela", label: "Commity od produkcji", rows: widoczne, rowLabel: (c) => "Commit " + c.sha, emptyText: "Brak commitów od produkcji.",
      columns: [{ id: "sha", label: "Commit", priority: 1, main: true, value: (c) => c.sha, render: (c) => h("span", { klasa: "config-releases-mono" }, c.sha) }, { id: "temat", label: "Temat", priority: 1, value: (c) => c.temat }],
    }),
  });
}

function trescPodgladu(p) {
  return [
    h("div", { klasa: "config-releases-rzad", klucz: "podglad|podsumowanie" },
      plakietka("info", ilosc(p.liczba_commitow, "commit", "commity", "commitów"), null), plakietka("neutralna", ilosc(p.pliki, "plik", "pliki", "plików"), null),
      h("span", { klasa: "config-releases-dodane" }, "+" + liczba(p.dodane, 0)), h("span", { klasa: "config-releases-usuniete" }, "−" + liczba(p.usuniete, 0)),
      plakietka(p.ryzyko.poziom === "niskie" ? "ok" : (p.ryzyko.poziom === "srednie" ? "uwaga" : "krytyczne"), "Ryzyko " + p.ryzyko.poziom, p.ryzyko.powod),
      p.staging.zgodny ? plakietka(p.staging.nieudane ? "krytyczne" : "ok", "Staging " + p.staging.udane + (p.staging.nieudane ? " · błędy " + p.staging.nieudane : " OK"), null)
        : plakietka("uwaga", "Brak wyniku staging dla tej wersji", "Ostatni test staging dotyczył innej wersji.")),
    p.staging.zgodny ? zrzutyTestu(p) : null,
    h("h3", { klasa: "k-etykieta" }, "Commity od produkcji"),
    commityPodgladu(p),
  ];
}

function sekcjaPodgladu(dane) {
  const g = dane.gotowa;
  if (!g) {
    return section({ key: "wydania-podglad", title: "Podgląd", subtitle: "Brak przygotowanej wersji." },
      komunikat("info", "Przygotuj wersję: walidator, testy i staging dla kodu z gałęzi main. Podgląd, zrzuty i ryzyko pojawią się tutaj.", null));
  }
  const podglad = stanWydan.podglad && stanWydan.podglad.wersja === g.wersja ? stanWydan.podglad.zasob : null;
  return section({ key: "wydania-podglad", title: "Podgląd · wersja " + g.wersja, subtitle: "Przygotowano " + czasZWiekiem(g.czas) + (g.test === "bez-testow" ? " bez testów" : ""), resource: podglad || createResource({ source: "manual" }),
    render: trescPodgladu, resourceOptions: { what: "podgląd zmian", emptyWhat: "podglądu", height: 240 } });
}

function sekcjaPostepu() {
  const p = stanWydan.postep;
  if (!p) return null;
  const poziom = p.stan === "ok" ? "ok" : (p.stan === "w-toku" ? "info" : "krytyczne");
  const komunikatKonca = { ok: "Zadanie zakończone.", blad: "Zadanie zakończyło się błędem.", odrzucone: "Zadanie odrzucone: blokada wydań jest zajęta.", nieznane: "Brak zapisu tego zadania." }[p.stan];
  return section({ key: "wydania-postep", title: "Postęp zadania", subtitle: p.id },
    h("div", { klasa: "config-releases-postep", klucz: "postep|pasek", "aria-live": "polite" },
      miernik({ wartosc: p.procent || 0, maks: 100, poziom: poziom === "krytyczne" ? "krytyczne" : "neutralne", etykieta: "Postęp zadania", gruby: true }),
      h("p", { klasa: "config-releases-mono", klucz: "postep|etap" }, (p.procent || 0) + " % · " + (p.etap || "…"))),
    stanWydan.bledyPolaczenia > 0 && p.stan === "w-toku" ? komunikat("info", "Usługa panelu uruchamia się ponownie albo nie odpowiada. Zadanie działa poza nią; stan wróci za chwilę.", null) : null,
    komunikatKonca ? komunikat(poziom, komunikatKonca + (p.blad ? " " + p.blad : ""), null) : null,
    tablica(p.ogon).length ? h("pre", { klasa: "config-releases-kod", tabindex: "0", "aria-label": "Ostatnie wiersze dziennika zadania", klucz: "postep|ogon" }, p.ogon.join("\n")) : null);
}

function wierszPamieciWydan(serwer, udzial) {
  return { id: "pamiec-" + serwer, label: "Pamięć " + serwer.replace("danaco-", ""),
    value: h("span", { klasa: "config-releases-pamiec" }, miernik({ wartosc: (udzial || 0) * 100, maks: 100, poziom: udzial > 0.95 ? "krytyczne" : (udzial > 0.85 ? "uwaga" : "neutralne"), etykieta: "Pamięć usługi " + serwer, progi: [95] }),
      h("span", { klasa: "config-releases-mono" }, udzial === null || udzial === undefined ? "bez limitu" : liczba(udzial * 100, 1) + " %")) };
}

function sekcjaPoWydaniu(dane) {
  const p = stanWydan.postep;
  const dotyczy = p && (p.akcja === "release-run" || p.akcja === "release-rollback");
  const w = dotyczy ? p.rejestr : null;
  const pamiec = dotyczy ? p.pamiec || {} : {};
  const kontrole = [["Kontrola produkcji", w ? w.kontrola_produkcji === "ok" : null], ["Kontrola pamięci", w ? w.kontrola_pamieci === "ok" : null]];
  return section({ key: "wydania-po-wydaniu", title: "Po wydaniu", subtitle: dotyczy ? "Zadanie " + p.id : "Pojawi się po wydaniu albo cofnięciu." },
    factList({ key: "wydania-po", label: "Stan po wydaniu", items: Object.entries(pamiec).map(([serwer, udzial]) => wierszPamieciWydan(serwer, udzial))
      .concat(kontrole.map(([nazwa, ok]) => ({ id: nazwa, label: nazwa, value: plakietka(ok === null ? "neutralna" : (ok ? "ok" : "krytyczne"), ok === null ? "—" : (ok ? "OK" : "Błąd"), null) }))) }),
    Object.keys(pamiec).length ? null : h("p", { klasa: "przyciszone", klucz: "po|brak-pamieci" }, "Pomiary pamięci (3 co minutę) pokażą się w trakcie wydania."),
    dane.produkcja ? h("p", { klasa: "k-maly", klucz: "po|wersja" }, "Na produkcji: " + dane.produkcja.wersja + (dane.produkcja.od ? " od " + czasZWiekiem(dane.produkcja.od) : "") + ".") : null);
}

function poziomTestuWydan(test) {
  return test === "ok" ? "ok" : (test === "bez-testow" ? "uwaga" : "krytyczne");
}

function sekcjaHistorii(dane) {
  const wpisy = tablica(dane.historia).map((w, i) => Object.assign({ id: w.wersja + "@" + (w.od || i) }, w));
  const opcjeTestu = [["ok", "OK"], ["bez-testow", "Bez testów"], ["inny", "Błąd"]].filter(([wartosc]) => wpisy.some((w) => testWydan(w) === wartosc)).map(([value, label]) => ({ value, label }));
  const zajete = zajeteWydania(dane);
  return section({ key: "wydania-historia", title: "Historia", subtitle: ilosc(wpisy.length, "wpis", "wpisy", "wpisów") },
    filterList({
      key: "wydania-historia", items: wpisy, label: "Filtry historii wydań", step: 10, emptyText: "Rejestr wydań jest pusty.", text: (w) => w.wersja + " " + (w.cofniecie_z || ""),
      dimensions: [{ id: "test", label: "Test", value: testWydan, options: opcjeTestu }],
      render: (widoczne) => dataTable({
        key: "wydania-historia-tabela", label: "Historia wydań", rows: widoczne, rowLabel: (w) => "Wersja " + w.wersja, emptyText: "Rejestr wydań jest pusty.",
        columns: [
          { id: "wersja", label: "Wersja", priority: 1, main: true, sortable: true, value: (w) => w.wersja, render: (w) => [h("span", { klasa: "config-releases-mono" }, h("b", null, w.wersja)), w.cofniecie_z ? " (cofnięcie z " + w.cofniecie_z + ")" : ""] },
          { id: "od", label: "Od", priority: 2, sortable: true, value: (w) => w.od || "", render: (w) => (w.od ? czasZWiekiem(w.od) : "—") },
          { id: "do", label: "Do", priority: 3, value: (w) => w.do || "", render: (w) => (w.na_produkcji ? "teraz" : (w.do ? czasZWiekiem(w.do) : "—")) },
          { id: "test", label: "Test", priority: 1, sortable: true, value: (w) => String(w.test || ""), render: (w) => plakietka(poziomTestuWydan(w.test), w.test === "ok" ? "OK" : (w.test === "bez-testow" ? "Bez testów" : String(w.test || "—")), null) },
          { id: "czas", label: "Czas", priority: 3, numeric: true, value: (w) => w.czas_s || 0, render: (w) => (w.czas_s ? Math.floor(w.czas_s / 60) + " min " + String(Math.round(w.czas_s % 60)).padStart(2, "0") + " s" : "—") },
        ],
        actions: (w) => ({ main: w.byla_na_produkcji && !w.na_produkcji && !zajete ? { label: "Cofnij tu", icon: "szewron", opis: "Cofa produkcję do tej wersji na obu serwerach.", onclick: () => potwierdzAkcje(kontekstCofnieciaWydania(w.wersja)) } : null }),
      }),
    }));
}

function testWydan(w) {
  return w.test === "ok" || w.test === "bez-testow" ? w.test : "inny";
}

export function widokWydania() {
  const naglowek = {
    tytul: "Wydania", kicker: topicLabelOfRoute("releases"), h1: "Wydania",
    lead: "Staging i produkcja: kontrola, podgląd, wydanie z kontrolą pamięci i cofnięcie jednym przyciskiem.",
    // Odświeżanie i świeżość szkieletu strony: odczyt na żądanie przyciskiem ⟳ (stan wydań).
    refresh: odswiezWydania, freshness: Object.assign(resourceFreshness(zasobWydan), { connected: serviceConnected() }),
  };
  if (!serviceConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Wydania są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const d = daneWydan();
  if (!d) return Object.assign(naglowek, { tresc: [resourceView(zasobWydan, { key: "wydania", what: "stan wydań", emptyWhat: "danych wydań", height: 240, onRetry: odswiezWydania })] });
  if (!d.dostepne) return Object.assign(naglowek, { tresc: [komunikat("info", d.powod || "Wydania działają tylko na serwerze, na którym leży projekt.", null)] });
  return Object.assign(naglowek, {
    actions: akcjeWydan(d),
    skrot: kartaSkrotu([["Wersja", d.produkcja ? d.produkcja.wersja : null], ["Od", d.produkcja && d.produkcja.od ? czasZWiekiem(d.produkcja.od) : null],
      ["Przed GitHubem", d.przed_githubem === null ? null : ilosc(d.przed_githubem, "commit", "commity", "commitów")], ["Serwery", "danaco-nexus"]], "Produkcja"),
    tresc: [
      resourceView(zasobWydan, { key: "wydania", what: "stan wydań", height: 240, onRetry: odswiezWydania, render: () => [
        krokiWydania(d.kroki),
        h("div", { klasa: "config-releases-uklad", klucz: "uklad|1" }, sekcjaKontroli(d), sekcjaPodgladu(d)),
        stanWydan.postep ? sekcjaPostepu() : null,
        h("div", { klasa: "config-releases-uklad", klucz: "uklad|2" }, sekcjaPoWydaniu(d), sekcjaHistorii(d)),
      ] }),
    ],
  });
}
