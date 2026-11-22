// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import {
  bajty,
  dataGodzina,
  ilosc,
  liczba,
  liczbaLub,
  pobierz,
  procent,
  tablica,
  tekstLub,
  wiek,
  wiekOd,
  zKropka,
} from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresGrupy, adresKontenera, adresObszaru, adresProcesu, adresUslugi, idAlarmu, sciezkaPoprawna, zParametrami } from "../../common/routes.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { detailPanel } from "../detail-panel/detail-panel.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { ETYKIETY_ALARMOW, adresElementuAlarmu, alarmyPosortowane } from "../alarm/alarm.js";
import {
  ETYKIETY_RODZAJU_GRUPY,
  KATEGORIE_PROCESOW,
  OBSZARY_ALARMOW,
  POZIOM_PLAKIETKI,
  etykietaGrupy,
} from "../../common/for-areas.js";
import {
  STANY_GRUP,
  mozeZakonczyc,
  procesZListy,
  przyciskProcesu,
  ryzykoProcesu,
  wszystkieProcesy,
  znajdzProcesPoPid,
} from "../processes/processes.js";
import { grupyPamieci } from "../memory/memory.js";
import {
  DZIALANIA_USLUG,
  ETYKIETY_PLIKU_USLUGI,
  KOLEJNOSC_DZIALAN_USLUG,
  STANY_SESJI_CLAUDE,
  STANY_USLUG,
  WAZNOSCI,
  akcjeUslugi,
  blokadyUslugi,
  nazwaProjektu,
  powiazaniaUslugi,
  przyciskDzialaniaUslugi,
  sekcjaDziennikaUslugi,
  sekcjaNiewczytanejUslugi,
  uslugi,
  wyzwalaczeUslugi,
} from "../services/services.js";
import {
  STANY_KONTENEROW,
  ZDROWIE_KONTENEROW,
  kontenery,
  panelKontenera,
  plakietkaStanuKontenera,
  sekcjaDziennikaKontenera,
  sekcjaMontowanKontenera,
  zlyKodKontenera,
} from "../containers/containers.js";
import {
  STANY_MASZYN,
  maszynyStrefy,
  przyciskMaszyny,
  przyciskUruchomMaszyne,
  ryzykoMaszyny,
  strefy,
} from "../vms/vms.js";
import {
  AKCJA_ZAKONCZ_SESJE,
  RODZAJE_SESJI_CLAUDE,
  adresSesjiZapisanej,
  nazwaSesji,
  procesSesji,
  przyciskiSesjiClaude,
  sesjeClaude,
  tekstRodzajuSesji,
  tekstSesjiClaude,
  widokSesjiZapisanej,
  wierszSesjiClaude,
} from "../code-cli-sessions/code-cli-sessions.js";
import { widokBrak } from "../trash/trash.js";
import { alarmyDzialaniaKarty, alarmyDzialaniaSekcja, koniecWyciszeniaTekst, wyciszenieAlarmu } from "../alert-actions/alert-actions.js";
import { kontekstSerwera } from "../../common/servers.js";
import { panelAkcji } from "../action-panel/action-panel.js";
import { alarmyElementu, faktySzczegolow, sekcjaSzczegolow, szczegolyAdres, szczegolyFakt, szkieletSzczegolow, zapamietajWidziany, zniknal } from "./details.js";

/* ---------- Strony szczegółów i panel szczegółów: opisy rodzajów (pakiet na żądanie „szczegoly”) ----------
   Opis rodzaju (`szczegol*`) zwraca fakty, akcje, sekcje i powiązania; z niego powstaje strona (`szczegoly*`, wołana przez wejścia w `details.js`) i dane panelu (`szczegolyDanePanelu`). */
function linkGrupy(nazwa, grupa, st) {
  if (typeof grupa !== "string" || !grupa) return null;
  const g = grupyPamieci(st).find((x) => x.nazwa === grupa);
  if (grupa.endsWith(".service") && uslugi(st).some((u) => u.jednostka === grupa)) return { tekst: "Usługa " + grupa, adres: adresUslugi(nazwa, grupa) };
  if (grupa.startsWith("kontener ") && kontenery(st).some((c) => c.nazwa === grupa.slice(9))) return { tekst: "Kontener " + grupa.slice(9), adres: adresKontenera(nazwa, grupa.slice(9)) };
  return g ? { tekst: "Grupa pamięci " + grupa, adres: adresGrupy(nazwa, g) } : null;
}

function zdanieRoli(p) {
  const g = typeof p.grupa === "string" ? p.grupa : "";
  const nazwaGrupy = g.replace(/^(kontener|maszyna) /, "");
  switch (p.rola) {
    case "glowny-uslugi": return "To główny proces usługi " + g + ".";
    case "czesc-uslugi": return "Proces należy do usługi " + g + ".";
    case "glowny-kontenera": return "To główny proces kontenera " + nazwaGrupy + ".";
    case "w-kontenerze": return "Proces działa w kontenerze " + nazwaGrupy + ".";
    case "glowny-maszyny": return "To główny proces maszyny wirtualnej " + nazwaGrupy + ".";
    case "w-maszynie": return "Proces działa w maszynie wirtualnej " + nazwaGrupy + ".";
    case "sesja-claude": return "To proces sesji Claude Code.";
    case "zbedny": return "Diagnostyka uznała ten proces za zbędny.";
    default: return g ? "Należy do: " + etykietaGrupy(g) + "." : null;
  }
}

/* Przyciski czynności (węzły z przyciskami innych komponentów) jako akcje panelu: kliknięcie woła ten sam przycisk, więc okno potwierdzenia i blokada napraw działają jak na stronie. */
function szczegolyAkcje(wezly) {
  const lista = [];
  for (const wezel of wezly.filter(Boolean)) {
    for (const przycisk of wezel.matches && wezel.matches("button") ? [wezel] : Array.from(wezel.querySelectorAll("button"))) {
      const tekst = (przycisk.getAttribute("data-tekst") || przycisk.textContent || "").trim();
      if (!tekst) continue;
      lista.push({ id: "szczegoly-" + lista.length, label: przycisk.closest(".alarmy-dzialania-czasy") ? "Wycisz " + tekst : tekst, danger: przycisk.classList.contains("button-niebezpieczny"), onclick: () => przycisk.click() });
    }
  }
  return lista;
}

