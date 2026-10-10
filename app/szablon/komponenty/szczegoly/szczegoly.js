import { app } from "../../wspolne/stale.js";
import {
  bajty,
  dataGodzina,
  godzina,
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
} from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import {
  adresAlarmu,
  adresGrupy,
  adresKontenera,
  adresObszaru,
  adresProcesu,
  adresPulpitu,
  adresSerwera,
  adresUslugi,
  idAlarmu,
  sciezkaPoprawna,
} from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { adresRodzica } from "../../wspolne/historia-przegladarki.js";
import { plakietka } from "../plakietka/plakietka.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { ETYKIETY_ALARMOW, adresElementuAlarmu, alarmyPosortowane } from "../alarm/alarm.js";
import {
  ETYKIETY_RODZAJU_GRUPY,
  KATEGORIE_PROCESOW,
  OBSZARY_ALARMOW,
  POZIOM_PLAKIETKI,
  etykietaGrupy,
  ryzykoPlakietka,
} from "../../wspolne/dla-obszarow.js";
import {
  STANY_GRUP,
  mozeZakonczyc,
  procesZListy,
  przyciskProcesu,
  ryzykoProcesu,
  wszystkieProcesy,
  znajdzProcesPoPid,
} from "../procesy/procesy.js";
import { grupyPamieci } from "../pamiec/pamiec.js";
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
} from "../uslugi/uslugi.js";
import {
  STANY_KONTENEROW,
  ZDROWIE_KONTENEROW,
  kontenery,
  panelKontenera,
  plakietkaStanuKontenera,
  sekcjaDziennikaKontenera,
  sekcjaMontowanKontenera,
  zlyKodKontenera,
} from "../kontenery/kontenery.js";
import {
  STANY_MASZYN,
  maszynyStrefy,
  przyciskMaszyny,
  przyciskUruchomMaszyne,
  ryzykoMaszyny,
  strefy,
} from "../maszyny/maszyny.js";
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
} from "../sesje-claude/sesje-claude.js";
import { widokBrak } from "../kosz/kosz.js";
import { alarmyDzialaniaSekcja, koniecWyciszeniaTekst, wyciszenieAlarmu } from "../alarmy-dzialania/alarmy-dzialania.js";
import { obszarPoId } from "../../wspolne/rejestr-obszarow.js";
import { kontekstSerwera, uwagiOStanieSerwera } from "../../wspolne/serwery.js";

/* ---------- Strony szczegółów ---------- */
export function faktySzczegolow(wiersze) {
  const w = wiersze.filter((x) => x && x[1] !== null && x[1] !== undefined && x[1] !== "");
  return w.length ? h("dl", { klasa: "fakty-wiersze" }, w.map((x) => h("div", { klucz: "fakt|" + x[0], opis: x[2] || null }, h("dt", null, x[0]), h("dd", { klasa: x[3] || null }, x[1])))) : null;
}

function ograniczeniaPanelu(lista) {
  const l = tablica(lista);
  return l.length ? h("ul", { klasa: "ograniczenia-akcji", klucz: "ograniczenia" }, l.map((x) => h("li", { klucz: "ograniczenie|" + x.tekst }, h("strong", null, x.tekst + ": "), x.powod))) : null;
}

export function panelAkcji(o) {
  return h("section", { klasa: "panel-akcji", "aria-labelledby": "co-mozesz-zrobic", klucz: "panel-akcji" },
    h("h2", { klasa: "k-tytul-karty", id: "co-mozesz-zrobic" }, "Co możesz zrobić"),
    o.blokada
      ? h("div", { klasa: "panel-akcji-blokada" }, ikona("blokada"), h("div", null, h("p", null, o.blokada), o.zamiast ? h("p", { klasa: "k-maly" }, o.zamiast) : null, ograniczeniaPanelu(o.ograniczenia)))
      : [
        o.zdanie ? h("p", null, o.zdanie) : null,
        o.ryzyko ? h("p", { klasa: "probki" }, ryzykoPlakietka(o.ryzyko.poziom), h("span", { klasa: "k-maly" }, o.ryzyko.powod)) : null,
        o.cofniecie ? h("p", { klasa: "k-maly" }, h("strong", null, "Czy da się cofnąć: "), o.cofniecie) : null,
        o.przycisk || null,
        o.przyciski ? h("div", { klasa: "panel-akcji-przyciski", klucz: "przyciski" }, o.przyciski) : null,
        o.blokadaNapraw ? h("p", { klasa: "uwaga-naprawy" }, ikona("blokada"), "Przycisk jest wyłączony: " + o.blokadaNapraw) : null,
        ograniczeniaPanelu(o.ograniczenia),
      ]);
}

function powiazane(linki) {
  const l = linki.filter(Boolean);
  if (!l.length) return null;
  return blok({ klucz: "powiazane", tytul: "Powiązane", klasaTytulu: "k-tytul-karty" },
    h("nav", { klasa: "powiazane", "aria-label": "Powiązane strony" }, l.map((x) => h("a", { href: x.adres, klucz: "powiazane|" + x.adres }, x.tekst, ikona("strzalka")))));
}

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

