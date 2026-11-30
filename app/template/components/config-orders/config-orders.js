// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { h } from "../../common/dom-tree.js";
import { ilosc, liczba, tablica } from "../../common/formatting.js";
import { adresKosztow, adresZlecen, zmienParametryAdresu } from "../../common/routes.js";
import { cyklTeraz, zadanieJson } from "../../common/communication.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { TEAM_LABELS } from "../../common/labels.js";
import { bindResource, createResource, hasData, rejectLoad, resolveLoad, resourceFreshness } from "../../common/resource-model.js";
import { dropForm, ensureForm } from "../../common/form-model.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataTable } from "../data-table/data-table.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { przygotujCzynnosc, potwierdzAkcje, wykonajCzynnosc, wykonajPrzygotowana } from "../confirm-adapter/confirm-adapter.js";
import { confirmAction } from "../confirm/confirm.js";
import { powodBlokadyNapraw } from "../button/button.js";
import { komunikat } from "../message/message.js";
import { miernik } from "../gauge/gauge.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { plakietka } from "../badge/badge.js";
import { powiadom } from "../notification/notification.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { wylogujLokalnie } from "../login/login.js";

/* ---------- Centrum zleceń: zlecenia i agenci w tle kolejki zespołu. Listy to `data-table` z `filter-list`, szczegóły w `detail-panel` (`?panel=`) i w wierszu rozwijanym (`?row=`),
   stany ładowania i błędu pokazuje `Resource`, potwierdzenia daje `confirm`. Panel nie ma własnego stanu zlecenia. ---------- */
/* Moduły strony są sklejane w jeden skrypt, więc nazwy najwyższego poziomu muszą być unikalne w całej stronie (stąd przyrostki „Zlec”). */
const OKRES_ODSWIEZANIA_ZLEC_MS = 5000;
const KARTY_ZLEC = [["zlecenia", "Zlecenia"], ["agenci", "Agenci"], ["decyzje", "Decyzje"], ["nowe", "Nowe zlecenie"]];
const TYPY_ZLEC = [["ogolny", "Ogólny"], ["rozpoznanie", "Rozpoznanie"], ["wykonawca", "Wykonawca"], ["planowanie", "Planowanie"], ["weryfikator", "Weryfikator"]];
const POZIOMY_ZLECEN = { pracuje: "ok", wstrzymane: "info", czeka: "uwaga", zakonczone: "neutralna", blad: "krytyczne", zatrzymane: "neutralna", nieznany: "neutralna" };
const POZIOMY_AGENTOW = { uruchamianie: "ok", pracuje: "ok", wstrzymany: "info", gotowy: "uwaga", zakonczony: "neutralna", blad: "krytyczne", zatrzymany: "neutralna" };
const BRAK_KOLEJKI_ZLEC = "Na tym serwerze nie ma kolejki agentów w tle.";
const KLUCZ_FORMULARZA_ZLEC = "zlecenie-nowe";
const POLA_NOWEGO_ZLECENIA = { cel: "", budzet: 15, minuty: 120, tury: null, brakPostepu: 5, effort: "medium", zakres: "", worktree: true, rola_wykonawca: true };
const stanZlec = { karta: "zlecenia", cicho: false, agent: null, agentWiersz: null, slad: { agent: null, zdarzenia: [], przesuniecie: 0, blad: null, trwa: false }, pokazSprawe: null, polecenia: null, czasomierz: null };
const zasobZlec = bindResource(createResource({ source: "auto" }), pobierzListeZlec, { onChange: () => odswiezWidok() });

function naTrasieZlec() {
  return String(location.hash).startsWith("#/zlecenia");
}

function opisBleduZlec(r) {
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return b.komunikat + (b.pomoc ? " " + b.pomoc : "");
}

function usdZlec(wartosc) {
  return Number.isFinite(wartosc) ? "$" + liczba(wartosc, 2) : "—";
}

function trwanieZlec(sekundy) {
  if (!Number.isFinite(sekundy)) return "—";
  const s = Math.max(0, Math.floor(sekundy));
  return s >= 3600 ? Math.floor(s / 3600) + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0") + " h" : Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") + " min";
}

function poziomBudzetuZlec(koszt, budzet) {
  const u = budzet > 0 ? koszt / budzet : 0;
  return u >= 1 ? "krytyczne" : (u >= 0.8 ? "uwaga" : "neutralne");
}

function daneZlec() {
  return hasData(zasobZlec) ? zasobZlec.data : null;
}

function agentPoIdZlec(id) {
  return tablica(daneZlec() && daneZlec().agenci).find((a) => a.id === id) || null;
}

function pracujacyZlec(a) {
  return !!a && (a.stan === "pracuje" || a.stan === "uruchamianie");
}

/* ---------- pobieranie ---------- */
async function pobierzListeZlec() {
  const r = await zadanieJson(app.adres, "/api/orders/list", { limit: 30000 });
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  throw new Error(opisBleduZlec(r));
}

/* Odświeżanie co 5 s jest ciche: dane podmieniają się bez paska postępu i bez skoku układu, a błąd zostawia stare dane z napisem „dane sprzed…”. */
/* Zasób zmienia stan i przerysowuje widok jeszcze przed ustawieniem `pending`, więc o trwającym pobraniu decyduje stan zasobu (inaczej przerysowanie ruszałoby pobranie bez końca). */
function pobieranieZlecTrwa() {
  return stanZlec.cicho || zasobZlec.state === "loading" || zasobZlec.state === "refreshing";
}

async function odswiezCichoZlec() {
  if (pobieranieZlecTrwa()) return;
  stanZlec.cicho = true;
  const numer = ++zasobZlec.requestId;
  try {
    const dane = await pobierzListeZlec();
    resolveLoad(zasobZlec, numer, dane);
  } catch (blad) {
    rejectLoad(zasobZlec, numer, blad);
  }
  stanZlec.cicho = false;
  odswiezWidok();
  poOdswiezeniuZlec();
}

function planujOdswiezenieZlec() {
  clearTimeout(stanZlec.czasomierz);
  stanZlec.czasomierz = setTimeout(() => { if (naTrasieZlec() && serviceConnected()) odswiezCichoZlec(); }, OKRES_ODSWIEZANIA_ZLEC_MS);
}

/* Po każdym odczycie: przyrostowy odczyt przebiegu wybranego agenta i następny cykl. */
function poOdswiezeniuZlec() {
  const d = daneZlec();
  const agent = d ? agentSladuZlec(app.trasa, d) : null;
  if (agent) pobierzSladZlec(agent);
  planujOdswiezenieZlec();
}

async function odswiezZlec() {
  await zasobZlec.reload();
  poOdswiezeniuZlec();
}