export function szczegolyDanePanelu(rodzaj, serwer, element) {
  const opis = SZCZEGOLY_OPISY[rodzaj](kontekstSerwera(serwer), serwer, element, "panel");
  return {
    title: opis.h1, kicker: opis.kicker + " · " + serwer, pageHref: szczegolyAdres(rodzaj, serwer, element),
    actions: opis.przyciski ? szczegolyAkcje(opis.przyciski()) : [],
    facts: opis.fakty.filter((x) => x && x[1] !== null && x[1] !== undefined && x[1] !== "").map(szczegolyFakt).concat(opis.blokada ? [{ id: "blokada", label: "Czynności", value: opis.blokada }] : []),
    related: (opis.powiazane || []).filter(Boolean).map((x) => ({ label: x.tekst, href: x.adres })),
  };
}

/* ---------- Proces ---------- */
function szczegolProces(ctx, serwer, p, klucz) {
  const ryzyko = ryzykoProcesu(p);
  const zombieZPotomkiem = tablica(pobierz(ctx.st, "procesy", "zombie")).filter((x) => x && x.rodzic && x.rodzic.pid === p.pid);
  const nadrzedny = p.kategorie && p.kategorie.includes("nadrzedny-zombie");
  const kategorie = KATEGORIE_PROCESOW.filter((k) => (p.kategorie || []).includes(k.id));
  const lead = [zdanieRoli(p), kategorie.length ? "Na liście procesów do przejrzenia: " + kategorie.map((k) => k.pojedyncza.toLowerCase()).join(", ") + "." : null].filter(Boolean).join(" ");
  const stanTekst = { R: "Pracuje", S: "Czeka na zdarzenie", D: "Czeka na dysk", Z: "Zakończony", T: "Wstrzymany", I: "Bezczynny" }[p.stan];
  const grupaLink = linkGrupy(serwer, p.grupa, ctx.st);
  const rodzic = Number.isFinite(p.ppid) ? znajdzProcesPoPid(ctx.st, p.ppid) : null;
  const mozna = mozeZakonczyc(p);
  const przycisk = () => (mozna ? przyciskProcesu(p, ctx, false, klucz + "|akcja", { tekst: "Zakończ proces", maly: false, wSiatce: false, wariant: ryzyko.poziom === "niskie" ? null : "przycisk-niebezpieczny" }) : null);
  return {
    kicker: "Proces", h1: tekstLub(p.nazwa, "proces"), okruszek: tekstLub(p.nazwa, "proces") + " (PID " + p.pid + ")", lead,
    plakietka: kategorie.length ? plakietka(kategorie[0].poziom, kategorie[0].pojedyncza) : null,
    fakty: [
      ["PID", String(p.pid)], ["Użytkownik", tekstLub(p.uzytkownik, null)], ["Stan", stanTekst || null, OPISY.stany.proces[p.stan]],
      ["Działa od", p.od ? (wiekOd(p.od) || "krótko") : null], ["Pamięć RAM", bajty(p.pamiec_b)], ["Swap", Number(p.swap_b) > 0 ? bajty(p.swap_b) : null],
      ["CPU teraz", procent(p.cpu_proc)], ["CPU średnio 10 min", procent(p.cpu_10min_proc)], ["Wątki", Number.isFinite(p.watki) ? String(p.watki) : null],
    ],
    przyciski: () => [przycisk()], blokada: mozna ? null : tekstLub(p.niemozliwe, "Tego procesu nie da się zakończyć sygnałem."),
    akcja: () => panelAkcji(mozna
      ? { zdanie: "Możesz zakończyć ten proces. Najpierw system poprosi go o zamknięcie, a jeśli po 10 sekundach nadal działa, wymusi zakończenie." + (p.krytyczny ? " To proces krytyczny dla serwera: okno potwierdzenia opisze skutek." : ""), ryzyko, cofniecie: "Nie. Zakończonego procesu nie da się przywrócić, a jego niezapisane dane przepadną.", przycisk: przycisk(), blokadaNapraw: ctx.blokada }
      : { blokada: tekstLub(p.niemozliwe, "Tego procesu nie da się zakończyć sygnałem."), zamiast: null }),
    sekcje: () => [
      sekcjaSzczegolow("polecenie", "Polecenie uruchomienia", h("pre", { klasa: "block-polecenia" }, tekstLub(p.polecenie_pelne, tekstLub(p.polecenie, "Polecenie nie jest znane."))),
        h("p", { klasa: "k-maly" }, "Hasła i klucze w poleceniu są zasłonięte znakami •••.")),
      p.powod ? sekcjaSzczegolow("powod", "Dlaczego jest na liście", h("p", null, p.powod)) : null,
      sekcjaSzczegolow("skutek", "Co się stanie po zakończeniu", h("p", null, tekstLub(p.skutek, ryzyko.powod))),
      nadrzedny && zombieZPotomkiem.length ? sekcjaSzczegolow("zombie", "Zakończone procesy, które czekają na ten program",
        h("p", null, "Ten proces jest programem nadrzędnym dla " + ilosc(zombieZPotomkiem.length, "zakończonego procesu", "zakończonych procesów", "zakończonych procesów") + " (" + zombieZPotomkiem.map((x) => tekstLub(x.nazwa, "?") + ", PID " + x.pid).join("; ") + "). Wpisy znikną dopiero po zakończeniu tego programu.")) : null,
      p.porzadek && typeof p.porzadek === "object" ? sekcjaSzczegolow("sesja-procesu", "Sesja i grupa", faktySzczegolow([
        ["Grupa", tekstLub(p.porzadek.nazwa, null), OPISY.kolumny.porzadek.grupa], ["Stan grupy", STANY_GRUP[p.porzadek.stan] ? STANY_GRUP[p.porzadek.stan][1] : null, OPISY.stanyGrup[p.porzadek.stan] || null],
        ["Sesja Claude", tekstLub(p.porzadek.sesja, null), "Sesja Claude, do której należy grupa tego procesu."], ["Stan sesji", STANY_SESJI_CLAUDE[p.porzadek.stan_sesji] ? STANY_SESJI_CLAUDE[p.porzadek.stan_sesji][1] : null, OPISY.stanySesjiClaude[p.porzadek.stan_sesji] || null],
      ]), h("p", { klasa: "k-maly" }, linkStrzalka("Porządek procesów i sesji", adresObszaru(serwer, "procesy")))) : null,
      sekcjaSzczegolow("gdzie", "Gdzie działa", faktySzczegolow([
        ["Należy do", grupaLink ? h("a", { href: grupaLink.adres }, etykietaGrupy(p.grupa)) : (etykietaGrupy(p.grupa) || null), p.grupa ? "Pełna nazwa grupy: " + p.grupa : null],
        ["Katalog roboczy", p.katalog_roboczy ? elementSciezki(serwer, p.katalog_roboczy, { etykieta: "katalog roboczy procesu", klucz: "proces" }) : null],
        ["Program nadrzędny", Number.isFinite(p.ppid) ? (rodzic && rodzic.start !== undefined ? h("a", { href: adresProcesu(serwer, rodzic) }, tekstLub(rodzic.nazwa, "proces") + " (PID " + p.ppid + ")") : tekstLub(p.rodzic_nazwa, "proces") + " (PID " + p.ppid + ")") : null, OPISY.procesy.nadrzedny],
        ["Procesy potomne", Number.isFinite(p.potomne) ? String(p.potomne) : null],
        ["Uruchomiony", p.od ? dataGodzina(p.od) : null],
      ]) || pustyKomunikat("Brak danych o miejscu działania.", "info")),
    ],
    powiazane: [grupaLink, rodzic && rodzic.start !== undefined ? { tekst: "Program nadrzędny: " + rodzic.nazwa, adres: adresProcesu(serwer, rodzic) } : null,
      kategorie.length ? { tekst: "Procesy wymagające uwagi", adres: adresObszaru(serwer, "procesy") } : null,
      { tekst: "Największe procesy", adres: adresObszaru(serwer, "pamiec", "procesy") },
      ...alarmyElementu(serwer, ctx.st, (a) => a.obszar === "proces" && a.cel === p.pid)],
  };
}