export function szkieletSzczegolow(t, o) {
  const ctx = o.ctx;
  const okr = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: t.serwer, adres: adresSerwera(t.serwer) }];
  if (t.widok === "grupa") okr.push({ tekst: "Pamięć", adres: adresObszaru(t.serwer, "pamiec") });
  else okr.push({ tekst: obszarPoId(t.obszar).tytul, adres: adresObszaru(t.serwer, t.obszar) });
  okr.push({ tekst: o.okruszek || o.h1 });
  return {
    tytul: o.h1 + " · " + t.serwer, okruszki: okr, kicker: o.kicker + " · " + t.serwer, h1: o.h1, h1Dlugi: o.h1Dlugi, lead: o.lead, plakietka: o.plakietka || null,
    wroc: { tekst: "Wróć", adres: adresRodzica(t), wstecz: true }, skrot: o.skrot,
    tresc: [
      h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(ctx), o.uwaga || null),
      h("div", { klasa: "siatka-szczegolow", klucz: "siatka" },
        h("div", { klucz: "glowna" }, o.akcja || null, o.sekcje),
        h("div", { klucz: "boczna" }, powiazane(o.powiazane || []))),
    ],
  };
}

function linkGrupy(nazwa, grupa, st) {
  if (typeof grupa !== "string" || !grupa) return null;
  const g = grupyPamieci(st).find((x) => x.nazwa === grupa);
  if (grupa.endsWith(".service") && uslugi(st).some((u) => u.jednostka === grupa)) return { tekst: "Usługa " + grupa, adres: adresUslugi(nazwa, grupa) };
  if (grupa.startsWith("kontener ") && kontenery(st).some((c) => c.nazwa === grupa.slice(9))) return { tekst: "Kontener " + grupa.slice(9), adres: adresKontenera(nazwa, grupa.slice(9)) };
  return g ? { tekst: "Grupa pamięci " + grupa, adres: adresGrupy(nazwa, g) } : null;
}

