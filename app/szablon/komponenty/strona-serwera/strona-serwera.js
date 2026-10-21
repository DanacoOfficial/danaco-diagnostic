import { bajty, bajtyCzesci, godzina, liczba, liczbaLub, pierwszaWielka, pobierz, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru } from "../../wspolne/trasy.js";
import { progi, stopien } from "../../wspolne/oceny.js";
import { plakietka, plakietkaOceny } from "../plakietka/plakietka.js";
import { wstega } from "../wstega/wstega.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { blok } from "../blok/blok.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { ocenaProcesora } from "../procesor/procesor.js";
import { ocenaPamieci, ocenaSwapu } from "../pamiec/pamiec.js";
import { dyskiPosortowane } from "../dyski/dyski.js";
import { punktyGodziny } from "../wykres/wykres.js";
import { OBSZARY, ocenyObszarow } from "../../wspolne/rejestr-obszarow.js";
import { kontekstSerwera, uwagiOStanieSerwera, werdykt } from "../../wspolne/serwery.js";
import { akcjeSerwera } from "../serwery-dodawanie/serwery-dodawanie.js";
import { SERVER_GROUPS, routes } from "../../wspolne/route-registry.js";
import { tileGroup } from "../tile-group/tile-group.js";

/* ---------- Strona serwera ---------- */
/* Grupy kafelków z rejestru tras (grupa obszaru); obszar bez grupy trafia do „Inne”. */
function grupyObszarow() {
  return SERVER_GROUPS.map((g) => ({ id: g.id, label: g.label })).concat([{ id: "inne", label: "Inne" }]);
}

function kafelkiObszarow(serwer, oceny) {
  return OBSZARY.map((o) => {
    const trasa = routes["area:" + o.id];
    const oc = oceny[o.id];
    return { id: o.id, title: o.tytul, state: oc.poziom, fact: oc.fakt, href: adresObszaru(serwer, o.id), group: (trasa && trasa.group) || "inne" };
  });
}

function zdanieWerdyktu(w, ctx) {
  if (ctx.niedostepny) return tekstLub(ctx.wpis && ctx.wpis.powod, "Serwer nie odpowiada.");
  const najwazniejszy = alarmyPosortowane(ctx.st)[0];
  if (w.poziom === "ok") return "Wszystko działa, jak powinno. Nie ma żadnych alarmów.";
  return (najwazniejszy && najwazniejszy.poziom !== "informacja" ? tekstLub(najwazniejszy.tekst, "") + " " : "") + pierwszaWielka(w.opis) + ".";
}