async function pobierzSladZlec(id) {
  const agent = agentPoIdZlec(id);
  if (!agent || stanZlec.slad.trwa) return;
  const nowy = stanZlec.slad.agent !== id;
  if (nowy) stanZlec.slad = { agent: id, zdarzenia: [], przesuniecie: 0, blad: null, trwa: false };
  stanZlec.slad.trwa = true;
  const r = await zadanieJson(app.adres, "/api/orders/trace?id=" + encodeURIComponent(agent.konto + ":" + agent.sesja) + "&nr=" + agent.nr + (nowy || !stanZlec.slad.przesuniecie ? "" : "&since=" + stanZlec.slad.przesuniecie), { limit: 15000 });
  stanZlec.slad.trwa = false;
  if (stanZlec.slad.agent !== id) return;
  if (r.siec && r.dane && r.dane.ok === true) {
    stanZlec.slad.zdarzenia = stanZlec.slad.zdarzenia.concat(tablica(r.dane.zdarzenia)).slice(-200);
    Object.assign(stanZlec.slad, { przesuniecie: r.dane.przesuniecie, blad: null });
  } else {
    stanZlec.slad.blad = opisBleduZlec(r);
  }
  odswiezWidok();
}

/* Przebieg ma agent wskazany przyciskiem „Przebieg”, a bez wyboru: agent rozwiniętego wiersza (karta Agenci) albo pierwszy pracujący agent rozwiniętego zlecenia. */
function agentSladuZlec(t, d) {
  const wiersz = t && t.parametry ? t.parametry.row || null : null;
  if (stanZlec.agentWiersz !== wiersz) Object.assign(stanZlec, { agent: null, agentWiersz: wiersz });
  if (stanZlec.agent && agentPoIdZlec(stanZlec.agent)) return stanZlec.agent;
  if (!wiersz) return null;
  if (stanZlec.karta === "agenci") return agentPoIdZlec(wiersz) ? wiersz : null;
  const zespol = tablica(d.zlecenia).find((z) => z.id === wiersz);
  if (!zespol) return null;
  return tablica(zespol.agenci).find((id) => pracujacyZlec(agentPoIdZlec(id))) || tablica(zespol.agenci)[0] || null;
}

/* Działanie zbiorcze jednym oknem: `opis` = { verb, title, target, risk, reversible, facts, danger, konteksty, podsumowanie (liczba → tekst), poSukcesie }.
   Pierwszy błąd zatrzymuje serię; ponowienie kontynuuje od nieudanej czynności. */
async function potwierdzSerieZlec(opis) {
  const blokada = powodBlokadyNapraw(opis.konteksty[0].serwer);
  if (blokada) { powiadom(blokada, "info"); return false; }
  let wykonane = 0;
  const potwierdzono = await confirmAction({
    verb: opis.verb, title: opis.title, target: opis.target, risk: opis.risk, reversible: opis.reversible, facts: opis.facts, danger: opis.danger,
    onConfirm: async () => {
      while (wykonane < opis.konteksty.length) {
        const k = opis.konteksty[wykonane];
        const przygotowana = await przygotujCzynnosc(k);
        if (!przygotowana.ok) throw new Error(przygotowana.blad.tekst);
        if (przygotowana.dane.wymaga_hasla === true) throw new Error("Ta czynność wymaga hasła, więc nie da się jej wykonać zbiorczo.");
        await wykonajPrzygotowana(k, przygotowana);
        wykonane += 1;
      }
    },
  });
  if (wykonane > 0) {
    app.dziennik.pobrano = 0;
    powiadom(opis.podsumowanie ? opis.podsumowanie(wykonane) : "Wykonano czynności: " + wykonane + ".", wykonane === opis.konteksty.length ? "ok" : "info");
    if (typeof opis.poSukcesie === "function") opis.poSukcesie();
    cyklTeraz();
  }
  return potwierdzono;
}

export function pobierzZlecenia(t) {
  if (!t || t.widok !== "zlecenia" || !serviceConnected()) return;
  if (!pobieranieZlecTrwa() && (!zasobZlec.fetchedAt || Date.now() - zasobZlec.fetchedAt > 20000) && zasobZlec.state !== "error") odswiezZlec();
  else if (!stanZlec.czasomierz) planujOdswiezenieZlec();
  const d = daneZlec();
  const agent = d ? agentSladuZlec(t, d) : null;
  if (agent && stanZlec.slad.agent !== agent) pobierzSladZlec(agent);
}

function oczekiwanyAgentZlec() {
  const d = daneZlec();
  return d ? agentSladuZlec(app.trasa, d) : null;
}

/* ---------- potwierdzenia ---------- */
function poSukcesieZlec(odp) {
  const polecenia = odp && odp.szczegoly && odp.szczegoly.polecenia;
  stanZlec.polecenia = Array.isArray(polecenia) ? polecenia : null;
  if (odp && odp.szczegoly && odp.szczegoly.kolejka) {
    dropForm(KLUCZ_FORMULARZA_ZLEC);
    zmienParametryAdresu({ karta: null });
  }
  odswiezZlec();
}

function kontekstZlec(akcja, cel, opisy) {
  return Object.assign({ serwer: daneZlec().serwer, akcja, cel, kicker: "Centrum zleceń", ostrzezenia: [], poSukcesie: poSukcesieZlec }, opisy);
}

function kontekstRuchuZlec(akcja, zespol, opisy) {
  const pracujacy = tablica(zespol.agenci).map(agentPoIdZlec).filter(pracujacyZlec);
  return kontekstZlec(akcja, { id: zespol.id }, Object.assign({
    fakty: [["Zlecenie", zespol.tytul], ["Pracujących agentów", pracujacy.map((a) => a.nr + " " + a.typ).join(", ") || "brak"], ["Koszt dotychczas", usdZlec(zespol.koszt_usd)]],
  }, opisy));
}

function kontekstWstrzymaniaZlec(zespol) {
  return kontekstRuchuZlec("pause-order", zespol, {
    tytul: "Wstrzymać pracę?", przycisk: "Wstrzymaj", tytulSukcesu: "Praca wstrzymana", tytulBledu: "Nie wstrzymano pracy",
    coSieStanie: ["Kolejka zespołu zawiesza agentów tego zlecenia. Gdy nie ma jeszcze wstrzymywania, akcja zgłosi błąd i niczego nie zmieni."],
    ryzyko: { poziom: "niskie", powod: "agenci czekają na wznowienie, praca nie jest tracona." }, cofniecie: "Tak: przycisk „Wznów” przywraca pracę.", odwracalne: "yes",
  });
}

function kontekstWznowieniaZlec(zespol) {
  return kontekstRuchuZlec("resume-order", zespol, {
    tytul: "Wznowić pracę?", przycisk: "Wznów", tytulSukcesu: "Praca wznowiona", tytulBledu: "Nie wznowiono pracy",
    coSieStanie: ["Kolejka zespołu przywraca pracę wstrzymanych agentów tego zlecenia."], ryzyko: { poziom: "niskie", powod: "wznowienie przywraca pracę, która została wstrzymana." }, cofniecie: "Tak: wstrzymanie ponownie zatrzymuje pracę.", odwracalne: "yes",
  });
}