/* Strona szczegółów z opisu rodzaju: element z listy, a gdy zniknął — ostatnio widziany z uwagą; opis dostaje `zywy` (element jest w bieżącym stanie). */
function szczegolStrona(t, rodzaj, znajdz, naglowekBraku, tekstListy, opcje) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  let element = znajdz(ctx.st);
  const z = element ? null : zniknal(t, tekstListy);
  if (element) zapamietajWidziany(t, element); else if (z.ostatni) element = z.ostatni.obiekt;
  if (!element) return Object.assign(szkieletSzczegolow(t, { ctx, kicker: naglowekBraku.kicker, h1: naglowekBraku.h1, lead: null, uwaga: opcje && opcje.uwagaBraku ? opcje.uwagaBraku(t) : z.uwaga, sekcje: [] }), naglowekBraku.tytul ? { tytul: naglowekBraku.tytul + " · " + t.serwer } : {});
  const opis = SZCZEGOLY_OPISY[rodzaj](ctx, t.serwer, element, "szczegoly|" + t.id);
  const zywy = !z;
  return szkieletSzczegolow(t, {
    ctx, kicker: opis.kicker, h1: opis.h1, h1Dlugi: opis.h1Dlugi, okruszek: opis.okruszek, lead: opis.lead, plakietka: opis.plakietka,
    uwaga: z ? (opis.uwagaZniklego ? opis.uwagaZniklego(z) : z.uwaga) : null, fakty: opis.fakty, akcja: zywy && opis.akcja ? opis.akcja() : null,
    sekcje: opis.sekcje ? opis.sekcje(zywy) : [], powiazane: opis.powiazane, panel: opis.panel ? opis.panel(t) : undefined,
  });
}

export function szczegolyProces(t) {
  return szczegolStrona(t, "proces", (st) => wszystkieProcesy(st).get(t.id) || procesZListy(t.serwer, t.id), { kicker: "Proces", h1: "Proces " + t.id.split("-")[0], tytul: "Proces" }, "Wróć do listy");
}

/* ---------- Usługa ---------- */
const OPISY_WYNIKU_USLUGI = {
  success: "zakończyła się bez błędu", "exit-code": "program usługi zakończył pracę z błędem", signal: "program usługi został nagle przerwany (sygnał)",
  "core-dump": "program usługi przerwał pracę z powodu wewnętrznego błędu", timeout: "uruchomienie albo zatrzymanie trwało za długo", watchdog: "program usługi przestał odpowiadać, więc system go wyłączył",
  "start-limit-hit": "usługa była uruchamiana zbyt często", "oom-kill": "system zamknął program usługi z braku pamięci", resources: "system nie mógł przygotować zasobów do startu",
};

function szczegolPanelProcesow(procesy, st) {
  const wszystkie = wszystkieProcesy(st);
  const pelny = (p) => wszystkie.get(p.pid + "-" + p.start) || p;
  return (t) => detailPanel({ key: "szczegoly-procesy", items: procesy, getId: (p) => p.pid + "-" + p.start, render: (p) => szczegolyDanePanelu("proces", t.serwer, pelny(p)) });
}

