import { app } from "../../wspolne/stale.js";
import { godzina, liczbaLub, pobierz, procent, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresDodawaniaSerwera, adresObszaru, adresSerwera } from "../../wspolne/trasy.js";
import { progi, stopien } from "../../wspolne/oceny.js";
import { plakietka } from "../plakietka/plakietka.js";
import { miernik, poziomMiernika } from "../miernik/miernik.js";
import { wstega } from "../wstega/wstega.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { KOLEJNOSC_ALARMOW, alarmyPosortowane, kartaAlarmu, liczbaAlarmow } from "../alarm/alarm.js";
import { stanSerweraPoNazwie } from "../../wspolne/dla-obszarow.js";
import { ocenaProcesora } from "../procesor/procesor.js";
import { ocenaPamieci } from "../pamiec/pamiec.js";
import { dyskiPosortowane } from "../dyski/dyski.js";
import { liczbaZadanZBledem, sekcjaZadanDostepna } from "../zadania/zadania.js";
import { punktyGodziny } from "../wykres/wykres.js";
import { alarmyDzialaniaInformacje } from "../alarmy-dzialania/alarmy-dzialania.js";
import { liczbaDoZatwierdzenia } from "../centrum-napraw/centrum-napraw-ladowanie.js";
import { stanHistoriiNapraw, tabelaNapraw, wpisyHistoriiNapraw } from "../historia-napraw/historia-napraw.js";
import { kolejnoscSerwerow, kontekstSerwera, opisSystemu, werdykt } from "../../wspolne/serwery.js";
import { kafelekStron } from "../strony/strony.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";

/* ---------- Pulpit ---------- */
function miniMiernik(nazwa, wartoscTekst, wartosc, poziom, opis) {
  return h("span", { klasa: "kafelek-mini-miernik", opis },
    h("span", { klasa: "kafelek-mini-miernik-gora" }, h("span", { klasa: "k-etykieta" }, nazwa), h("span", { klasa: "kafelek-mini-miernik-wartosc" }, wartoscTekst || "—")),
    miernik({ wartosc: liczbaLub(wartosc, 0), poziom: poziomMiernika(poziom), etykieta: nazwa + " " + (wartoscTekst || "brak danych") }));
}

function kafelekSerwera(nazwa) {
  const ctx = kontekstSerwera(nazwa);
  const st = ctx.st;
  const w = werdykt(ctx.wpis, st);
  const pr = progi();
  let mierniki = null;
  let wstegaWezel = null;
  let zadaniaWezel = null;
  if (st) {
    const pam = st.pamiec && typeof st.pamiec === "object" ? st.pamiec : {};
    const razem = liczbaLub(pam.razem_b, 0);
    const uzycie = razem > 0 && Number.isFinite(pam.uzyte_b) ? (pam.uzyte_b / razem) * 100 : null;
    const swapProc = liczbaLub(pam.swap_razem_b, 0) > 0 ? (liczbaLub(pam.swap_uzyte_b, 0) / pam.swap_razem_b) * 100 : null;
    const swapNieznany = pam.dostepne === false || !Number.isFinite(pam.swap_razem_b);
    const dysk = dyskiPosortowane(st)[0] || null;
    mierniki = h("div", { klasa: "kafelek-mierniki" },
      miniMiernik("Procesor", procent(pobierz(st, "procesor", "uzycie_proc"), 0), pobierz(st, "procesor", "uzycie_proc"), ocenaProcesora(st), OPISY.karta.procesor),
      miniMiernik("Pamięć", procent(uzycie, 0), uzycie, ocenaPamieci(pam), OPISY.karta.pamiec),
      miniMiernik("Swap", swapProc === null ? (swapNieznany ? null : "brak") : procent(swapProc, 0), swapProc, swapProc === null ? null : stopien(swapProc, pr.swap_proc), swapProc === null && !swapNieznany ? "Ten serwer nie ma pamięci zapasowej na dysku (swap)." : OPISY.karta.swap),
      miniMiernik("Dysk", dysk ? procent(dysk.uzycie_proc, 0) : null, dysk && dysk.uzycie_proc, dysk ? stopien(dysk.uzycie_proc, pr.dysk_proc) : null, dysk ? "Najbardziej zapełniony dysk: " + dysk.punkt + ". " + OPISY.karta.dysk : OPISY.karta.dysk));
    const punkty = punktyGodziny(st);
    wstegaWezel = punkty.length ? h("div", null, wstega(punkty, nazwa, "wstega-mala|" + nazwa, true), h("span", { klasa: "wstega-podpis" }, h("span", null, "Ostatnia godzina"), h("span", null, "teraz"))) : null;
    if (sekcjaZadanDostepna(st)) {
      const zBledem = liczbaZadanZBledem(st);
      zadaniaWezel = h("p", { klasa: ["k-maly", zBledem ? "tekst-krytyczne" : null], klucz: "kafelek-zadania|" + nazwa, opis: OPISY.zadania.kafelek }, "Zadania z błędem: " + zBledem);
    }
  }
  return h("a", {
    klasa: ["kafelek", "kafelek-serwera", w.poziom && "kafelek-" + w.poziom], href: adresSerwera(nazwa), klucz: "kafelek-serwera|" + nazwa,
    "aria-label": "Serwer " + nazwa + ": " + w.tekst + (w.opis ? ", " + w.opis : "") + ". Otwórz serwer.",
  },
    h("div", { klasa: "kafelek-gora" },
      h("div", null, h("h2", { klasa: "k-tytul-karty kafelek-nazwa-serwera" }, ikona("serwer"), nazwa), h("p", { klasa: "k-maly" }, opisSystemu(st) || "Brak danych o systemie"))),
    h("div", null, h("p", { klasa: ["kafelek-werdykt", "tekst-" + w.poziom] }, ikona(w.ikona), w.tekst), h("p", { klasa: "k-maly" }, w.opis)),
    st && ctx.niedostepny ? h("p", { klasa: "kafelek-nieaktualny" }, "Ostatni znany stan z " + (godzina(st.zebrano) || "nieznanej chwili") + ":") : null,
    mierniki, wstegaWezel, zadaniaWezel,
    h("div", { klasa: "kafelek-stopka" }, h("span", { klasa: "kafelek-link-tekst" }, "Otwórz serwer"), ikona("szewron-podwojny", "szewron kafelek-szewron")));
}