export function alarmyElementu(nazwa, st, test) {
  return alarmyPosortowane(st).filter(test).map((a) => ({ tekst: "Alarm: " + (ETYKIETY_ALARMOW[a.poziom] || "alarm").toLowerCase(), adres: adresAlarmu(nazwa, a) }));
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

export function widokProces(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  let p = wszystkieProcesy(ctx.st).get(t.id) || procesZListy(t.serwer, t.id);
  const z = p ? null : zniknal(t, "Wróć do listy");
  if (p) zapamietajWidziany(t, p); else if (z.ostatni) p = z.ostatni.obiekt;
  if (!p) return Object.assign(szkieletSzczegolow(t, { ctx, kicker: "Proces", h1: "Proces " + t.id.split("-")[0], lead: null, uwaga: z.uwaga, sekcje: [] }), { tytul: "Proces · " + t.serwer });
  const zywy = !z;
  const ryzyko = ryzykoProcesu(p);
  const zombieZPotomkiem = tablica(pobierz(ctx.st, "procesy", "zombie")).filter((x) => x && x.rodzic && x.rodzic.pid === p.pid);
  const nadrzedny = p.kategorie && p.kategorie.includes("nadrzedny-zombie");
  const kategorie = KATEGORIE_PROCESOW.filter((k) => (p.kategorie || []).includes(k.id));
  const lead = [zdanieRoli(p), kategorie.length ? "Na liście procesów do przejrzenia: " + kategorie.map((k) => k.pojedyncza.toLowerCase()).join(", ") + "." : null].filter(Boolean).join(" ");
  const stanTekst = { R: "Pracuje", S: "Czeka na zdarzenie", D: "Czeka na dysk", Z: "Zakończony", T: "Wstrzymany", I: "Bezczynny" }[p.stan];
  const grupaLink = linkGrupy(t.serwer, p.grupa, ctx.st);
  const rodzic = Number.isFinite(p.ppid) ? znajdzProcesPoPid(ctx.st, p.ppid) : null;
  const przycisk = zywy && mozeZakonczyc(p) ? przyciskProcesu(p, ctx, false, "szczegoly|" + t.id + "|akcja", { tekst: "Zakończ proces", maly: false, wSiatce: false, wariant: ryzyko.poziom === "niskie" ? null : "przycisk-niebezpieczny" }) : null;
  return szkieletSzczegolow(t, {
    ctx, kicker: "Proces", h1: tekstLub(p.nazwa, "proces"), okruszek: tekstLub(p.nazwa, "proces") + " (PID " + p.pid + ")", lead, uwaga: z ? z.uwaga : null,
    plakietka: kategorie.length ? plakietka(kategorie[0].poziom, kategorie[0].pojedyncza) : null,
    skrot: kartaSkrotu([
      ["PID", String(p.pid)], ["Użytkownik", tekstLub(p.uzytkownik, null)], ["Stan", stanTekst || null, OPISY.stany.proces[p.stan]],
      ["Działa od", p.od ? (wiekOd(p.od) || "krótko") : null], ["Pamięć RAM", bajty(p.pamiec_b)], ["Swap", Number(p.swap_b) > 0 ? bajty(p.swap_b) : null],
      ["CPU teraz", procent(p.cpu_proc)], ["CPU średnio 10 min", procent(p.cpu_10min_proc)], ["Wątki", Number.isFinite(p.watki) ? String(p.watki) : null],
    ]),
    akcja: zywy ? panelAkcji(mozeZakonczyc(p)
      ? { zdanie: "Możesz zakończyć ten proces. Najpierw system poprosi go o zamknięcie, a jeśli po 10 sekundach nadal działa, wymusi zakończenie.", ryzyko, cofniecie: "Nie. Zakończonego procesu nie da się przywrócić, a jego niezapisane dane przepadną.", przycisk, blokadaNapraw: ctx.blokada }
      : { blokada: tekstLub(p.blokada, "Tego procesu nie można zakończyć z tej strony."), zamiast: p.blokada_rodzaj === "sesja-aktywna" ? "Zakończ sesję w aplikacji Claude." : (p.blokada_rodzaj === "stan-d" ? "Sprawdź dysk i zamontowane udziały sieciowe." : null) }) : null,
    sekcje: [
      sekcjaSzczegolow("polecenie", "Polecenie uruchomienia", h("pre", { klasa: "blok-polecenia" }, tekstLub(p.polecenie_pelne, tekstLub(p.polecenie, "Polecenie nie jest znane."))),
        h("p", { klasa: "k-maly" }, "Hasła i klucze w poleceniu są zasłonięte znakami •••.")),
      p.powod ? sekcjaSzczegolow("powod", "Dlaczego jest na liście", h("p", null, p.powod)) : null,
      sekcjaSzczegolow("skutek", "Co się stanie po zakończeniu", h("p", null, tekstLub(p.skutek, ryzyko.powod))),
      nadrzedny && zombieZPotomkiem.length ? sekcjaSzczegolow("zombie", "Zakończone procesy, które czekają na ten program",
        h("p", null, "Ten proces jest programem nadrzędnym dla " + ilosc(zombieZPotomkiem.length, "zakończonego procesu", "zakończonych procesów", "zakończonych procesów") + " (" + zombieZPotomkiem.map((x) => tekstLub(x.nazwa, "?") + ", PID " + x.pid).join("; ") + "). Wpisy znikną dopiero po zakończeniu tego programu.")) : null,
      p.porzadek && typeof p.porzadek === "object" ? sekcjaSzczegolow("sesja-procesu", "Sesja i grupa", faktySzczegolow([
        ["Grupa", tekstLub(p.porzadek.nazwa, null), OPISY.kolumny.porzadek.grupa], ["Stan grupy", STANY_GRUP[p.porzadek.stan] ? STANY_GRUP[p.porzadek.stan][1] : null, OPISY.stanyGrup[p.porzadek.stan] || null],
        ["Sesja Claude", tekstLub(p.porzadek.sesja, null), "Sesja Claude, do której należy grupa tego procesu."], ["Stan sesji", STANY_SESJI_CLAUDE[p.porzadek.stan_sesji] ? STANY_SESJI_CLAUDE[p.porzadek.stan_sesji][1] : null, OPISY.stanySesjiClaude[p.porzadek.stan_sesji] || null],
      ]), h("p", { klasa: "k-maly" }, linkStrzalka("Porządek procesów i sesji", adresObszaru(t.serwer, "procesy")))) : null,
      sekcjaSzczegolow("gdzie", "Gdzie działa", faktySzczegolow([
        ["Należy do", grupaLink ? h("a", { href: grupaLink.adres }, etykietaGrupy(p.grupa)) : (etykietaGrupy(p.grupa) || null), p.grupa ? "Pełna nazwa grupy: " + p.grupa : null],
        ["Katalog roboczy", p.katalog_roboczy ? elementSciezki(t.serwer, p.katalog_roboczy, { etykieta: "katalog roboczy procesu", klucz: "proces" }) : null],
        ["Program nadrzędny", Number.isFinite(p.ppid) ? (rodzic && rodzic.start !== undefined ? h("a", { href: adresProcesu(t.serwer, rodzic) }, tekstLub(rodzic.nazwa, "proces") + " (PID " + p.ppid + ")") : tekstLub(p.rodzic_nazwa, "proces") + " (PID " + p.ppid + ")") : null, OPISY.procesy.nadrzedny],
        ["Procesy potomne", Number.isFinite(p.potomne) ? String(p.potomne) : null],
        ["Uruchomiony", p.od ? dataGodzina(p.od) : null],
      ]) || pustyKomunikat("Brak danych o miejscu działania.", "info")),
    ],
    powiazane: [grupaLink, rodzic && rodzic.start !== undefined ? { tekst: "Program nadrzędny: " + rodzic.nazwa, adres: adresProcesu(t.serwer, rodzic) } : null,
      kategorie.length ? { tekst: "Procesy wymagające uwagi", adres: adresObszaru(t.serwer, "procesy") } : null,
      { tekst: "Największe procesy", adres: adresObszaru(t.serwer, "pamiec", "procesy") },
      ...alarmyElementu(t.serwer, ctx.st, (a) => a.obszar === "proces" && a.cel === p.pid)],
  });
}

const OPISY_WYNIKU_USLUGI = {
  success: "zakończyła się bez błędu", "exit-code": "program usługi zakończył pracę z błędem", signal: "program usługi został nagle przerwany (sygnał)",
  "core-dump": "program usługi przerwał pracę z powodu wewnętrznego błędu", timeout: "uruchomienie albo zatrzymanie trwało za długo", watchdog: "program usługi przestał odpowiadać, więc system go wyłączył",
  "start-limit-hit": "usługa była uruchamiana zbyt często", "oom-kill": "system zamknął program usługi z braku pamięci", resources: "system nie mógł przygotować zasobów do startu",
};

function panelUslugi(u, ctx) {
  const akcje = KOLEJNOSC_DZIALAN_USLUG.filter((a) => akcjeUslugi(u).includes(a));
  const blokady = blokadyUslugi(u);
  const ograniczenia = KOLEJNOSC_DZIALAN_USLUG.filter((a) => blokady[a]).map((a) => ({ tekst: DZIALANIA_USLUG[a].tekst, powod: blokady[a] }));
  if (!akcje.length) return panelAkcji({ blokada: "Z tej strony nie można teraz nic zmienić w tej usłudze.", ograniczenia });
  const zdanie = u.stan === "dziala" ? "Usługa działa. Przed każdą zmianą zobaczysz, co z niej wyniknie." : "Usługa nie działa. Przed każdą zmianą zobaczysz, co z niej wyniknie.";
  return panelAkcji({ zdanie, przyciski: akcje.map((a, i) => przyciskDzialaniaUslugi(u, a, ctx, { duzy: true, glowny: i === 0 })), blokadaNapraw: ctx.blokada, ograniczenia });
}

export function widokUsluga(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  let u = uslugi(ctx.st).find((x) => x.jednostka === t.id);
  const z = u ? null : zniknal(t, "Wróć do listy usług");
  if (u) zapamietajWidziany(t, u); else if (z.ostatni) u = z.ostatni.obiekt;
  if (!u) return szkieletSzczegolow(t, { ctx, kicker: "Usługa", h1: t.id, lead: null, uwaga: z.uwaga, sekcje: [] });
  const m = STANY_USLUG[u.stan] || ["neutralna", String(u.stan)];
  const grupa = grupyPamieci(ctx.st).find((g) => g.nazwa === u.jednostka);
  const procesy = tablica(grupa && grupa.procesy_lista).filter((p) => p && typeof p === "object");
  const stanZdanie = u.stan === "dziala" ? zKropka("Działa od " + (wiekOd(u.od) || "chwili")) : (u.stan === "awaria" ? "Nie działa: zatrzymała się z błędem." : OPISY.stany.usluga[u.stan] || "");
  return szkieletSzczegolow(t, {
    ctx, kicker: "Usługa", h1: u.jednostka, lead: [tekstLub(u.opis_prosty || u.opis, null), stanZdanie].filter(Boolean).join(". ").replace(/\.\./g, "."), uwaga: z ? z.uwaga : null,
    plakietka: plakietka(m[0], m[1], OPISY.stany.usluga[u.stan] || null),
    skrot: kartaSkrotu([
      ["Stan", m[1]], ["Od kiedy", u.od ? dataGodzina(u.od) : null], ["Główny proces (PID)", Number.isFinite(u.pid) ? String(u.pid) : null],
      ["Pamięć", bajty(u.pamiec_b)], ["Restarty automatyczne", Number.isFinite(u.restarty) ? String(u.restarty) : null, OPISY.kolumny.uslugi.restarty],
      ["Uruchamiana przy starcie", ETYKIETY_PLIKU_USLUGI[u.plik_jednostki] || (u.autostart === true ? "tak" : (u.autostart === false ? "nie" : null))],
      ["Zarządzanie stąd", Object.keys(blokadyUslugi(u)).some((a) => ["zatrzymaj-usluge", "restart-uslugi", "wylacz-usluge-przy-starcie"].includes(a)) ? "ograniczone (usługa chroniona)" : "pełne"],
      ["Projekt", nazwaProjektu(u.projekt), OPISY.kolumny.uslugi.projekt], ["Ważność", WAZNOSCI[u.waznosc] ? WAZNOSCI[u.waznosc].haslo : null, OPISY.kolumny.uslugi.waznosc],
    ]),
    akcja: z ? null : panelUslugi(u, ctx),
    sekcje: [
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
        ["Wyzwalacze", wyzwalaczeUslugi(t.serwer, ctx.st, u)],
        ["Rodzaj usługi", u.typ === "oneshot" ? "jednorazowa (wykonuje zadanie i kończy pracę)" : u.typ ? "działa stale" : null],
        ["Ponowne uruchomienie po błędzie", { no: "nie", always: "zawsze", "on-failure": "po błędzie", "on-abnormal": "po nieprawidłowym zakończeniu", "on-abort": "po przerwaniu", "on-watchdog": "po braku odpowiedzi" }[u.restart_polityka] || tekstLub(u.restart_polityka, null)],
      ])) : null,
      procesy.length ? sekcjaSzczegolow("procesy-uslugi", "Procesy usługi", h("ul", { klasa: "powiazane" }, procesy.map((p) => h("li", { klucz: "pu|" + p.pid }, h("a", { href: adresProcesu(t.serwer, p) }, tekstLub(p.nazwa, "proces") + " (PID " + p.pid + ")", h("span", { klasa: "k-maly" }, bajty(p.pamiec_b) || "—")))))) : null,
      sciezkaPoprawna(u.sciezka_jednostki) || sciezkaPoprawna(u.katalog_roboczy) ? sekcjaSzczegolow("pliki-uslugi", "Pliki usługi", faktySzczegolow([
        ["Plik jednostki", sciezkaPoprawna(u.sciezka_jednostki) ? elementSciezki(t.serwer, u.sciezka_jednostki, { rodzaj: "plik", etykieta: "plik jednostki", klucz: "usluga-plik" }) : null],
        ["Katalog roboczy", sciezkaPoprawna(u.katalog_roboczy) ? elementSciezki(t.serwer, u.katalog_roboczy, { etykieta: "katalog roboczy usługi", klucz: "usluga-katalog" }) : null],
      ])) : null,
      sekcjaDziennikaUslugi(ctx, u),
    ],
    powiazane: [grupa ? { tekst: "Grupa pamięci usługi", adres: adresGrupy(t.serwer, grupa) } : null, ...powiazaniaUslugi(t.serwer, ctx.st, u), { tekst: "Wszystkie usługi", adres: adresObszaru(t.serwer, "uslugi") },
      ...alarmyElementu(t.serwer, ctx.st, (a) => (a.obszar === "usluga" || a.obszar === "powiadomienie") && a.cel === u.jednostka)],
  });
}