export function widokSerwer(t) {
  const ctx = kontekstSerwera(t.serwer);
  const w = werdykt(ctx.wpis, ctx.st);
  const st = ctx.st;
  const akcje = akcjeSerwera(t.serwer);
  const baza = {
    tytul: t.serwer, kicker: "Serwer", h1: t.serwer, plakietka: plakietka(w.poziom, w.tekst), lead: zdanieWerdyktu(w, ctx),
    actions: akcje.actions,
    skrot: kartaSkrotu([
      ["System", st && typeof st.system === "string" ? st.system : null],
      ["Jądro", st && typeof st.jadro === "string" ? st.jadro : null],
      ["Działa od", st && st.rozruch ? (wiekOd(st.rozruch) || "krótko") : null],
      [ctx.niedostepny ? "Ostatni pomiar" : "Pomiar z", st && st.zebrano ? godzina(st.zebrano, true) : null],
    ]),
  };
  if (!st) return Object.assign(baza, { tresc: [akcje.notice, h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(ctx))] });
  const oceny = ocenyObszarow(ctx);
  const pr = progi();
  const pam = st.pamiec && typeof st.pamiec === "object" ? st.pamiec : {};
  const dysk = dyskiPosortowane(st)[0] || null;
  const czDost = bajtyCzesci(pam.dostepne_b);
  const czSwap = bajtyCzesci(pam.swap_uzyte_b);
  const pozCpu = ocenaProcesora(st) || "ok";
  const pozPam = ocenaPamieci(pam) || "ok";
  const pozSwap = ocenaSwapu(st) || "ok";
  const pozDysk = dysk ? (stopien(dysk.uzycie_proc, pr.dysk_proc) || "ok") : "ok";
  const punkty = punktyGodziny(st);
  const alarmy = alarmyPosortowane(st);
  return Object.assign(baza, {
    statystyki: [
      { etykieta: "Procesor", wartosc: liczba(pobierz(st, "procesor", "uzycie_proc"), 0), jednostka: "%", adres: adresObszaru(t.serwer, "procesor"), plakietka: pozCpu === "ok" ? null : plakietkaOceny(pozCpu), kontekst: "zajęte", opis: OPISY.karta.procesor },
      { etykieta: "Pamięć dostępna", wartosc: czDost && czDost.wartosc, jednostka: czDost && czDost.jednostka, kontekst: "z " + (bajty(pam.razem_b) || "—"), adres: adresObszaru(t.serwer, "pamiec"), plakietka: pozPam === "ok" ? null : plakietkaOceny(pozPam), opis: OPISY.zasoby.ramDostepna },
      liczbaLub(pam.swap_razem_b, 0) > 0
        ? { etykieta: "Swap zajęty", wartosc: czSwap && czSwap.wartosc, jednostka: czSwap && czSwap.jednostka, kontekst: "z " + bajty(pam.swap_razem_b), adres: adresObszaru(t.serwer, "pamiec", "swap"), plakietka: pozSwap === "ok" ? null : plakietkaOceny(pozSwap), opis: OPISY.karta.swap }
        : { etykieta: "Swap", wartosc: "Brak", slowna: true, adres: adresObszaru(t.serwer, "pamiec"), opis: "Ten serwer nie ma pamięci zapasowej na dysku (swap)." },
      { etykieta: "Najpełniejszy dysk", wartosc: dysk ? liczba(dysk.uzycie_proc, 0) : null, jednostka: dysk ? "%" : null, kontekst: dysk ? tekstLub(dysk.punkt, "") : null, adres: adresObszaru(t.serwer, "dyski"), plakietka: pozDysk === "ok" ? null : plakietkaOceny(pozDysk), opis: OPISY.karta.dysk },
    ],
    tresc: [
      akcje.notice,
      h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(ctx)),
      blok({ klucz: "godzina", kicker: "Ostatnia godzina", tytul: "Procesor minuta po minucie", klasaTytulu: "k-tytul-karty", link: { tekst: "Cała ostatnia godzina", adres: adresObszaru(t.serwer, "trend") } },
        punkty.length ? h("div", null, wstega(punkty, t.serwer, "wstega|" + t.serwer), h("span", { klasa: "wstega-podpis" }, h("span", null, godzina(punkty[0].t) || "—"), h("span", null, "słupek to minuta, wysokość to zajęcie procesora"), h("span", null, "teraz")))
          : pustyKomunikat("Usługa zbiera dane. Wstęga pojawi się po kilku minutach pracy.", "info")),
      blok({ klucz: "alarmy-serwera", kicker: "Alarmy", tytul: alarmy.length ? "Najważniejsze alarmy" : "Alarmy", klasaTytulu: "k-tytul-karty", link: alarmy.length ? { tekst: "Wszystkie alarmy (" + alarmy.length + ")", adres: adresObszaru(t.serwer, "alarmy") } : null },
        alarmy.length ? h("ul", { klasa: "alarmy", klucz: "alarmy-serwera-lista" }, alarmy.slice(0, 3).map((a, i) => kartaAlarmu(a, t.serwer, st, { pozycja: i }))) : pustyKomunikat("Brak alarmów. Diagnostyka nie widzi żadnego problemu na tym serwerze.")),
      blok({ klucz: "obszary-serwera", kicker: "Obszary", tytul: "Co sprawdzić na serwerze", klasaTytulu: "k-tytul-karty" },
        tileGroup({ key: "obszary-" + t.serwer, label: "Obszary serwera " + t.serwer, groups: grupyObszarow(), tiles: kafelkiObszarow(t.serwer, oceny) })),
    ],
  });
}