function kontekstZatrzymaniaZlec(zespol) {
  return kontekstRuchuZlec("stop-order", zespol, {
    tytul: "Zatrzymać pracę?", przycisk: "Zatrzymaj", tytulSukcesu: "Praca zatrzymana", tytulBledu: "Nie zatrzymano pracy",
    coSieStanie: ["Agenci tego zlecenia dostają sygnał zatrzymania (do 20 s). Częściowa praca zostaje w ich katalogach roboczych."],
    ryzyko: { poziom: "srednie", powod: "przerwana praca może być niepełna." }, cofniecie: "Częściowo: zatrzymanego agenta wznawia wiadomość albo nowe zlecenie.", odwracalne: "partly",
  });
}

function kontekstPrzejeciaZlec(zespol) {
  return kontekstRuchuZlec("takeover-order", zespol, {
    tytul: "Przejąć pracę do sesji?", przycisk: "Przejmij", tytulSukcesu: "Agenci zatrzymani", tytulBledu: "Nie przejęto pracy",
    coSieStanie: ["Agenci zostaną zatrzymani, a panel pokaże polecenie przejęcia sesji. Panel nie uruchamia go sam: wklej je w terminalu."],
    ryzyko: { poziom: "srednie", powod: "przejęcie przerywa pracę agentów, by człowiek mógł ją kontynuować." }, cofniecie: "Częściowo: zatrzymanego agenta wznawia wiadomość.", odwracalne: "partly",
  });
}

function kontekstZatrzymaniaAgentaZlec(agent) {
  return kontekstZlec("stop-order", { agent: agent.id }, {
    tytul: "Zatrzymać agenta " + agent.nr + "?", przycisk: "Zatrzymaj", tytulSukcesu: "Agent zatrzymany", tytulBledu: "Nie zatrzymano agenta",
    fakty: [["Agent", agent.nr + " · " + agent.typ], ["Koszt dotychczas", usdZlec(agent.koszt_usd)]], coSieStanie: ["Agent dostaje sygnał zatrzymania (do 20 s). Częściowa praca zostaje w jego katalogu roboczym."],
    ryzyko: { poziom: "srednie", powod: "przerwana praca może być niepełna." }, cofniecie: "Częściowo: zatrzymanego agenta wznawia wiadomość.", odwracalne: "partly",
  });
}

function kontekstWiadomosciZlec(agent, tekst) {
  return kontekstZlec("message-agent", { agent: agent.id, text: tekst }, {
    tytul: "Wysłać wiadomość do agenta?", przycisk: "Wyślij", tytulSukcesu: "Wiadomość wysłana", tytulBledu: "Nie wysłano wiadomości",
    fakty: [["Agent", agent.nr + " · " + agent.typ + " · " + agent.stan_nazwa], ["Treść", tekst.length > 300 ? tekst.slice(0, 300) + "…" : tekst]],
    coSieStanie: ["Agent odbierze wiadomość przy najbliższym kroku; zakończony agent zostanie wznowiony (koszt rośnie)."],
    ryzyko: { poziom: "niskie", powod: "wiadomość zmienia kierunek pracy agenta, ale niczego nie usuwa." }, cofniecie: "Nie: wysłanej wiadomości nie da się cofnąć; kolejna wiadomość albo zatrzymanie koryguje kierunek.", odwracalne: "no",
    poSukcesie: () => { dropForm("zlecenie-wiadomosc|" + agent.id); odswiezZlec(); },
  });
}

function kontekstStopWszystkoZlec() {
  const pracujacy = tablica(daneZlec().agenci).filter(pracujacyZlec);
  return kontekstZlec("stop-all-agents", {}, {
    tytul: "Zatrzymać wszystkich agentów?", przycisk: "Zatrzymaj wszystko", tytulSukcesu: "Agenci zatrzymani", tytulBledu: "Nie zatrzymano agentów", danger: true,
    fakty: [["Agenci", pracujacy.map((a) => a.nr + " " + a.typ).join(", ") || "brak"], ["Koszt dotychczas", usdZlec(pracujacy.reduce((s, a) => s + a.koszt_usd, 0))], ["Czas zatrzymania", "do 20 s"]],
    ostrzezenia: ["To wyłącznik awaryjny: wynik pracy w toku może być niepełny."],
    coSieStanie: ["Wszyscy pracujący agenci na wszystkich kontach dostają sygnał zatrzymania równocześnie. Częściowa praca zostaje w ich katalogach roboczych."],
    ryzyko: { poziom: "wysokie", powod: "przerywa pracę wszystkich zespołów jednocześnie." }, cofniecie: "Częściowo: zatrzymanego agenta wznawia wiadomość albo nowe zlecenie.", odwracalne: "partly",
  });
}

function celNowegoZlecenia(wartosci) {
  const cel = { goal: String(wartosci.cel).trim(), roles: TYPY_ZLEC.map(([id]) => id).filter((id) => wartosci["rola_" + id]), budget_usd: Number(wartosci.budzet), effort: wartosci.effort, worktree: !!wartosci.worktree };
  for (const [pole, klucz] of [["max_minutes", "minuty"], ["max_turns", "tury"], ["no_progress_turns", "brakPostepu"]]) if (wartosci[klucz] !== null && wartosci[klucz] !== undefined && String(wartosci[klucz]).trim() !== "") cel[pole] = Number(wartosci[klucz]);
  const zakres = String(wartosci.zakres || "").split("\n").map((s) => s.trim()).filter(Boolean);
  if (zakres.length) cel.write_scope = zakres;
  return cel;
}

function kontekstNowegoZlecenia(cel) {
  return kontekstZlec("run-order", cel, {
    tytul: "Zapisać zlecenie w kolejce zespołu?", przycisk: "Zapisz zlecenie", tytulSukcesu: "Zlecenie zapisane", tytulBledu: "Nie zapisano zlecenia",
    fakty: [["Cel", cel.goal.length > 160 ? cel.goal.slice(0, 160) + "…" : cel.goal], ["Role", cel.roles.join(", ")], ["Budżet", usdZlec(cel.budget_usd)], ["Zakres zapisu", tablica(cel.write_scope).join(", ") || "bez zakresu"]],
    coSieStanie: ["Panel nie uruchamia podagenta sam: uruchomienie wymaga sesji zlecającej. Zlecenie trafia do kolejki zespołu, która podejmie je w sesji i sprawdza budżet oraz liczbę tur."],
    ryzyko: { poziom: "srednie", powod: "zlecenie zużywa budżet konta modelu do wskazanego limitu." }, cofniecie: "Częściowo: po podjęciu zlecenia zatrzymuje je „Zatrzymaj”.", odwracalne: "partly",
  });
}