export function widokKontener(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  let c = kontenery(ctx.st).find((x) => x.nazwa === t.id);
  const z = c ? null : zniknal(t, "Wróć do listy kontenerów");
  if (c) zapamietajWidziany(t, c); else if (z.ostatni) c = z.ostatni.obiekt;
  if (!c) return szkieletSzczegolow(t, { ctx, kicker: "Kontener", h1: t.id, lead: null, uwaga: z.uwaga, sekcje: [] });
  const grupa = grupyPamieci(ctx.st).find((g) => g.nazwa === "kontener " + c.nazwa || g.nazwa === "maszyna " + c.nazwa);
  const procesy = tablica(grupa && grupa.procesy_lista).filter((p) => p && typeof p === "object");
  const wszystkie = wszystkieProcesy(ctx.st);
  const glowny = Array.from(wszystkie.values()).find((p) => p.rola === "glowny-kontenera" && p.grupa === "kontener " + c.nazwa) || null;
  const leadStanu = c.stan === "dziala" ? zKropka("Działa od " + (wiekOd(c.od) || "chwili")) : (zlyKodKontenera(c) ? "Zatrzymał się z błędem." : OPISY.stany.kontener[c.stan] || "");
  return szkieletSzczegolow(t, {
    ctx, kicker: "Kontener", h1: c.nazwa, lead: leadStanu, uwaga: z ? z.uwaga : null, plakietka: plakietkaStanuKontenera(c),
    skrot: kartaSkrotu([
      ["Stan", (STANY_KONTENEROW[c.stan] || ["", String(c.stan)])[1]], ["Kontrola działania", c.zdrowie ? (ZDROWIE_KONTENEROW[c.zdrowie] || ["", c.zdrowie])[1] : "brak"],
      ["Od kiedy", c.od ? dataGodzina(c.od) : null], ["Pamięć", bajty(c.pamiec_b)], ["Ponowne starty", Number.isFinite(c.restarty) ? String(c.restarty) : null],
      ["Kod wyjścia", Number.isFinite(c.kod_wyjscia) ? String(c.kod_wyjscia) : null, OPISY.kolumny.kontenery.kod], ["Projekt", tekstLub(c.projekt, null)],
    ]),
    akcja: z ? null : panelAkcji(panelKontenera(c, ctx)),
    sekcje: [
      sekcjaSzczegolow("obraz", "Obraz i polecenie", faktySzczegolow([["Obraz", tekstLub(c.obraz, null), OPISY.kolumny.kontenery.obraz, "mono"], ["Polecenie", tekstLub(c.polecenie, null), null, "mono"], ["Utworzony", c.utworzono ? dataGodzina(c.utworzono) : null]]) || pustyKomunikat("Brak danych o obrazie.", "info")),
      sekcjaSzczegolow("porty", "Porty", tablica(c.porty).length ? h("ul", { klasa: "probki" }, tablica(c.porty).map((p) => h("li", { klasa: "pigulka-roli mono", klucz: "port|" + p }, String(p)))) : h("p", { klasa: "przyciszone" }, "Kontener nie wystawia portów.")),
      c.restart_polityka ? sekcjaSzczegolow("polityka", "Ponowne uruchamianie", h("p", null, { no: "Docker nie uruchamia tego kontenera ponownie sam.", always: "Docker zawsze uruchamia ten kontener ponownie, także po restarcie serwera.", "unless-stopped": "Docker uruchamia ten kontener ponownie, chyba że ktoś zatrzymał go ręcznie.", "on-failure": "Docker uruchamia ten kontener ponownie tylko po zakończeniu z błędem." }[c.restart_polityka] || "Ustawienie: " + c.restart_polityka)) : null,
      c.blad || c.oom ? sekcjaSzczegolow("blad", "Ostatni błąd", c.oom ? h("p", null, "System zamknął program kontenera z braku pamięci.") : null, c.blad ? h("pre", { klasa: "blok-polecenia" }, c.blad) : null) : null,
      procesy.length ? sekcjaSzczegolow("procesy-kontenera", "Procesy kontenera", h("ul", { klasa: "powiazane" }, procesy.map((p) => h("li", { klucz: "pk|" + p.pid }, h("a", { href: adresProcesu(t.serwer, p) }, tekstLub(p.nazwa, "proces") + " (PID " + p.pid + ")", h("span", { klasa: "k-maly" }, bajty(p.pamiec_b) || "—")))))) : null,
      sekcjaMontowanKontenera(ctx, c),
      sekcjaDziennikaKontenera(ctx, c),
    ],
    powiazane: [grupa ? { tekst: "Grupa pamięci kontenera", adres: adresGrupy(t.serwer, grupa) } : null, glowny ? { tekst: "Główny proces: " + glowny.nazwa, adres: adresProcesu(t.serwer, glowny) } : null,
      { tekst: "Wszystkie kontenery", adres: adresObszaru(t.serwer, "kontenery") }, ...alarmyElementu(t.serwer, ctx.st, (a) => a.obszar === "kontener" && a.cel === c.nazwa)],
  });
}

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
    h("pre", { klasa: "blok-polecenia", klucz: "maszyna|polecenie" }, "sudo danaco-srodowisko --zadanie " + tekstLub(x.sesja, "danaco-diagnostic") + " " + nazwaStrefy + " " + polecenie + " 'polecenie'"),
    h("p", { klasa: "k-maly" }, "Wyniki pracy pobierzesz przyciskiem „Pobierz wyniki” albo poleceniem danaco-srodowisko --zadanie " + tekstLub(x.sesja, "danaco-diagnostic") + " " + nazwaStrefy + " pobierz <ścieżki> --do <katalog>."));
}