/* Lista procesów elementu: wiersz otwiera panel procesu obok strony (`?panel=`), a „Otwórz jako stronę” prowadzi na stronę procesu. */
function szczegolListaProcesow(procesy, klucz, adresStrony) {
  return h("ul", { klasa: "details-powiazane" }, procesy.map((p) => h("li", { klucz: klucz + "|" + p.pid },
    h("a", { href: zParametrami(adresStrony, { panel: p.pid + "-" + p.start }), "data-panel-opener": p.pid + "-" + p.start }, tekstLub(p.nazwa, "proces") + " (PID " + p.pid + ")", h("span", { klasa: "k-maly" }, (bajty(p.pamiec_b) || "—") + (Number(p.swap_b) > 0 ? ", swap " + bajty(p.swap_b) : ""))))));
}

function szczegolUsluga(ctx, serwer, u, klucz) {
  const akcje = KOLEJNOSC_DZIALAN_USLUG.filter((a) => akcjeUslugi(u).includes(a));
  const blokady = blokadyUslugi(u);
  const m = STANY_USLUG[u.stan] || ["neutralna", String(u.stan)];
  const grupa = grupyPamieci(ctx.st).find((g) => g.nazwa === u.jednostka);
  const procesy = tablica(grupa && grupa.procesy_lista).filter((p) => p && typeof p === "object" && p.start !== undefined);
  const stanZdanie = u.stan === "dziala" ? zKropka("Działa od " + (wiekOd(u.od) || "chwili")) : (u.stan === "awaria" ? "Nie działa: zatrzymała się z błędem." : OPISY.stany.usluga[u.stan] || "");
  const przyciski = () => akcje.map((a, i) => przyciskDzialaniaUslugi(u, a, ctx, { duzy: true, glowny: i === 0 }));
  return {
    kicker: "Usługa", h1: u.jednostka, lead: [tekstLub(u.opis_prosty || u.opis, null), stanZdanie].filter(Boolean).join(". ").replace(/\.\./g, "."),
    plakietka: plakietka(m[0], m[1], OPISY.stany.usluga[u.stan] || null),
    fakty: [
      ["Stan", m[1]], ["Od kiedy", u.od ? dataGodzina(u.od) : null], ["Główny proces (PID)", Number.isFinite(u.pid) ? String(u.pid) : null],
      ["Pamięć", bajty(u.pamiec_b)], ["Restarty automatyczne", Number.isFinite(u.restarty) ? String(u.restarty) : null, OPISY.kolumny.uslugi.restarty],
      ["Uruchamiana przy starcie", ETYKIETY_PLIKU_USLUGI[u.plik_jednostki] || (u.autostart === true ? "tak" : (u.autostart === false ? "nie" : null))],
      ["Zarządzanie stąd", u.krytyczna ? "pełne (usługa krytyczna: przed zmianą zobaczysz jej skutki)" : "pełne"],
      ["Projekt", nazwaProjektu(u.projekt), OPISY.kolumny.uslugi.projekt], ["Ważność", WAZNOSCI[u.waznosc] ? WAZNOSCI[u.waznosc].haslo : null, OPISY.kolumny.uslugi.waznosc],
    ],
    przyciski, blokada: akcje.length ? null : "Z tej strony nie można teraz nic zmienić w tej usłudze.",
    akcja: () => {
      const ograniczenia = KOLEJNOSC_DZIALAN_USLUG.filter((a) => blokady[a]).map((a) => ({ tekst: DZIALANIA_USLUG[a].tekst, powod: blokady[a] }));
      if (!akcje.length) return panelAkcji({ blokada: "Z tej strony nie można teraz nic zmienić w tej usłudze.", ograniczenia });
      const zdanie = u.stan === "dziala" ? "Usługa działa. Przed każdą zmianą zobaczysz, co z niej wyniknie." : "Usługa nie działa. Przed każdą zmianą zobaczysz, co z niej wyniknie.";
      return panelAkcji({ zdanie, przyciski: przyciski(), blokadaNapraw: ctx.blokada, ograniczenia });
    },
    panel: procesy.length ? szczegolPanelProcesow(procesy, ctx.st) : null,
    sekcje: () => [
      sekcjaNiewczytanejUslugi(u),
      u.uwaga ? sekcjaSzczegolow("dzieje", "Co się dzieje", h("p", null, u.uwaga)) : null,
      u.opis_prosty || u.projekt || WAZNOSCI[u.waznosc] ? sekcjaSzczegolow("do-czego", "Do czego służy", faktySzczegolow([
        ["Opis", tekstLub(u.opis_prosty, null)], ["Opis systemowy", u.opis_prosty && u.opis && u.opis !== u.opis_prosty ? u.opis : null],
        ["Projekt", nazwaProjektu(u.projekt), OPISY.kolumny.uslugi.projekt], ["Ważność", WAZNOSCI[u.waznosc] ? WAZNOSCI[u.waznosc].opis : null],
      ])) : null,
      u.zakonczono || u.wynik ? sekcjaSzczegolow("zakonczenie", "Ostatnie zakończenie", faktySzczegolow([
        ["Wynik", OPISY_WYNIKU_USLUGI[u.wynik] || tekstLub(u.wynik, null)],
        ["Kod wyjścia", Number.isFinite(u.kod_wyjscia) ? String(u.kod_wyjscia) + (u.kod_wyjscia === 0 ? " (bez błędu)" : " (błąd)") : null],
        ["Sygnał", Number.isFinite(u.sygnal) ? String(u.sygnal) : null],
        ["Uruchomiono", u.uruchomiono ? dataGodzina(u.uruchomiono) : null],
        ["Zakończono", u.zakonczono ? dataGodzina(u.zakonczono) : null],
      ])) : null,
      tablica(u.wyzwalacze).length || u.typ || u.restart_polityka ? sekcjaSzczegolow("uruchamiana", "Uruchamiana przez", faktySzczegolow([
        ["Wyzwalacze", wyzwalaczeUslugi(serwer, ctx.st, u)],
        ["Rodzaj usługi", u.typ === "oneshot" ? "jednorazowa (wykonuje zadanie i kończy pracę)" : u.typ ? "działa stale" : null],
        ["Ponowne uruchomienie po błędzie", { no: "nie", always: "zawsze", "on-failure": "po błędzie", "on-abnormal": "po nieprawidłowym zakończeniu", "on-abort": "po przerwaniu", "on-watchdog": "po braku odpowiedzi" }[u.restart_polityka] || tekstLub(u.restart_polityka, null)],
      ])) : null,
      procesy.length ? sekcjaSzczegolow("procesy-uslugi", "Procesy usługi", szczegolListaProcesow(procesy, "pu", adresUslugi(serwer, u.jednostka))) : null,
      sciezkaPoprawna(u.sciezka_jednostki) || sciezkaPoprawna(u.katalog_roboczy) ? sekcjaSzczegolow("pliki-uslugi", "Pliki usługi", faktySzczegolow([
        ["Plik jednostki", sciezkaPoprawna(u.sciezka_jednostki) ? elementSciezki(serwer, u.sciezka_jednostki, { rodzaj: "plik", etykieta: "plik jednostki", klucz: "usluga-plik" }) : null],
        ["Katalog roboczy", sciezkaPoprawna(u.katalog_roboczy) ? elementSciezki(serwer, u.katalog_roboczy, { etykieta: "katalog roboczy usługi", klucz: "usluga-katalog" }) : null],
      ])) : null,
      sekcjaDziennikaUslugi(ctx, u),
    ],
    powiazane: [grupa ? { tekst: "Grupa pamięci usługi", adres: adresGrupy(serwer, grupa) } : null, ...powiazaniaUslugi(serwer, ctx.st, u), { tekst: "Wszystkie usługi", adres: adresObszaru(serwer, "uslugi") },
      ...alarmyElementu(serwer, ctx.st, (a) => (a.obszar === "usluga" || a.obszar === "powiadomienie") && a.cel === u.jednostka)],
  };
}

