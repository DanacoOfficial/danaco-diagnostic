import { app } from "../../wspolne/stale.js";
import { godzina } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { adresAlarmu, adresGrupy, adresKontenera, adresMaszyny, adresProcesu, adresSesji, adresUslugi, idAlarmu } from "../../wspolne/trasy.js";
import { adresRodzica } from "../../wspolne/historia-przegladarki.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, widokZPakietuNaZadanie, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";
import { blok } from "../blok/blok.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { detailLayout } from "../detail-panel/detail-panel.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat } from "../komunikat/komunikat.js";
import { ETYKIETY_ALARMOW, alarmyPosortowane } from "../alarm/alarm.js";
import { uwagiOStanieSerwera } from "../../wspolne/serwery.js";
import { nadtytulStanu } from "../obszary/obszary-model.js";

/* ---------- Strony szczegółów i panel szczegółów: część wspólna (program główny) ----------
   Każdy rodzaj (proces, usługa, kontener, maszyna, sesja, alarm, grupa pamięci) ma jeden opis (`komponenty/szczegoly/szczegoly-widoki.js`, pakiet na żądanie „szczegoly”): fakty, akcje, sekcje
   i powiązania. Z tego samego opisu powstaje strona pod dotychczasowym adresem (`#/serwer/<serwer>/<obszar>/<id>`) i panel szczegółów obok listy (`?panel=`, klocek `detail-panel`)
   z odnośnikiem „Otwórz jako stronę”. Tu zostają pomoce wspólne z innymi widokami (fakty, sekcje, szkielet strony, „zniknął”), adresy i identyfikatory elementów oraz cienkie wejścia do pakietu.
   Listy (Usługi, Procesy, Kontenery, Maszyny, Zadania, Sesje, Alarmy) wołają `danePanelu(rodzaj, serwer, element)` w `render` klocka `detailPanel`; `idElementuPanelu(rodzaj, element)` daje
   identyfikator do `?panel=`. Do czasu załadowania pakietu panel pokazuje komunikat, a pakiet ładuje się przy pierwszym użyciu (wymaga połączenia z usługą diagnostyki). */
export function faktySzczegolow(wiersze) {
  const w = wiersze.filter((x) => x && x[1] !== null && x[1] !== undefined && x[1] !== "");
  return w.length ? factList({ key: "szczegoly|" + w[0][0], items: w.map(szczegolyFakt) }) : null;
}

export function szczegolyFakt(x) {
  return { id: x[0], label: x[0], value: x[1], tooltip: x[2] || null, mono: x[3] === "mono" };
}

function powiazane(linki) {
  const l = linki.filter(Boolean);
  if (!l.length) return null;
  return section({ key: "powiazane", title: "Powiązane" },
    h("nav", { klasa: "szczegoly-powiazane", "aria-label": "Powiązane strony" }, l.map((x) => h("a", { href: x.adres, klucz: "powiazane|" + x.adres }, x.tekst, ikona("strzalka")))));
}

/* Sekcja z treścią rodzaju (używają jej też listy i obszary: dziennik usługi, montowania kontenera, praca w maszynie, czynności alarmu); zostaje na `blok` (id `blok-<klucz>`),
   bo testy tych widoków odwołują się do `blok-*`; przejście na `section` razem z przebudową list (zgłoszenie do koordynatora). */
export function sekcjaSzczegolow(klucz, tytul, ...tresc) {
  return blok({ klucz, tytul, klasaTytulu: "k-tytul-karty" }, ...tresc);
}

export function zapamietajWidziany(t, obiekt) {
  app.ui.ostatnioWidziane.set(t.klucz, { obiekt, czas: app.stan && app.stan.wygenerowano });
  if (app.ui.ostatnioWidziane.size > 200) app.ui.ostatnioWidziane.delete(app.ui.ostatnioWidziane.keys().next().value);
}

export function zniknal(t, tekstListy) {
  const ostatni = app.ui.ostatnioWidziane.get(t.klucz);
  return { ostatni, uwaga: komunikat("info", "Tej pozycji już nie ma na serwerze — mogła się zakończyć po ostatnim odświeżeniu." + (ostatni ? " Poniżej ostatnio widziane dane, stan z " + (godzina(ostatni.czas) || "—") + "." : ""), linkStrzalka(tekstListy, adresRodzica(t))) };
}

/* Szkielet strony szczegółów: nagłówek (okruszki, „Wstecz” i ⟳ daje szkielet strony), „W skrócie” jako lista faktów (`o.fakty`; `o.skrot` to gotowa karta innych widoków),
   główna kolumna z akcją i sekcjami, kolumna „Powiązane”; `o.panel` (węzeł `detailPanel`) dostawia panel szczegółów obok treści. */
export function szkieletSzczegolow(t, o) {
  const fakty = o.fakty ? section({ key: "fakty", title: "W skrócie" }, h("div", { klasa: "szczegoly-fakty" }, factList({ key: "skrot|" + t.klucz, label: "W skrócie: " + o.h1, items: o.fakty.filter((x) => x && x[1] !== null && x[1] !== undefined && x[1] !== "").map(szczegolyFakt) }))) : null;
  const tresc = h("div", { klasa: "siatka-szczegolow", klucz: "siatka" },
    h("div", { klucz: "glowna" }, o.akcja || null, fakty, o.sekcje),
    h("div", { klucz: "boczna" }, powiazane(o.powiazane || [])));
  return {
    tytul: o.h1 + " · " + t.serwer, okruszek: o.okruszek || null, kicker: nadtytulStanu(t), h1: o.h1, h1Dlugi: o.h1Dlugi, lead: o.lead, plakietka: o.plakietka || null,
    skrot: o.skrot || null,
    tresc: [
      h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(o.ctx), o.uwaga || null),
      o.panel !== undefined ? detailLayout(tresc, o.panel) : tresc,
    ],
  };
}