export function widokMaszyna(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  const i = t.id.lastIndexOf("-");
  const nazwaStrefy = i > 0 ? t.id.slice(0, i) : t.id;
  const gniazdo = i > 0 ? t.id.slice(i + 1) : "";
  const strefa = strefy(ctx.st).find((x) => x.strefa === nazwaStrefy);
  let x = strefa ? maszynyStrefy(strefa).find((m) => String(m.gniazdo) === gniazdo) : null;
  const z = x ? null : zniknal(t, "Wróć do listy maszyn");
  if (x) zapamietajWidziany(t, x); else if (z.ostatni) x = z.ostatni.obiekt;
  const h1 = "Strefa " + nazwaStrefy + ", gniazdo " + gniazdo;
  if (!x) return szkieletSzczegolow(t, { ctx, kicker: "Maszyna wirtualna", h1, lead: null, uwaga: z.uwaga, sekcje: [] });
  const ms0 = STANY_MASZYN[x.stan] || ["info", String(x.stan)];
  const s0 = strefa || { strefa: nazwaStrefy };
  return szkieletSzczegolow(t, {
    ctx, kicker: "Maszyna wirtualna", h1, lead: x.podejrzenie_zawieszenia ? "Diagnostyka podejrzewa, że maszyna się zawiesiła albo została porzucona." : OPISY.stany.maszyna[x.stan] || null,
    uwaga: z ? z.uwaga : null, plakietka: x.podejrzenie_zawieszenia ? plakietka("krytyczne", "Nie odpowiada") : plakietka(ms0[0], ms0[1]),
    skrot: kartaSkrotu([
      ["Stan", ms0[1]], ["Czy odpowiada", x.stan === "zatrzymana" ? null : (x.podejrzenie_zawieszenia ? "nie" : "tak")], ["Sesja", tekstLub(x.sesja, null)],
      ["Uruchomił", tekstLub(x.wlasciciel, null)], ["Rola", tekstLub(x.rola, null)], ["Od kiedy", x.od ? dataGodzina(x.od) : null],
      ["Trwa", Number.isFinite(x.trwa_s) ? wiek(x.trwa_s) : null], ["Bezczynna", Number.isFinite(x.bezczynna_s) ? wiek(x.bezczynna_s) : null],
    ]),
    akcja: z ? null : panelMaszyny(s0, x, ctx),
    sekcje: [
      x.powod_podejrzenia ? sekcjaSzczegolow("zawieszenie", "Dlaczego podejrzewamy zawieszenie", h("p", null, x.powod_podejrzenia)) : null,
      x.uruchomiona_stad ? sekcjaPracyWMaszynie(nazwaStrefy, x) : null,
      strefa ? sekcjaSzczegolow("strefa", "Strefa " + nazwaStrefy, faktySzczegolow([["Gniazda", liczba(strefa.gniazda, 0), OPISY.maszynyStrefa.gniazda], ["Wolne miejsce", Number.isFinite(strefa.wolne_gb) ? liczba(strefa.wolne_gb, 1) + " GB" : null, OPISY.maszynyStrefa.wolne], ["W kolejce", liczba(strefa.kolejka, 0), OPISY.maszynyStrefa.kolejka],
        ["Katalog strefy", sciezkaPoprawna(strefa.katalog) ? elementSciezki(t.serwer, strefa.katalog, { etykieta: "katalog strefy " + nazwaStrefy, klucz: "maszyna-strefa" }) : null, OPISY.maszynyStrefa.katalog]])) : null,
    ],
    powiazane: [{ tekst: "Wszystkie maszyny", adres: adresObszaru(t.serwer, "maszyny") }, ...alarmyElementu(t.serwer, ctx.st, (a) => a.obszar === "maszyna" && a.cel && a.cel.strefa === nazwaStrefy && String(a.cel.gniazdo) === gniazdo)],
  });
}