export function szczegolyUsluga(t) {
  return szczegolStrona(t, "usluga", (st) => uslugi(st).find((x) => x.jednostka === t.id), { kicker: "Usługa", h1: t.id }, "Wróć do listy usług");
}

/* ---------- Kontener ---------- */
function szczegolKontener(ctx, serwer, c) {
  const grupa = grupyPamieci(ctx.st).find((g) => g.nazwa === "kontener " + c.nazwa || g.nazwa === "maszyna " + c.nazwa);
  const procesy = tablica(grupa && grupa.procesy_lista).filter((p) => p && typeof p === "object" && p.start !== undefined);
  const glowny = Array.from(wszystkieProcesy(ctx.st).values()).find((p) => p.rola === "glowny-kontenera" && p.grupa === "kontener " + c.nazwa) || null;
  const leadStanu = c.stan === "dziala" ? zKropka("Działa od " + (wiekOd(c.od) || "chwili")) : (zlyKodKontenera(c) ? "Zatrzymał się z błędem." : OPISY.stany.kontener[c.stan] || "");
  return {
    kicker: "Kontener", h1: c.nazwa, lead: leadStanu, plakietka: plakietkaStanuKontenera(c),
    fakty: [
      ["Stan", (STANY_KONTENEROW[c.stan] || ["", String(c.stan)])[1]], ["Kontrola działania", c.zdrowie ? (ZDROWIE_KONTENEROW[c.zdrowie] || ["", c.zdrowie])[1] : "brak"],
      ["Od kiedy", c.od ? dataGodzina(c.od) : null], ["Pamięć", bajty(c.pamiec_b)], ["Ponowne starty", Number.isFinite(c.restarty) ? String(c.restarty) : null],
      ["Kod wyjścia", Number.isFinite(c.kod_wyjscia) ? String(c.kod_wyjscia) : null, OPISY.kolumny.kontenery.kod], ["Projekt", tekstLub(c.projekt, null)],
    ],
    przyciski: () => [panelAkcji(panelKontenera(c, ctx))], blokada: null, akcja: () => panelAkcji(panelKontenera(c, ctx)),
    panel: procesy.length ? szczegolPanelProcesow(procesy, ctx.st) : null,
    sekcje: () => [
      sekcjaSzczegolow("obraz", "Obraz i polecenie", faktySzczegolow([["Obraz", tekstLub(c.obraz, null), OPISY.kolumny.kontenery.obraz, "mono"], ["Polecenie", tekstLub(c.polecenie, null), null, "mono"], ["Utworzony", c.utworzono ? dataGodzina(c.utworzono) : null]]) || pustyKomunikat("Brak danych o obrazie.", "info")),
      sekcjaSzczegolow("porty", "Porty", tablica(c.porty).length ? h("ul", { klasa: "badge-probki" }, tablica(c.porty).map((p) => h("li", { klasa: "badge-rola mono", klucz: "port|" + p }, String(p)))) : h("p", { klasa: "przyciszone" }, "Kontener nie wystawia portów.")),
      c.restart_polityka ? sekcjaSzczegolow("polityka", "Ponowne uruchamianie", h("p", null, { no: "Docker nie uruchamia tego kontenera ponownie sam.", always: "Docker zawsze uruchamia ten kontener ponownie, także po restarcie serwera.", "unless-stopped": "Docker uruchamia ten kontener ponownie, chyba że ktoś zatrzymał go ręcznie.", "on-failure": "Docker uruchamia ten kontener ponownie tylko po zakończeniu z błędem." }[c.restart_polityka] || "Ustawienie: " + c.restart_polityka)) : null,
      c.blad || c.oom ? sekcjaSzczegolow("blad", "Ostatni błąd", c.oom ? h("p", null, "System zamknął program kontenera z braku pamięci.") : null, c.blad ? h("pre", { klasa: "block-polecenia" }, c.blad) : null) : null,
      procesy.length ? sekcjaSzczegolow("procesy-kontenera", "Procesy kontenera", szczegolListaProcesow(procesy, "pk", adresKontenera(serwer, c.nazwa))) : null,
      sekcjaMontowanKontenera(ctx, c),
      sekcjaDziennikaKontenera(ctx, c),
    ],
    powiazane: [grupa ? { tekst: "Grupa pamięci kontenera", adres: adresGrupy(serwer, grupa) } : null, glowny ? { tekst: "Główny proces: " + glowny.nazwa, adres: adresProcesu(serwer, glowny) } : null,
      { tekst: "Wszystkie kontenery", adres: adresObszaru(serwer, "kontenery") }, ...alarmyElementu(serwer, ctx.st, (a) => a.obszar === "kontener" && a.cel === c.nazwa)],
  };
}