/* ---------- ruchy zespołu i agentów: dostępność, powód blokady, działania w panelu i w wierszu ---------- */
function opisRuchuZlec(rodzaj, z, d) {
  const agenci = tablica(z.agenci).map(agentPoIdZlec).filter(Boolean);
  const pracuje = agenci.some(pracujacyZlec);
  const wstrzymane = agenci.some((a) => a.stan === "wstrzymany");
  const dost = !!d.silnik;
  const brak = dost ? "Nikt w tym zleceniu nie pracuje." : BRAK_KOLEJKI_ZLEC;
  return {
    wstrzymaj: { id: "pause", label: "Wstrzymaj", dostepna: dost && pracuje, powod: brak, kontekst: () => kontekstWstrzymaniaZlec(z) },
    wznow: { id: "resume", label: "Wznów", dostepna: dost && wstrzymane, powod: dost ? "Nikt w tym zleceniu nie jest wstrzymany." : BRAK_KOLEJKI_ZLEC, kontekst: () => kontekstWznowieniaZlec(z) },
    przejmij: { id: "takeover", label: "Przejmij", dostepna: dost, powod: BRAK_KOLEJKI_ZLEC, kontekst: () => kontekstPrzejeciaZlec(z) },
    zatrzymaj: { id: "stop", label: "Zatrzymaj", dostepna: dost && pracuje, powod: brak, kontekst: () => kontekstZatrzymaniaZlec(z), danger: true },
  }[rodzaj];
}

function dzialanieRuchu(ruch) {
  return { id: ruch.id, label: ruch.label, danger: ruch.danger === true, disabled: !ruch.dostepna, reason: ruch.powod, onclick: () => { if (ruch.dostepna) potwierdzAkcje(ruch.kontekst()); else powiadom(ruch.powod, "info"); } };
}

function pozycjeRuchow(z, d) {
  return ["wstrzymaj", "wznow", "przejmij", "zatrzymaj"].map((rodzaj) => dzialanieRuchu(opisRuchuZlec(rodzaj, z, d)));
}

/* Działanie zbiorcze: jedno okno dla wszystkich zaznaczonych zleceń, w których ten ruch jest możliwy; reszta jest pomijana z informacją. */
function przyciskZbiorczyZlec(rodzaj, tekst, wybrane, d) {
  return h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "bulk-" + rodzaj, onclick: () => {
    const ruchy = wybrane.map((z) => ({ z, ruch: opisRuchuZlec(rodzaj, z, d) })).filter((x) => x.ruch.dostepna);
    if (!ruchy.length) { powiadom("W zaznaczonych zleceniach ten ruch nie jest możliwy.", "info"); return; }
    const pierwszy = ruchy[0].ruch.kontekst();
    potwierdzSerieZlec({
      verb: pierwszy.przycisk, title: pierwszy.przycisk + " (" + ruchy.length + ")?", target: ruchy.map((x) => x.z.tytul).join(", "), danger: ruchy[0].ruch.danger === true,
      risk: { level: pierwszy.ryzyko.poziom, reason: pierwszy.ryzyko.powod }, reversible: { value: pierwszy.odwracalne, note: pierwszy.cofniecie },
      facts: [["Zlecenia", ilosc(ruchy.length, "zlecenie", "zlecenia", "zleceń") + (ruchy.length < wybrane.length ? " z " + wybrane.length + " zaznaczonych" : "")]],
      konteksty: ruchy.map((x) => x.ruch.kontekst()), podsumowanie: (n) => pierwszy.tytulSukcesu + ": " + ilosc(n, "zlecenie", "zlecenia", "zleceń") + ".",
    });
  } }, tekst);
}

/* ---------- widok: wspólne elementy ---------- */
function plakietkaZespoluZlec(z) {
  return plakietka(POZIOMY_ZLECEN[z.stan] || "neutralna", z.stan_nazwa, null);
}

function plakietkaAgentaZlec(a) {
  return plakietka(POZIOMY_AGENTOW[a.stan] || "neutralna", a.stan_nazwa, a.blad || null);
}

function statystykiZlec(d) {
  const s = d.statystyki;
  return [
    { etykieta: "Aktywne", wartosc: s.aktywne }, { etykieta: "Wstrzymane", wartosc: s.wstrzymane }, { etykieta: "Czeka na decyzję", wartosc: s.czeka_na_decyzje, adres: adresZlecen("decyzje") },
    { etykieta: "Agenci pracujący", wartosc: s.agenci_pracujacy, adres: adresZlecen("agenci") }, { etykieta: "Koszt dziś", wartosc: usdZlec(s.koszt_dzis_usd), adres: adresKosztow("zuzycie") },
  ];
}

/* Karty centrum zleceń rysuje szkielet strony; bieżąca karta jest w adresie (`?karta=agenci`), więc „wstecz” przeglądarki i link działają. Karta „nowe” (formularz) nie ma zakładki:
   wchodzi się do niej akcją główną „Nowe zlecenie”. */
function kartyZlec(d) {
  const liczniki = { zlecenia: tablica(d.zlecenia).length, agenci: tablica(d.agenci).length, decyzje: tablica(d.sprawy).filter((s) => s.otwarta).length };
  return {
    label: "Karty centrum zleceń", active: stanZlec.karta,
    items: KARTY_ZLEC.filter(([id]) => id !== "nowe").map(([id, etykieta]) => ({ id, label: etykieta, address: adresZlecen(id), count: liczniki[id] })),
  };
}

/* Akcje szkieletu: główna „Nowe zlecenie”, a wyłącznik awaryjny („Zatrzymaj wszystko”) tylko w menu „Więcej”, czerwony i przez okno potwierdzenia. */
function akcjeZlec(d) {
  return {
    main: stanZlec.karta === "nowe" ? null : { id: "new-order", label: "Nowe zlecenie", href: adresZlecen("nowe"), opis: "Otwiera formularz nowego zlecenia dla zespołu agentów." },
    more: [{ id: "stop-all", label: "Zatrzymaj wszystko", danger: true, disabled: !(d.silnik && d.statystyki.agenci_pracujacy > 0), reason: d.silnik ? "Żaden agent nie pracuje." : BRAK_KOLEJKI_ZLEC,
      hint: "Wyłącznik awaryjny: zatrzymuje wszystkich pracujących agentów.", opis: "Zatrzymuje wszystkich pracujących agentów (do 20 s). Częściowa praca zostaje w ich katalogach.", onclick: () => potwierdzAkcje(kontekstStopWszystkoZlec()) }],
  };
}

function opcjeStanow(lista, nazwa) {
  const stany = new Map();
  for (const x of lista) if (!stany.has(x.stan)) stany.set(x.stan, x[nazwa]);
  return Array.from(stany, ([value, label]) => ({ value, label }));
}