export function widokSesja(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  if (!/^\d+-\d+$/.test(t.id)) return widokSesjiZapisanej(t, ctx);
  let x = sesjeClaude(ctx.st).find((s1) => s1.pid + "-" + s1.start === t.id);
  const z = x ? null : zniknal(t, "Wróć do listy sesji");
  if (x) zapamietajWidziany(t, x); else if (z.ostatni) x = z.ostatni.obiekt;
  if (!x) return szkieletSzczegolow(t, { ctx, kicker: "Sesja Claude", h1: "Sesja " + t.id.split("-")[0], lead: null, uwaga: z.uwaga, sekcje: [] });
  const p = procesSesji(x);
  const r = wierszSesjiClaude(t.serwer, null, x);
  const nowaAkcja = tablica(x.akcje).includes(AKCJA_ZAKONCZ_SESJE);
  const wUzyciu = x.blokada_rodzaj === "sesja-aktywna";
  const mozna = nowaAkcja || mozeZakonczyc(p);
  const rodzaj = RODZAJE_SESJI_CLAUDE[r.kategoria] || RODZAJE_SESJI_CLAUDE.inne;
  const przycisk = nowaAkcja ? przyciskiSesjiClaude(r, { duze: true, bezKatalogu: true })
    : przyciskProcesu(p, ctx, false, "sesja|" + t.id + "|akcja", { tekst: "Zakończ sesję", maly: false, wSiatce: false, wariant: "przycisk-niebezpieczny" });
  return szkieletSzczegolow(t, {
    ctx, kicker: "Sesja Claude", h1: tekstSesjiClaude(x.nazwa) || nazwaSesji(x), lead: rodzaj.opis, uwaga: z ? z.uwaga : null,
    plakietka: wUzyciu ? plakietka("info", "W użyciu") : null,
    skrot: kartaSkrotu([
      ["Konto", tekstLub(x.konto, null)], ["Rodzaj", tekstRodzajuSesji(r), rodzaj.opis], ["Wersja", tekstLub(x.wersja, null)],
      ["Działa od", x.od ? dataGodzina(x.od) : null], ["Ostatnia aktywność", x.ostatnia_aktywnosc ? dataGodzina(x.ostatnia_aktywnosc) : "brak śladów"],
      ["Pamięć", bajty(x.pamiec_b)], ["CPU", procent(x.cpu_proc)], ["Podprocesy", Number.isFinite(x.podprocesy) ? String(x.podprocesy) : null], ["PID", String(x.pid)],
    ]),
    akcja: z ? null : panelAkcji(!mozna
      ? { blokada: tekstLub(x.blokada, "Tej sesji nie można zakończyć z tej strony."), zamiast: "Zakończ ją w aplikacji Claude." }
      : {
        zdanie: wUzyciu ? "Sesja jest w użyciu: niedawno trwała w niej praca. Możesz ją mimo to zakończyć po wpisaniu słowa „zakończ”." : "Możesz zakończyć proces tej sesji. Rozmowę można później wznowić z zapisu.",
        ryzyko: wUzyciu ? { poziom: "wysokie", powod: "Zakończenie przerwie pracę, która właśnie trwa w sesji." } : ryzykoProcesu(p),
        cofniecie: "Częściowo: proces się zakończy, ale rozmowa zostaje zapisana na dysku.", przycisk, blokadaNapraw: ctx.blokada,
      }),
    sekcje: [
      r.cel ? sekcjaSzczegolow("cel", "Cel sesji", h("p", null, r.cel)) : null,
      sekcjaSzczegolow("katalog", "Katalog roboczy", h("pre", { klasa: "blok-polecenia" }, tekstLub(x.katalog_roboczy, "nieznany"))),
      x.skutek && mozna ? sekcjaSzczegolow("skutek", "Co się stanie po zakończeniu", h("p", null, x.skutek)) : null,
    ],
    powiazane: [
      typeof x.identyfikator === "string" && x.identyfikator ? { tekst: "Opis i przebieg rozmowy", adres: adresSesjiZapisanej(t.serwer, x.identyfikator) } : null,
      { tekst: "Proces sesji", adres: adresProcesu(t.serwer, x) }, { tekst: "Wszystkie sesje", adres: adresObszaru(t.serwer, "sesje") },
    ],
  });
}