export function szczegolyKontener(t) {
  return szczegolStrona(t, "kontener", (st) => kontenery(st).find((x) => x.nazwa === t.id), { kicker: "Kontener", h1: t.id }, "Wróć do listy kontenerów");
}

/* ---------- Maszyna wirtualna ---------- */
function panelMaszyny(strefa, x, ctx) {
  if (tablica(x.akcje).includes("zatrzymaj-maszyne")) {
    return panelAkcji({
      zdanie: x.mozna_pobrac_wyniki ? "Możesz pobrać wyniki pracy z maszyny albo ją zatrzymać. Zatrzymanie kończy sesję, a wszystko, co w maszynie zostało, znika."
        : "Możesz wymusić zatrzymanie maszyny. Jej sesja i wszystko, co w niej zostało, zniknie.",
      ryzyko: ryzykoMaszyny(x), cofniecie: "Nie. Zawartości zatrzymanej maszyny nie da się odzyskać.", przycisk: przyciskMaszyny(strefa, x, ctx, { duzy: true }), blokadaNapraw: ctx.blokada,
    });
  }
  if (x.stan === "zatrzymana" && tablica(strefa.akcje).includes("uruchom-maszyne")) {
    return panelAkcji({
      zdanie: "Ta maszyna jest zatrzymana. Możesz uruchomić w tej strefie nową, czystą maszynę: zajmie pierwsze wolne gniazdo.",
      ryzyko: { poziom: "srednie", powod: "Maszyna zajmuje zasoby serwera i gniazdo, z którego mogłyby korzystać inne zadania." },
      cofniecie: "Tak: przycisk „Zatrzymaj maszynę” kończy sesję i zwalnia gniazdo. Pliki utworzone w maszynie przepadają.", przycisk: przyciskUruchomMaszyne(strefa, ctx), blokadaNapraw: ctx.blokada,
    });
  }
  return panelAkcji({
    blokada: x.stan === "zatrzymana" ? "Maszyna jest już zatrzymana, więc nie ma czego zatrzymywać." : "Tej maszyny nie da się zatrzymać z tej strony: nie ma sesji, którą można zakończyć.",
    zamiast: x.stan === "zatrzymana" ? null : "Maszynę działającą bez sesji wyłącza ponowne uruchomienie usługi danaco-srodowiska.",
  });
}

function sekcjaPracyWMaszynie(nazwaStrefy, x) {
  const polecenie = { windows: "ssh", android: "shell", linux: "shell" }[nazwaStrefy] || "stan";
  return sekcjaSzczegolow("praca-w-maszynie", "Praca w maszynie",
    h("p", null, "Tę maszynę uruchomiono z tej strony, więc jej sesja należy do usługi diagnostyki. Pracę w niej prowadzisz z terminala serwera, podając identyfikator zadania tej sesji:"),
    h("pre", { klasa: "block-polecenia", klucz: "maszyna|polecenie" }, "sudo danaco-srodowisko --zadanie " + tekstLub(x.sesja, "danaco-diagnostic") + " " + nazwaStrefy + " " + polecenie + " 'polecenie'"),
    h("p", { klasa: "k-maly" }, "Wyniki pracy pobierzesz przyciskiem „Pobierz wyniki” albo poleceniem danaco-srodowisko --zadanie " + tekstLub(x.sesja, "danaco-diagnostic") + " " + nazwaStrefy + " pobierz <ścieżki> --do <katalog>."));
}

/* Element maszyny na liście i w panelu to `{ strefa (obiekt strefy), maszyna }`; strona szuka go po identyfikatorze `<strefa>-<gniazdo>`. */
function szczegolMaszyna(ctx, serwer, el) {
  const strefa = el.strefa;
  const x = el.maszyna;
  const nazwaStrefy = strefa.strefa;
  const ms0 = STANY_MASZYN[x.stan] || ["info", String(x.stan)];
  return {
    kicker: "Maszyna wirtualna", h1: "Strefa " + nazwaStrefy + ", gniazdo " + x.gniazdo, lead: x.podejrzenie_zawieszenia ? "Diagnostyka podejrzewa, że maszyna się zawiesiła albo została porzucona." : OPISY.stany.maszyna[x.stan] || null,
    plakietka: x.podejrzenie_zawieszenia ? plakietka("krytyczne", "Nie odpowiada") : plakietka(ms0[0], ms0[1]),
    fakty: [
      ["Stan", ms0[1]], ["Czy odpowiada", x.stan === "zatrzymana" ? null : (x.podejrzenie_zawieszenia ? "nie" : "tak")], ["Sesja", tekstLub(x.sesja, null)],
      ["Uruchomił", tekstLub(x.wlasciciel, null)], ["Rola", tekstLub(x.rola, null)], ["Od kiedy", x.od ? dataGodzina(x.od) : null],
      ["Trwa", Number.isFinite(x.trwa_s) ? wiek(x.trwa_s) : null], ["Bezczynna", Number.isFinite(x.bezczynna_s) ? wiek(x.bezczynna_s) : null],
    ],
    przyciski: () => [panelMaszyny(strefa, x, ctx)], blokada: null, akcja: () => panelMaszyny(strefa, x, ctx),
    sekcje: () => [
      x.powod_podejrzenia ? sekcjaSzczegolow("zawieszenie", "Dlaczego podejrzewamy zawieszenie", h("p", null, x.powod_podejrzenia)) : null,
      x.uruchomiona_stad ? sekcjaPracyWMaszynie(nazwaStrefy, x) : null,
      strefa.gniazda !== undefined ? sekcjaSzczegolow("strefa", "Strefa " + nazwaStrefy, faktySzczegolow([["Gniazda", liczba(strefa.gniazda, 0), OPISY.maszynyStrefa.gniazda], ["Wolne miejsce", Number.isFinite(strefa.wolne_gb) ? liczba(strefa.wolne_gb, 1) + " GB" : null, OPISY.maszynyStrefa.wolne], ["W kolejce", liczba(strefa.kolejka, 0), OPISY.maszynyStrefa.kolejka],
        ["Katalog strefy", sciezkaPoprawna(strefa.katalog) ? elementSciezki(serwer, strefa.katalog, { etykieta: "katalog strefy " + nazwaStrefy, klucz: "maszyna-strefa" }) : null, OPISY.maszynyStrefa.katalog]])) : null,
    ],
    powiazane: [{ tekst: "Wszystkie maszyny", adres: adresObszaru(serwer, "maszyny") }, ...alarmyElementu(serwer, ctx.st, (a) => a.obszar === "maszyna" && a.cel && a.cel.strefa === nazwaStrefy && String(a.cel.gniazdo) === String(x.gniazdo))],
  };
}