/* ---------- karta Zlecenia ---------- */
function postepZespoluZlec(z) {
  if (!z.budzet_usd) return h("span", { klasa: "przyciszone" }, "bez budżetu");
  return miernik({ wartosc: z.koszt_usd / z.budzet_usd * 100, maks: 100, poziom: poziomBudzetuZlec(z.koszt_usd, z.budzet_usd), etykieta: "Zużycie budżetu zlecenia", progi: [80] });
}

function wierszWarunkuZlec(etykieta, wartosc, maks, tekst, poziom) {
  return { id: "warunek-" + etykieta, label: etykieta, value: h("span", { klasa: "config-orders-warunek" }, miernik({ wartosc: maks > 0 ? wartosc / maks * 100 : 0, maks: 100, poziom: poziom || "neutralne", etykieta, progi: [80] }), h("span", { klasa: "config-orders-mono" }, tekst)) };
}

function faktyZespoluZlec(z) {
  const agenci = tablica(z.agenci).map(agentPoIdZlec).filter(Boolean);
  const maxTur = agenci.reduce((s, a) => s + (a.max_tur || 0), 0);
  const fakty = [
    { id: "stan", label: "Stan", value: z.stan_nazwa, state: { level: POZIOMY_ZLECEN[z.stan] || "neutralna", text: z.stan_nazwa } },
    { id: "zespol", label: "Zespół", value: String(z.sesja).slice(0, 8) + " · " + z.konto, mono: true },
    { id: "trwa", label: "Trwa", value: trwanieZlec(z.czas_s) },
    { id: "zlecajacy", label: "Zlecił", value: z.zlecajacy || null },
    z.budzet_usd ? wierszWarunkuZlec("Budżet", z.koszt_usd, z.budzet_usd, usdZlec(z.koszt_usd) + " / " + usdZlec(z.budzet_usd), poziomBudzetuZlec(z.koszt_usd, z.budzet_usd)) : null,
    z.limit_minut && Number.isFinite(z.czas_s) ? wierszWarunkuZlec("Czas", z.czas_s / 60, z.limit_minut, Math.floor(z.czas_s / 60) + " / " + z.limit_minut + " min", "neutralne") : null,
    maxTur ? wierszWarunkuZlec("Tury", z.tury, maxTur, z.tury + " / " + maxTur, "neutralne") : null,
    z.warunki && z.warunki.brak_postepu_tur ? { id: "brak-postepu", label: "Brak postępu", value: "po " + z.warunki.brak_postepu_tur + " turach" } : null,
  ].filter(Boolean);
  return fakty;
}

function roleZespoluZlec(z) {
  const role = tablica(z.role);
  return factList({ key: "role-" + z.id, label: "Role zespołu", items: role.length ? role.map((r, i) => {
    const a = r.agent ? agentPoIdZlec(r.agent) : null;
    return { id: "rola-" + (r.agent || i), label: (a ? "#" + a.nr + " " : "") + (r.rola || (a && a.typ) || "rola"), hint: a ? (a.ostatni_krok || a.blad || null) : null,
      value: a ? h("span", { klasa: "config-orders-rola" }, plakietkaAgentaZlec(a), h("span", { klasa: "config-orders-male" }, a.model.replace("claude-", "") + " · " + a.tur + " tur · " + usdZlec(a.koszt_usd)),
        h("button", { type: "button", klasa: "button button-maly button-obrys", "data-akcja": "role-trace", opis: "Pokazuje przebieg tego agenta poniżej.",
          onclick: () => { stanZlec.agent = a.id; pobierzSladZlec(a.id); odswiezWidok(); } }, "Przebieg")) : (r.stan || "—") };
  }) : [{ id: "brak-rol", label: "Role", value: null, hint: "Zespół nie ma jeszcze agentów." }] });
}

function tabelaZlecen(d, wszystkie) {
  return filterList({
    key: "zlecenia-lista", items: wszystkie, label: "Filtry zleceń", step: 15, emptyText: "Brak zleceń ani agentów w tle na tym serwerze.", text: (z) => [z.tytul, z.konto, String(z.sesja), z.stan_nazwa].join(" "),
    dimensions: [{ id: "stan", label: "Stan", value: (z) => z.stan, options: opcjeStanow(wszystkie, "stan_nazwa") }],
    render: (widoczne) => dataTable({
      key: "zlecenia-tabela", label: "Zlecenia zespołów", rows: widoczne, select: true, rowLabel: (z) => z.tytul, emptyText: "Brak zleceń ani agentów w tle na tym serwerze.",
      columns: [
        { id: "tytul", label: "Zlecenie", priority: 1, main: true, sortable: true, value: (z) => z.tytul, render: (z) => [h("div", { klasa: "config-orders-nazwa" }, z.tytul), h("div", { klasa: "config-orders-male" }, (z.zrodlo === "work-orders" ? "eksport zespołu" : "agenci sesji") + " · " + z.konto + " · " + String(z.sesja).slice(0, 8))] },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (z) => z.stan_nazwa, render: plakietkaZespoluZlec },
        { id: "agenci", label: "Agenci", priority: 2, sortable: true, numeric: true, value: (z) => z.pracujacych, render: (z) => z.pracujacych + " / " + tablica(z.agenci).length },
        { id: "postep", label: "Postęp", priority: 3, value: (z) => (z.budzet_usd ? z.koszt_usd / z.budzet_usd : 0), render: postepZespoluZlec },
        { id: "koszt", label: "Koszt / budżet", priority: 2, sortable: true, numeric: true, value: (z) => z.koszt_usd, render: (z) => usdZlec(z.koszt_usd) + (z.budzet_usd ? " / " + usdZlec(z.budzet_usd) : "") },
      ],
      actions: (z) => ({ main: { label: "Szczegóły", icon: "szewron", rowClick: true, attrs: { "data-panel-opener": z.id }, onclick: () => openDetailPanel(z.id) }, more: pozycjeRuchow(z, d) }),
      bulk: (wybrane) => [przyciskZbiorczyZlec("wstrzymaj", "Wstrzymaj zaznaczone", wybrane, d), przyciskZbiorczyZlec("wznow", "Wznów zaznaczone", wybrane, d), przyciskZbiorczyZlec("zatrzymaj", "Zatrzymaj zaznaczone", wybrane, d)],
      expand: { what: "role i przebieg zlecenia", height: 160, load: (z) => Promise.resolve(z.id), render: (z) => {
        const aktualne = tablica(daneZlec() && daneZlec().zlecenia).find((x) => x.id === z.id) || z;
        return [roleZespoluZlec(aktualne), sekcjaPrzebieguZlec()];
      } },
    }),
  });
}