export function widokAlarm(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  let a = alarmyPosortowane(ctx.st).find((x) => idAlarmu(x) === t.id);
  const z = a ? null : zniknal(t, "Wróć do alarmów");
  if (a) zapamietajWidziany(t, a); else if (z.ostatni) a = z.ostatni.obiekt;
  if (!a) return szkieletSzczegolow(t, { ctx, kicker: "Alarm", h1: "Alarm", lead: null, uwaga: z ? komunikat("info", "Ten alarm już nie występuje — problem minął albo zmienił poziom.", linkStrzalka("Wróć do alarmów", adresObszaru(t.serwer, "alarmy"))) : null, sekcje: [] });
  const element = adresElementuAlarmu(t.serwer, a, ctx.st);
  const poziom = POZIOM_PLAKIETKI[a.poziom] || "neutralna";
  return szkieletSzczegolow(t, {
    ctx, kicker: "Alarm", h1: tekstLub(a.tekst, "Alarm"), h1Dlugi: true, okruszek: "Alarm: " + (ETYKIETY_ALARMOW[a.poziom] || "").toLowerCase(),
    lead: typeof a.rada === "string" && a.rada ? "Co zrobić: " + a.rada : null, uwaga: z ? komunikat("info", "Ten alarm już nie występuje — problem minął albo zmienił poziom. Poniżej ostatnio widziane dane.", linkStrzalka("Wróć do alarmów", adresObszaru(t.serwer, "alarmy"))) : null,
    plakietka: plakietka(poziom, ETYKIETY_ALARMOW[a.poziom] || "Alarm", OPISY.stany.alarm[a.poziom] || null),
    skrot: kartaSkrotu([
      ["Poziom", ETYKIETY_ALARMOW[a.poziom] || null, OPISY.stany.alarm[a.poziom]], ["Dotyczy", OBSZARY_ALARMOW[a.obszar] || tekstLub(a.obszar, null)],
      ["Trwa od", a.od ? dataGodzina(a.od) + " (" + (wiekOd(a.od) || "chwilę") + ")" : null, OPISY.stany.alarmCzas],
      ["Wyciszony do", wyciszenieAlarmu(a) ? koniecWyciszeniaTekst(a.wyciszony) : null, OPISY.alarmyDzialania.wyciszony],
      ["Element", element ? element.tekst : null],
    ]),
    sekcje: [
      z ? null : alarmyDzialaniaSekcja(a, t.serwer, ctx.st),
      element ? sekcjaSzczegolow("element", "Element, którego dotyczy", h("p", null, "Szczegóły, przyczynę i dostępne naprawy znajdziesz na jego stronie."), linkStrzalka(element.tekst, element.adres)) : null,
      sekcjaSzczegolow("poziomy", "Co znaczy ten poziom", h("p", null, OPISY.stany.alarm[a.poziom] || "Poziom alarmu nie jest znany.")),
    ],
    powiazane: [element, { tekst: "Wszystkie alarmy " + t.serwer, adres: adresObszaru(t.serwer, "alarmy") }],
  });
}