function problemyPulpitu() {
  const wynik = [];
  const informacje = [];
  for (const nazwa of kolejnoscSerwerow()) {
    const ctx = kontekstSerwera(nazwa);
    if (ctx.wylaczony) continue;
    if (ctx.niedostepny) {
      wynik.push({ waga: 0, wezel: (i) => h("li", { klasa: "alarm alarm-krytyczny", klucz: "problem|" + nazwa + "|brak", "data-pozycja": String(i) },
        plakietka("krytyczne", "Brak łączności"),
        h("div", { klasa: "alarm-tresc" }, h("p", { klasa: "alarm-tekst" }, tekstLub(ctx.wpis && ctx.wpis.powod, "Serwer " + nazwa + " nie odpowiada.")),
          h("p", { klasa: "alarm-rada" }, h("strong", null, "Co zrobić: "), "Sprawdź, czy serwer działa i czy działa na nim usługa danaco-diagnostic."),
          h("p", { klasa: "alarm-pigulki" }, h("a", { href: adresSerwera(nazwa), klasa: "plakietka-rola" }, nazwa))),
        h("div", { klasa: "alarm-boczne" }, linkStrzalka("Serwer", adresSerwera(nazwa)))) });
      continue;
    }
    for (const a of alarmyPosortowane(ctx.st)) {
      const pozycja = { waga: 1 + (KOLEJNOSC_ALARMOW[a.poziom] === undefined ? 3 : KOLEJNOSC_ALARMOW[a.poziom]), poziom: a.poziom, serwer: nazwa, wezel: (i) => kartaAlarmu(a, nazwa, ctx.st, { zSerwerem: true, pozycja: i }) };
      (a.poziom === "informacja" ? informacje : wynik).push(pozycja);
    }
  }
  const wagi = (a, b) => a.waga - b.waga;
  return { problemy: wynik.sort(wagi), informacje: informacje.sort(wagi) };
}

/* Ostatnie naprawy wszystkich serwerów; odnośnik prowadzi do historii serwera, którego dotyczą wpisy (przy kilku serwerach — do każdego). */
function serweryOstatnichNapraw() {
  const serwery = kolejnoscSerwerow();
  const wpisy = tablica(wpisyHistoriiNapraw());
  const wWpisach = serwery.filter((n) => wpisy.some((w) => w && w.serwer === n));
  return wWpisach.length ? wWpisach : serwery.slice(0, 1);
}

function ostatnieNaprawyPulpitu() {
  if (app.tryb !== "na-zywo") return null;
  const serwery = serweryOstatnichNapraw();
  const link = serwery.length === 1 ? { tekst: "Historia napraw", adres: adresObszaru(serwery[0], "naprawy") } : null;
  return blok({ klucz: "ostatnie-naprawy", kicker: "Dziennik", tytul: "Ostatnie naprawy", link },
    stanHistoriiNapraw() || [
      tabelaNapraw({ id: "tabela-ostatnie-naprawy", start: 0, zSerwerem: true, pusty: "W dzienniku nie ma jeszcze żadnych napraw." }),
      serwery.length > 1 ? h("p", { klasa: "historia-napraw-linki-pulpitu", klucz: "historia-napraw|linki" }, serwery.map((n) => linkStrzalka("Historia napraw " + n, adresObszaru(n, "naprawy"), "naprawy|" + n))) : null,
    ]);
}