function panelZespoluZlec(d) {
  return detailPanel({
    key: "zlecenia", items: tablica(d.zlecenia), getId: (z) => z.id,
    render: (z) => ({
      title: z.tytul, kicker: "Zlecenie", actions: pozycjeRuchow(z, d),
      facts: faktyZespoluZlec(z).concat(stanZlec.polecenia ? [{ id: "polecenie", label: "Polecenie przejęcia", value: stanZlec.polecenia.join("  ·  "), mono: true, copy: true, hint: "Wklej w terminalu; panel go nie uruchamia." }] : []),
      related: [{ label: "Koszty zespołu", href: adresKosztow("zuzycie") }],
    }),
  });
}

function sekcjaKolejkiZlec(d) {
  const kolejka = tablica(d.kolejka);
  if (!kolejka.length) return null;
  return section({ key: "zlecenia-kolejka", title: TEAM_LABELS.inQueue, level: "h3" },
    h("ul", { klasa: "config-orders-warunki", klucz: "zlec|kolejka" }, kolejka.map((k) => h("li", { klucz: "kolejka|" + k.id }, h("span", null, k.cel), plakietka("info", "Czeka na kolejkę zespołu", null)))));
}

function sekcjaPrzebieguZlec() {
  // Przebieg innego agenta niż oczekiwany (zmiana rozwiniętego wiersza) nie jest pokazywany, dopóki nie przyjdzie odczyt nowego.
  const sl = stanZlec.slad.agent === oczekiwanyAgentZlec() ? stanZlec.slad : { agent: null, zdarzenia: [], blad: null };
  const agent = sl.agent ? agentPoIdZlec(sl.agent) : null;
  return section({ key: "przebieg", title: "Przebieg", level: "h3", subtitle: agent ? "Agent " + agent.nr + " · " + agent.typ + " · ostatnie " + sl.zdarzenia.length + " zdarzeń, sekrety zredagowane." : "Wybierz zlecenie z agentem." },
    sl.blad ? komunikat("uwaga", sl.blad, null) : null,
    sl.zdarzenia.length ? h("pre", { klasa: "config-orders-przebieg", tabindex: "0", "aria-label": "Ostatnie zdarzenia agenta", klucz: "przebieg|pre" }, sl.zdarzenia.map((z) => z.rodzaj.padEnd(10) + " " + z.tekst).join("\n"))
      : h("p", { klasa: "przyciszone", klucz: "przebieg|brak" }, agent ? "Agent nie zapisał jeszcze zdarzeń." : "Brak wybranego agenta."));
}

function trescZlecen(d) {
  const wszystkie = tablica(d.zlecenia);
  return [
    section({ key: "zlecenia-lista", title: "Zlecenia", subtitle: "Odświeżane co 5 s · stan z agent.json i eksportu zespołu" }, detailLayout(tabelaZlecen(d, wszystkie), panelZespoluZlec(d))),
    sekcjaKolejkiZlec(d),
  ];
}

/* ---------- karta Agenci ---------- */
function faktyAgentaZlec(a) {
  return [
    { id: "stan", label: "Stan", value: a.stan_nazwa, state: { level: POZIOMY_AGENTOW[a.stan] || "neutralna", text: a.stan_nazwa, hint: a.blad || null } },
    { id: "typ", label: "Typ", value: "#" + a.nr + " " + a.typ }, { id: "sesja", label: "Sesja", value: String(a.sesja).slice(0, 8), mono: true }, { id: "konto", label: "Konto", value: a.konto },
    { id: "konto-modelu", label: "Konto modelu", value: a.konto_modelu || null }, { id: "model", label: "Model", value: a.model ? a.model.replace("claude-", "") : null, mono: true },
    { id: "tury", label: "Tury", value: a.tur + (a.max_tur ? " / " + a.max_tur : "") }, { id: "koszt", label: "Koszt", value: usdZlec(a.koszt_usd) }, { id: "krok", label: "Ostatni krok", value: a.ostatni_krok || a.blad || null },
  ];
}

function dzialaniaAgentaZlec(a, d) {
  return [
    { id: "agent-message", label: "Wiadomość…", onclick: () => { zmienParametryAdresu({ panel: null, row: a.id }); odswiezWidok(); } },
    { id: "agent-stop", label: "Zatrzymaj agenta", danger: true, onclick: () => { if (d.silnik && pracujacyZlec(a)) potwierdzAkcje(kontekstZatrzymaniaAgentaZlec(a)); else powiadom(d.silnik ? "Ten agent nie pracuje." : BRAK_KOLEJKI_ZLEC, "info"); } },
  ];
}

function formularzWiadomosciZlec(agent, d) {
  const klucz = "zlecenie-wiadomosc|" + agent.id;
  const sekcje = [{ id: "tresc", title: "Treść wiadomości", fields: [{ id: "tekst", type: "textarea", label: "Wiadomość", required: true, maxLength: 4000, rows: 4, hint: "Agent odbierze ją przy najbliższym kroku." }] }];
  const form = ensureForm(klucz, sekcje, { tekst: "" });
  const tekst = String(form.values.tekst || "").trim();
  const dostepna = !!d.silnik && !!tekst;
  return section({ key: "wiadomosc-" + agent.id, title: "Wiadomość do agenta " + agent.nr + " (" + agent.typ + ")", level: "h3", subtitle: agent.opis || null, actions: plakietkaAgentaZlec(agent) },
    formView(form, { label: "Wiadomość do agenta " + agent.nr }),
    h("div", { klasa: "config-orders-rzad", klucz: "wiadomosc|przyciski|" + agent.id },
      h("button", { type: "button", klasa: "button", "data-akcja": "send-message", "aria-disabled": dostepna ? null : "true", opis: d.silnik ? "Wysyła wiadomość do agenta po potwierdzeniu; zakończony agent zostanie wznowiony." : BRAK_KOLEJKI_ZLEC,
        onclick: () => { if (dostepna) potwierdzAkcje(kontekstWiadomosciZlec(agent, tekst)); else powiadom(d.silnik ? "Wpisz treść wiadomości." : BRAK_KOLEJKI_ZLEC, "info"); } }, "Wyślij…")));
}