export function alarmyElementu(nazwa, st, test) {
  return alarmyPosortowane(st).filter(test).map((a) => ({ tekst: "Alarm: " + (ETYKIETY_ALARMOW[a.poziom] || "alarm").toLowerCase(), adres: adresAlarmu(nazwa, a) }));
}

/* Identyfikator elementu w adresie strony szczegółów i w `?panel=` (ten sam co w adresie trasy `detail:*`); element maszyny to `{ strefa (obiekt strefy), maszyna }`. */
export function idElementuPanelu(rodzaj, element) {
  switch (rodzaj) {
    case "proces": case "sesja": return element.pid + "-" + element.start;
    case "usluga": return element.jednostka;
    case "kontener": return element.nazwa;
    case "maszyna": return element.strefa.strefa + "-" + element.maszyna.gniazdo;
    case "alarm": return idAlarmu(element);
    case "grupa": return element.rodzaj + ":" + element.nazwa;
    default: return String(element);
  }
}

/* Adres strony szczegółów elementu (cel „Otwórz jako stronę”). */
export function szczegolyAdres(rodzaj, serwer, element) {
  switch (rodzaj) {
    case "proces": return adresProcesu(serwer, element);
    case "usluga": return adresUslugi(serwer, element.jednostka);
    case "kontener": return adresKontenera(serwer, element.nazwa);
    case "maszyna": return adresMaszyny(serwer, element.strefa.strefa, element.maszyna.gniazdo);
    case "sesja": return adresSesji(serwer, element);
    case "alarm": return adresAlarmu(serwer, element);
    default: return adresGrupy(serwer, element);
  }
}

/* Dane panelu: { title, kicker, pageHref, actions, facts, related } dla elementu listy (proces, usługa, kontener, maszyna `{ strefa, maszyna }`, sesja, alarm, grupa pamięci).
   Do czasu załadowania pakietu (albo bez połączenia z usługą) panel pokazuje tytuł i komunikat. */
export function danePanelu(rodzaj, serwer, element) {
  const api = pakietNaZadanieGotowy("szczegoly");
  if (api) return api.szczegolyDanePanelu(rodzaj, serwer, element);
  zaladujPakietNaZadanie("szczegoly");
  const blad = pakietNaZadanieBlad("szczegoly");
  return {
    title: element.tekst || element.nazwa || element.jednostka || "Szczegóły", kicker: "Szczegóły · " + serwer, pageHref: szczegolyAdres(rodzaj, serwer, element), actions: [],
    facts: [{ id: "stan", label: "Stan", value: blad || (app.tryb === "na-zywo" ? "Wczytuję szczegóły…" : "Szczegóły są dostępne po połączeniu z usługą diagnostyki.") }], related: [],
  };
}

/* Strony szczegółów: widok z pakietu „szczegoly” (do czasu załadowania — nagłówek i komunikat). */
const SZCZEGOLY_WPROWADZENIA = {
  proces: { h1: "Proces", lead: null, noConnection: "Szczegóły procesu są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  usluga: { h1: "Usługa", lead: null, noConnection: "Szczegóły usługi są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  kontener: { h1: "Kontener", lead: null, noConnection: "Szczegóły kontenera są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  maszyna: { h1: "Maszyna wirtualna", lead: null, noConnection: "Szczegóły maszyny są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  sesja: { h1: "Sesja Claude", lead: null, noConnection: "Szczegóły sesji są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  alarm: { h1: "Alarm", lead: null, noConnection: "Szczegóły alarmu są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  grupa: { h1: "Grupa pamięci", lead: null, noConnection: "Szczegóły grupy są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
};

export function widokProces(t) { return widokZPakietuNaZadanie(t, "szczegolyProces", SZCZEGOLY_WPROWADZENIA.proces, "szczegoly"); }
export function widokUsluga(t) { return widokZPakietuNaZadanie(t, "szczegolyUsluga", SZCZEGOLY_WPROWADZENIA.usluga, "szczegoly"); }
export function widokKontener(t) { return widokZPakietuNaZadanie(t, "szczegolyKontener", SZCZEGOLY_WPROWADZENIA.kontener, "szczegoly"); }
export function widokMaszyna(t) { return widokZPakietuNaZadanie(t, "szczegolyMaszyna", SZCZEGOLY_WPROWADZENIA.maszyna, "szczegoly"); }
export function widokSesja(t) { return widokZPakietuNaZadanie(t, "szczegolySesja", SZCZEGOLY_WPROWADZENIA.sesja, "szczegoly"); }
export function widokAlarm(t) { return widokZPakietuNaZadanie(t, "szczegolyAlarm", SZCZEGOLY_WPROWADZENIA.alarm, "szczegoly"); }
export function widokGrupa(t) { return widokZPakietuNaZadanie(t, "szczegolyGrupa", SZCZEGOLY_WPROWADZENIA.grupa, "szczegoly"); }