export function szczegolyMaszyna(t) {
  const i = t.id.lastIndexOf("-");
  const nazwaStrefy = i > 0 ? t.id.slice(0, i) : t.id;
  const gniazdo = i > 0 ? t.id.slice(i + 1) : "";
  const znajdz = (st) => {
    const strefa = strefy(st).find((s0) => s0.strefa === nazwaStrefy);
    const x = strefa ? maszynyStrefy(strefa).find((m) => String(m.gniazdo) === gniazdo) : null;
    return x ? { strefa, maszyna: x } : null;
  };
  return szczegolStrona(t, "maszyna", znajdz, { kicker: "Maszyna wirtualna", h1: "Strefa " + nazwaStrefy + ", gniazdo " + gniazdo }, "Wróć do listy maszyn");
}

/* ---------- Sesja Claude ---------- */
function szczegolSesja(ctx, serwer, x, klucz) {
  const p = procesSesji(x);
  const r = wierszSesjiClaude(serwer, null, x);
  const nowaAkcja = tablica(x.akcje).includes(AKCJA_ZAKONCZ_SESJE);
  const wUzyciu = x.w_uzyciu === true;
  const mozna = nowaAkcja || mozeZakonczyc(p);
  const rodzaj = RODZAJE_SESJI_CLAUDE[r.kategoria] || RODZAJE_SESJI_CLAUDE.inne;
  const przycisk = () => (nowaAkcja ? przyciskiSesjiClaude(r, { duze: true, bezKatalogu: true })
    : przyciskProcesu(p, ctx, false, klucz + "|akcja", { tekst: "Zakończ sesję", maly: false, wSiatce: false, wariant: "przycisk-niebezpieczny" }));
  return {
    kicker: "Sesja Claude", h1: tekstSesjiClaude(x.nazwa) || nazwaSesji(x), lead: rodzaj.opis, plakietka: wUzyciu ? plakietka("info", "W użyciu") : null,
    fakty: [
      ["Konto", tekstLub(x.konto, null)], ["Rodzaj", tekstRodzajuSesji(r), rodzaj.opis], ["Wersja", tekstLub(x.wersja, null)],
      ["Działa od", x.od ? dataGodzina(x.od) : null], ["Ostatnia aktywność", x.ostatnia_aktywnosc ? dataGodzina(x.ostatnia_aktywnosc) : "brak śladów"],
      ["Pamięć", bajty(x.pamiec_b)], ["CPU", procent(x.cpu_proc)], ["Podprocesy", Number.isFinite(x.podprocesy) ? String(x.podprocesy) : null], ["PID", String(x.pid)],
    ],
    przyciski: () => (mozna ? [przycisk()] : []), blokada: mozna ? null : tekstLub(x.niemozliwe, "Tej sesji nie da się zakończyć sygnałem."),
    akcja: () => panelAkcji(!mozna
      ? { blokada: tekstLub(x.niemozliwe, "Tej sesji nie da się zakończyć sygnałem."), zamiast: null }
      : {
        zdanie: wUzyciu ? "Sesja jest w użyciu: niedawno trwała w niej praca. Możesz ją mimo to zakończyć po potwierdzeniu w oknie z wysokim ryzykiem." : "Możesz zakończyć proces tej sesji. Rozmowę można później wznowić z zapisu.",
        ryzyko: wUzyciu ? { poziom: "wysokie", powod: "Zakończenie przerwie pracę, która właśnie trwa w sesji." } : ryzykoProcesu(p),
        cofniecie: "Częściowo: proces się zakończy, ale rozmowa zostaje zapisana na dysku.", przycisk: przycisk(), blokadaNapraw: ctx.blokada,
      }),
    sekcje: () => [
      r.cel ? sekcjaSzczegolow("cel", "Cel sesji", h("p", null, r.cel)) : null,
      sekcjaSzczegolow("katalog", "Katalog roboczy", h("pre", { klasa: "block-polecenia" }, tekstLub(x.katalog_roboczy, "nieznany"))),
      x.skutek && mozna ? sekcjaSzczegolow("skutek", "Co się stanie po zakończeniu", h("p", null, x.skutek)) : null,
    ],
    powiazane: [
      typeof x.identyfikator === "string" && x.identyfikator ? { tekst: "Opis i przebieg rozmowy", adres: adresSesjiZapisanej(serwer, x.identyfikator) } : null,
      { tekst: "Proces sesji", adres: adresProcesu(serwer, x) }, { tekst: "Wszystkie sesje", adres: adresObszaru(serwer, "sesje") },
    ],
  };
}

export function szczegolySesja(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (ctx.st && !/^\d+-\d+$/.test(t.id)) return widokSesjiZapisanej(t, ctx);
  return szczegolStrona(t, "sesja", (st) => sesjeClaude(st).find((s1) => s1.pid + "-" + s1.start === t.id), { kicker: "Sesja Claude", h1: "Sesja " + t.id.split("-")[0] }, "Wróć do listy sesji");
}