function tabelaAgentowZlec(d) {
  const wszystkie = tablica(d.agenci).slice(0, 200);
  return filterList({
    key: "agenci-lista", items: wszystkie, label: "Filtry agentów", step: 20, emptyText: "Brak agentów w tle.", text: (a) => [a.typ, a.konto, a.konto_modelu, String(a.sesja), a.stan_nazwa, "#" + a.nr].join(" "),
    dimensions: [
      { id: "stan", label: "Stan", value: (a) => a.stan, options: opcjeStanow(wszystkie, "stan_nazwa") },
      { id: "konto", label: "Konto", value: (a) => a.konto, options: [...new Set(wszystkie.map((a) => a.konto))].sort().map((value) => ({ value, label: value })) },
    ],
    render: (widoczne) => dataTable({
      key: "agenci-tabela", label: "Agenci w tle", rows: widoczne, select: true, rowLabel: (a) => "Agent " + a.nr + " " + a.typ, emptyText: "Brak agentów w tle.",
      columns: [
        { id: "nr", label: "Agent", priority: 1, main: true, sortable: true, value: (a) => a.nr, render: (a) => "#" + a.nr + " " + a.typ },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (a) => a.stan_nazwa, render: plakietkaAgentaZlec },
        { id: "sesja", label: "Sesja", priority: 3, value: (a) => String(a.sesja), render: (a) => h("span", { klasa: "config-orders-mono" }, String(a.sesja).slice(0, 8)) },
        { id: "konto", label: "Konto", priority: 2, sortable: true, value: (a) => a.konto },
        { id: "konto-modelu", label: "Konto modelu", priority: 3, sortable: true, value: (a) => a.konto_modelu || "—" },
        { id: "koszt", label: "Koszt", priority: 2, sortable: true, numeric: true, value: (a) => a.koszt_usd, render: (a) => usdZlec(a.koszt_usd) },
      ],
      actions: (a) => ({ main: { label: "Szczegóły", icon: "szewron", rowClick: true, attrs: { "data-panel-opener": a.id }, onclick: () => openDetailPanel(a.id) }, more: dzialaniaAgentaZlec(a, d) }),
      bulk: (wybrani) => h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "bulk-stop-agents", onclick: () => {
        const kandydaci = wybrani.filter(pracujacyZlec);
        if (!d.silnik || !kandydaci.length) { powiadom(d.silnik ? "Żaden z zaznaczonych agentów nie pracuje." : BRAK_KOLEJKI_ZLEC, "info"); return; }
        potwierdzSerieZlec({
          verb: "Zatrzymaj", title: "Zatrzymać agentów (" + kandydaci.length + ")?", target: kandydaci.map((a) => "#" + a.nr + " " + a.typ).join(", "), danger: true,
          risk: { level: "srednie", reason: "przerwana praca może być niepełna." }, reversible: { value: "partly", note: "Zatrzymanego agenta wznawia wiadomość." },
          facts: [["Agenci", ilosc(kandydaci.length, "agent", "agenci", "agentów")], ["Czas zatrzymania", "do 20 s"]],
          konteksty: kandydaci.map(kontekstZatrzymaniaAgentaZlec), podsumowanie: (n) => "Agenci zatrzymani: " + n + ".",
        });
      } }, "Zatrzymaj zaznaczonych"),
      expand: { what: "wiadomość i przebieg agenta", height: 160, load: (a) => Promise.resolve(a.id), render: (a) => {
        const aktualny = agentPoIdZlec(a.id) || a;
        return [formularzWiadomosciZlec(aktualny, d), sekcjaPrzebieguZlec()];
      } },
    }),
  });
}

function panelAgentaZlec(d) {
  return detailPanel({
    key: "agenci", items: tablica(d.agenci), getId: (a) => a.id,
    render: (a) => ({ title: "Agent #" + a.nr + " " + a.typ, kicker: "Agent w tle", actions: dzialaniaAgentaZlec(a, d), facts: faktyAgentaZlec(a), related: [{ label: "Zlecenia", href: adresZlecen("zlecenia") }] }),
  });
}

function trescAgentow(d) {
  return section({ key: "agenci-lista", title: "Agenci", subtitle: "agent.json · 3 konta · " + ilosc(tablica(d.agenci).length, "agent", "agentów", "agentów") }, detailLayout(tabelaAgentowZlec(d), panelAgentaZlec(d)));
}

/* ---------- karta Decyzje ---------- */
function trescDecyzji(d) {
  const sprawy = tablica(d.sprawy).map((s) => Object.assign({}, s, { id: s.plik + ":" + s.id }));
  const otwarte = sprawy.filter((s) => s.otwarta).length;
  return section({ key: "decyzje", title: "Do rozstrzygnięcia", subtitle: "Sprawy z /nadzor-decyzje. Wersja 1: panel je pokazuje i powiadamia; rozstrzygnięcie wpisuje Danaco Official w oknie sesji.", actions: plakietka(otwarte ? "uwaga" : "ok", otwarte ? ilosc(otwarte, "oczekuje", "oczekują", "oczekuje") : "Nic nie czeka", null) },
    filterList({
      key: "decyzje-lista", items: sprawy, label: "Filtry spraw", step: 15, emptyText: "Brak spraw do rozstrzygnięcia.", text: (s) => [s.tytul, s.tresc, s.agent, s.rodzaj].join(" "),
      dimensions: [{ id: "stan", label: "Stan", value: (s) => (s.otwarta ? "czeka" : "zamknieta"), options: [{ value: "czeka", label: "Czeka" }, { value: "zamknieta", label: "Zamknięte" }] }],
      render: (widoczne) => dataTable({
        key: "decyzje-tabela", label: "Sprawy do rozstrzygnięcia", rows: widoczne, rowLabel: (s) => s.tytul, emptyText: "Brak spraw do rozstrzygnięcia.",
        columns: [
          { id: "tytul", label: "Sprawa", priority: 1, main: true, sortable: true, value: (s) => s.tytul },
          { id: "stan", label: "Stan", priority: 1, sortable: true, value: (s) => (s.otwarta ? "Czeka" : s.stan), render: (s) => plakietka(s.otwarta ? "uwaga" : "neutralna", s.otwarta ? "Czeka" : s.stan, null) },
          { id: "rodzaj", label: "Rodzaj", priority: 3, value: (s) => s.rodzaj || "—" },
          { id: "utworzono", label: "Utworzono", priority: 2, value: (s) => (s.utworzono ? String(s.utworzono) : "—") },
        ],
        expand: { what: "sprawę", height: 120, load: (s) => Promise.resolve(s), render: (s) => [
          factList({ key: "sprawa-" + s.id, label: "Szczegóły sprawy", items: [{ id: "tresc", label: "Treść", value: s.tresc || null }, { id: "sesja", label: "Sesja", value: s.sesja ? String(s.sesja).slice(0, 8) : null, mono: true }, { id: "agent", label: "Agent", value: s.agent || null }] }),
          h("div", { klasa: "config-orders-rzad" }, h("button", { type: "button", klasa: "button button-maly button-obrys", "data-akcja": "show-in-session", opis: "Pokazuje, gdzie i jak rozstrzygnąć tę sprawę (w oknie sesji).",
            onclick: () => { stanZlec.pokazSprawe = stanZlec.pokazSprawe === s.id ? null : s.id; odswiezWidok(); } }, "Pokaż w sesji")),
          stanZlec.pokazSprawe === s.id ? komunikat("info", "W oknie sesji" + (s.sesja ? " " + String(s.sesja).slice(0, 8) : "") + " wpisz /nadzor-decyzje, a potem /nadzor-akceptuj albo /nadzor-odrzuc. Odpowiedź z panelu będzie w wersji 2.", null) : null,
        ] },
      }),
    }));
}