export function widokPulpit() {
  const nazwy = kolejnoscSerwerow();
  const werdykty = nazwy.map((n) => ({ n, w: werdykt(pobierz(app.stan, "serwery", n), stanSerweraPoNazwie(n)) }));
  const zle = werdykty.filter((x) => x.w.poziom !== "ok" && x.w.poziom !== "neutralna");
  let lead;
  if (!nazwy.length) lead = "Stan nie zawiera żadnego serwera.";
  else if (!zle.length) {
    const wylaczone = werdykty.filter((x) => x.w.poziom === "neutralna").map((x) => x.n);
    const aktywne = nazwy.length - wylaczone.length;
    const poczatek = aktywne === 1 ? "Serwer działa" : aktywne === 2 ? "Oba serwery działają" : "Wszystkie serwery działają";
    lead = aktywne === 0 ? "Wszystkie serwery są wyłączone." : poczatek + " bez zastrzeżeń." + (wylaczone.length ? " Wyłączone: " + wylaczone.join(", ") + "." : "");
  }
  else lead = zle.map((x) => (x.w.tekst === "Brak łączności" ? "Brak łączności z " + x.n + "." : x.n + " " + x.w.tekst.toLowerCase() + ": " + x.w.opis + ".")).join(" ");
  const kryt = nazwy.reduce((a, n) => a + liczbaAlarmow(stanSerweraPoNazwie(n), "krytyczny"), 0);
  const ost = nazwy.reduce((a, n) => a + liczbaAlarmow(stanSerweraPoNazwie(n), "ostrzezenie"), 0);
  const { problemy, informacje } = problemyPulpitu();
  const serweryProblemow = [...new Set(problemy.map((x) => x.serwer).filter(Boolean))];
  const linkiAlarmow = problemy.length > 5 ? serweryProblemow.map((n) => ({ tekst: "Wszystkie alarmy " + n, adres: adresObszaru(n, "alarmy") })) : [];
  return {
    tytul: null, kicker: "Danaco Group · Infrastruktura", h1: "Stan serwerów", lead, znakWodny: true,
    akcjePasma: moznaZmieniacSerwery() ? [h("a", { klasa: "przycisk przycisk-obrys przycisk-maly", href: adresDodawaniaSerwera(), klucz: "dodaj-serwer" }, ikona("plus"), "Dodaj serwer")] : null,
    skrot: kartaSkrotu([
      ["Stan z", godzina(app.stan.wygenerowano, true)],
      ["Źródło", app.tryb === "na-zywo" ? "na żywo z usługi" : "plik zapisany przez usługę"],
      ["Alarmy krytyczne", String(kryt)],
      ["Ostrzeżenia", String(ost)],
      ["Zadania z błędem", String(nazwy.reduce((suma, n) => suma + liczbaZadanZBledem(stanSerweraPoNazwie(n)), 0))],
      ["Do zatwierdzenia", liczbaDoZatwierdzenia(nazwy)],
    ]),
    tresc: [
      h("div", { klasa: "kafelek-lista-serwerow", klucz: "kafelki-serwerow" }, nazwy.map(kafelekSerwera)),
      h("div", { klasa: "kafelek-lista-stron", klucz: "kafelki-stron" }, kafelekStron()),
      blok({ klucz: "uwaga-pulpit", kicker: "Najważniejsze problemy", tytul: "Co wymaga uwagi", link: linkiAlarmow.length === 1 ? linkiAlarmow[0] : null },
        problemy.length
          ? [h("ul", { klasa: "alarmy", klucz: "problemy" }, problemy.slice(0, 5).map((x, i) => x.wezel(i))),
            linkiAlarmow.length > 1 ? h("p", { klasa: "alarmy-linki", klucz: "linki-alarmow" }, linkiAlarmow.map((l) => linkStrzalka(l.tekst, l.adres, "alarmy|" + l.tekst))) : null]
          : pustyKomunikat((kolejnoscSerwerow().length === 2 ? "Na obu serwerach" : "Na wszystkich serwerach") + " wszystko w porządku. Ostatni pomiar: " + (godzina(app.stan.wygenerowano) || "—") + ".")),
      alarmyDzialaniaInformacje(informacje),
      ostatnieNaprawyPulpitu(),
    ],
  };
}