export function widokGrupa(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  let g = grupyPamieci(ctx.st).find((x) => x.rodzaj + ":" + x.nazwa === t.id);
  const z = g ? null : zniknal(t, "Wróć do grup pamięci");
  if (g) zapamietajWidziany(t, g); else if (z.ostatni) g = z.ostatni.obiekt;
  const nazwa = t.id.slice(t.id.indexOf(":") + 1);
  if (!g) return szkieletSzczegolow(t, { ctx, kicker: "Grupa pamięci", h1: nazwa, lead: null, uwaga: z.uwaga, sekcje: [] });
  const razem = liczbaLub(pobierz(ctx.st, "pamiec", "razem_b"), 0);
  const procesy = tablica(g.procesy_lista).filter((p) => p && typeof p === "object");
  const link = linkGrupy(t.serwer, g.nazwa, ctx.st);
  return szkieletSzczegolow(t, {
    ctx, kicker: "Grupa pamięci", h1: tekstLub(g.nazwa, nazwa), lead: OPISY.stany.rodzajGrupy[g.rodzaj] || OPISY.stany.rodzajGrupy.inne, uwaga: z ? z.uwaga : null,
    plakietka: g.uwaga ? plakietka("uwaga", "Do przejrzenia") : null,
    skrot: kartaSkrotu([
      ["Rodzaj", ETYKIETY_RODZAJU_GRUPY[g.rodzaj] || null], ["Pamięć", bajty(g.pamiec_b) ? bajty(g.pamiec_b) + (razem > 0 && Number.isFinite(g.pamiec_b) ? " (" + procent((g.pamiec_b / razem) * 100) + ")" : "") : null],
      ["Na dysku (swap)", bajty(g.swap_b)], ["Procesy", liczba(g.procesy, 0)],
    ]),
    sekcje: [
      g.uwaga ? sekcjaSzczegolow("ocena", "Ocena diagnostyki", h("p", null, g.uwaga)) : sekcjaSzczegolow("ocena", "Ocena diagnostyki", pustyKomunikat("Diagnostyka nie widzi nic niepokojącego w tej grupie: jej pamięć wygląda na potrzebną.")),
      sekcjaSzczegolow("procesy-grupy", "Największe procesy grupy", procesy.length
        ? h("ul", { klasa: "powiazane" }, procesy.map((p) => h("li", { klucz: "pg|" + p.pid }, h("a", { href: adresProcesu(t.serwer, p) }, tekstLub(p.nazwa, "proces") + " (PID " + p.pid + ")", h("span", { klasa: "k-maly" }, (bajty(p.pamiec_b) || "—") + (Number(p.swap_b) > 0 ? ", swap " + bajty(p.swap_b) : ""))))))
        : h("p", { klasa: "przyciszone" }, "Usługa nie podała listy procesów tej grupy.")),
    ],
    powiazane: [link && !link.adres.includes("/pamiec/") ? link : null, { tekst: "Wszystkie grupy pamięci", adres: adresObszaru(t.serwer, "pamiec") }],
  });
}