/* ---------- karta Nowe zlecenie ---------- */
function sekcjeNowegoZlecenia(d) {
  const bezRoli = (wartosci) => (TYPY_ZLEC.some(([id]) => wartosci["rola_" + id]) ? null : "Wybierz co najmniej jedną rolę.");
  const zaDuzoRol = (wartosci) => (TYPY_ZLEC.filter(([id]) => wartosci["rola_" + id]).length > d.limit_agentow ? "Najwyżej " + d.limit_agentow + " ról naraz." : null);
  return [
    { id: "cel", title: "Cel zlecenia", fields: [
      { id: "cel", type: "textarea", label: "Cel", required: true, maxLength: 2000, rows: 4, hint: "Pełny zakres, zakazy i oczekiwany wynik (agent nie widzi rozmowy).", validate: (v) => (String(v).trim().length < 3 ? "Cel ma mieć co najmniej 3 znaki." : null) },
    ] },
    { id: "limity", title: "Limity", fields: [
      { id: "budzet", type: "number", label: "Budżet (USD)", required: true, min: 0.1, max: 500 }, { id: "minuty", type: "number", label: "Czas (min)", required: true, min: 5, max: 1440 },
      { id: "tury", type: "number", label: "Tury (łącznie)", min: 1, max: 1000, hint: "Puste = domyślne." }, { id: "brakPostepu", type: "number", label: "Brak postępu (tury)", required: true, min: 1, max: 50 },
      { id: "effort", type: "select", label: "Effort", options: ["low", "medium", "high"].map((w) => ({ value: w, label: w })) },
    ] },
    { id: "role", title: "Role (do " + d.limit_agentow + ")", description: "Zespół dostanie po jednym agencie na wybraną rolę.",
      fields: TYPY_ZLEC.map(([id, etykieta], i) => ({ id: "rola_" + id, type: "switch", label: etykieta, validate: i === 0 ? (v, wartosci) => bezRoli(wartosci) || zaDuzoRol(wartosci) : null })) },
    { id: "zakres", title: "Zakres zapisu", fields: [
      { id: "zakres", type: "textarea", label: "Zakres zapisu (jedna bezwzględna ścieżka w wierszu)", rows: 3, mono: true, hint: "Rozłączne zakresy zapisu agentów; puste = bez zakresu." },
      { id: "worktree", type: "switch", label: "Praca w osobnym worktree" },
    ] },
  ];
}

function trescNowegoZlec(d) {
  const wartosci = Object.assign({}, POLA_NOWEGO_ZLECENIA);
  for (const [id] of TYPY_ZLEC) wartosci["rola_" + id] = id === "wykonawca";
  const form = ensureForm(KLUCZ_FORMULARZA_ZLEC, sekcjeNowegoZlecenia(d), wartosci);
  const opcje = {
    confirmTitle: "Zapisać zlecenie w kolejce zespołu?", target: "Nowe zlecenie", successMessage: "Zlecenie zapisane.",
    risk: { level: "srednie", reason: "Zlecenie zużywa budżet konta modelu do wskazanego limitu." }, reversible: { value: "partly", note: "Po podjęciu zlecenia zatrzymuje je „Zatrzymaj”." },
    onApply: async (_zmienione, f) => { await wykonajCzynnosc(kontekstNowegoZlecenia(celNowegoZlecenia(f.values))); },
  };
  return [
    !d.silnik ? komunikat("info", BRAK_KOLEJKI_ZLEC + " Zapis zlecenia jest wyłączony.", null) : null,
    section({ key: "nowe-zlecenie", title: "Nowe zlecenie", subtitle: "Panel zapisuje zlecenie w kolejce zespołu; podagenta uruchamia zespół w sesji zlecającej, a budżet i tury egzekwuje sam." },
      formView(form, { label: "Nowe zlecenie", onApply: () => applyForm(form, opcje) }), formActions(form, opcje)),
  ];
}

/* ---------- widok ---------- */
export function widokZlecen(t) {
  // Bieżąca karta pochodzi z adresu (`?karta=`); nieznana wartość daje kartę „Zlecenia”.
  const zadana = t && t.parametry ? t.parametry.karta : null;
  stanZlec.karta = KARTY_ZLEC.some(([id]) => id === zadana) ? zadana : "zlecenia";
  const naglowek = {
    tytul: "Centrum zleceń", kicker: topicLabelOfRoute("orders"), h1: "Centrum zleceń",
    lead: "Agenci w tle i zespoły: stan, koszt bieżący, wiadomości, zatrzymanie i sprawy czekające na Danaco Official.",
    refresh: odswiezZlec, freshness: Object.assign(resourceFreshness(zasobZlec), { source: "auto", connected: serviceConnected() }), tabs: false,
  };
  if (!serviceConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Centrum zleceń jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const d = daneZlec();
  if (!d) return Object.assign(naglowek, { tresc: [resourceView(zasobZlec, { key: "zlecenia", what: "zlecenia i agentów", emptyWhat: "zleceń", height: 240, onRetry: odswiezZlec })] });
  if (!d.dostepne) return Object.assign(naglowek, { tresc: [komunikat("info", d.powod || "Na tym serwerze nie ma stanu agentów w tle.", null)] });
  const s = d.statystyki;
  const tresc = stanZlec.karta === "agenci" ? trescAgentow(d) : (stanZlec.karta === "decyzje" ? trescDecyzji(d) : (stanZlec.karta === "nowe" ? trescNowegoZlec(d) : trescZlecen(d)));
  return Object.assign(naglowek, {
    tabs: kartyZlec(d), actions: akcjeZlec(d), statystyki: stanZlec.karta === "nowe" ? null : statystykiZlec(d),
    skrot: kartaSkrotu([["Serwer", d.serwer], ["Agenci", s.agenci_pracujacy + " pracuje z " + tablica(d.agenci).length], ["Koszt dziś", usdZlec(s.koszt_dzis_usd)], [TEAM_LABELS.queue, d.silnik ? "dostępna" : "brak na tym serwerze"], ["Odczyt", d.zmierzono ? czasZWiekiem(d.zmierzono) : null]], "Skrót"),
    tresc: [
      resourceView(zasobZlec, { key: "zlecenia", what: "zlecenia i agentów", height: 240, onRetry: odswiezZlec, render: () => [
        !d.silnik ? komunikat("info", BRAK_KOLEJKI_ZLEC.replace(/\.$/, "") + ": widok jest tylko do odczytu.", null) : null,
        h("div", { klasa: "config-orders-tresc", klucz: "zlec|tresc|" + stanZlec.karta }, tresc),
      ] }),
    ],
  });
}