/* ---------- Alarm ---------- */
function szczegolAlarm(ctx, serwer, a) {
  const element = adresElementuAlarmu(serwer, a, ctx.st);
  return {
    kicker: "Alarm", h1: tekstLub(a.tekst, "Alarm"), h1Dlugi: true, okruszek: "Alarm: " + (ETYKIETY_ALARMOW[a.poziom] || "").toLowerCase(),
    lead: typeof a.rada === "string" && a.rada ? "Co zrobić: " + a.rada : null,
    plakietka: plakietka(POZIOM_PLAKIETKI[a.poziom] || "neutralna", ETYKIETY_ALARMOW[a.poziom] || "Alarm", OPISY.stany.alarm[a.poziom] || null),
    fakty: [
      ["Poziom", ETYKIETY_ALARMOW[a.poziom] || null, OPISY.stany.alarm[a.poziom]], ["Dotyczy", OBSZARY_ALARMOW[a.obszar] || tekstLub(a.obszar, null)],
      ["Trwa od", a.od ? dataGodzina(a.od) + " (" + (wiekOd(a.od) || "chwilę") + ")" : null, OPISY.stany.alarmCzas],
      ["Wyciszony do", wyciszenieAlarmu(a) ? koniecWyciszeniaTekst(a.wyciszony) : null, OPISY.alarmyDzialania.wyciszony],
      ["Element", element ? h("a", { href: element.adres }, element.tekst) : null],
    ],
    przyciski: () => [alarmyDzialaniaKarty(a, serwer, ctx.st)], blokada: null,
    sekcje: (zywy) => [
      zywy ? alarmyDzialaniaSekcja(a, serwer, ctx.st) : null,
      element ? sekcjaSzczegolow("element", "Element, którego dotyczy", h("p", null, "Szczegóły, przyczynę i dostępne naprawy znajdziesz na jego stronie."), linkStrzalka(element.tekst, element.adres)) : null,
      sekcjaSzczegolow("poziomy", "Co znaczy ten poziom", h("p", null, OPISY.stany.alarm[a.poziom] || "Poziom alarmu nie jest znany.")),
    ],
    powiazane: [element, { tekst: "Wszystkie alarmy " + serwer, adres: adresObszaru(serwer, "alarmy") }],
    uwagaZniklego: () => komunikat("info", "Ten alarm już nie występuje — problem minął albo zmienił poziom. Poniżej ostatnio widziane dane.", linkStrzalka("Wróć do alarmów", adresObszaru(serwer, "alarmy"))),
  };
}

export function szczegolyAlarm(t) {
  return szczegolStrona(t, "alarm", (st) => alarmyPosortowane(st).find((x) => idAlarmu(x) === t.id), { kicker: "Alarm", h1: "Alarm" }, "Wróć do alarmów", {
    uwagaBraku: () => komunikat("info", "Ten alarm już nie występuje — problem minął albo zmienił poziom.", linkStrzalka("Wróć do alarmów", adresObszaru(t.serwer, "alarmy"))),
  });
}

/* ---------- Grupa pamięci ---------- */
function szczegolGrupa(ctx, serwer, g) {
  const razem = liczbaLub(pobierz(ctx.st, "pamiec", "razem_b"), 0);
  const procesy = tablica(g.procesy_lista).filter((p) => p && typeof p === "object" && p.start !== undefined);
  const link = linkGrupy(serwer, g.nazwa, ctx.st);
  return {
    kicker: "Grupa pamięci", h1: tekstLub(g.nazwa, "grupa"), lead: OPISY.stany.rodzajGrupy[g.rodzaj] || OPISY.stany.rodzajGrupy.inne, plakietka: g.uwaga ? plakietka("uwaga", "Do przejrzenia") : null,
    fakty: [
      ["Rodzaj", ETYKIETY_RODZAJU_GRUPY[g.rodzaj] || null], ["Pamięć", bajty(g.pamiec_b) ? bajty(g.pamiec_b) + (razem > 0 && Number.isFinite(g.pamiec_b) ? " (" + procent((g.pamiec_b / razem) * 100) + ")" : "") : null],
      ["Na dysku (swap)", bajty(g.swap_b)], ["Procesy", liczba(g.procesy, 0)],
    ],
    przyciski: null, blokada: null, panel: procesy.length ? szczegolPanelProcesow(procesy, ctx.st) : null,
    sekcje: () => [
      g.uwaga ? sekcjaSzczegolow("ocena", "Ocena diagnostyki", h("p", null, g.uwaga)) : sekcjaSzczegolow("ocena", "Ocena diagnostyki", pustyKomunikat("Diagnostyka nie widzi nic niepokojącego w tej grupie: jej pamięć wygląda na potrzebną.")),
      sekcjaSzczegolow("procesy-grupy", "Największe procesy grupy", procesy.length ? szczegolListaProcesow(procesy, "pg", adresGrupy(serwer, g)) : h("p", { klasa: "przyciszone" }, "Usługa nie podała listy procesów tej grupy.")),
    ],
    powiazane: [link && !link.adres.includes("/memory/") ? link : null, { tekst: "Wszystkie grupy pamięci", adres: adresObszaru(serwer, "pamiec") }],
  };
}

export function szczegolyGrupa(t) {
  const nazwa = t.id.slice(t.id.indexOf(":") + 1);
  return szczegolStrona(t, "grupa", (st) => grupyPamieci(st).find((x) => x.rodzaj + ":" + x.nazwa === t.id), { kicker: "Grupa pamięci", h1: nazwa }, "Wróć do grup pamięci");
}

const SZCZEGOLY_OPISY = { proces: szczegolProces, usluga: szczegolUsluga, kontener: szczegolKontener, maszyna: szczegolMaszyna, sesja: szczegolSesja, alarm: szczegolAlarm, grupa: szczegolGrupa };
