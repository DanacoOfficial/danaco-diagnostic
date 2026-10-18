import { bajty, bajtyCzesci, godzina, liczba, liczbaLub, pierwszaWielka, pobierz, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresPulpitu } from "../../wspolne/trasy.js";
import { progi, stopien } from "../../wspolne/oceny.js";
import { plakietka, plakietkaOceny } from "../plakietka/plakietka.js";
import { wstega } from "../wstega/wstega.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { blok } from "../blok/blok.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { plakietkaObszaru } from "../../wspolne/dla-obszarow.js";
import { ocenaProcesora } from "../procesor/procesor.js";
import { ocenaPamieci, ocenaSwapu } from "../pamiec/pamiec.js";
import { dyskiPosortowane } from "../dyski/dyski.js";
import { punktyGodziny } from "../wykres/wykres.js";
import { OBSZARY, ocenyObszarow } from "../../wspolne/rejestr-obszarow.js";
import { kontekstSerwera, uwagiOStanieSerwera, werdykt } from "../../wspolne/serwery.js";
import { akcjeSerwera } from "../serwery-dodawanie/serwery-dodawanie.js";

/* ---------- Strona serwera ---------- */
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
  const okr = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: t.serwer }];
  const baza = {
    tytul: t.serwer, okruszki: okr, nadtytul: "Serwer", h1: t.serwer, plakietka: plakietka(w.poziom, w.tekst), wstep: zdanieWerdyktu(w, ctx),
    akcjePasma: akcjeSerwera(t.serwer),
    skrot: kartaSkrotu([
      ["System", st && typeof st.system === "string" ? st.system : null],
      ["Jądro", st && typeof st.jadro === "string" ? st.jadro : null],
      ["Działa od", st && st.rozruch ? (wiekOd(st.rozruch) || "krótko") : null],
      [ctx.niedostepny ? "Ostatni pomiar" : "Pomiar z", st && st.zebrano ? godzina(st.zebrano, true) : null],
    ]),
  };
  if (!st) return Object.assign(baza, { tresc: [h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(ctx))] });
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
        ? { etykieta: "Pamięć zapasowa zajęta", wartosc: czSwap && czSwap.wartosc, jednostka: czSwap && czSwap.jednostka, kontekst: "z " + bajty(pam.swap_razem_b), adres: adresObszaru(t.serwer, "pamiec", "swap"), plakietka: pozSwap === "ok" ? null : plakietkaOceny(pozSwap), opis: OPISY.karta.swap }
        : { etykieta: "Pamięć zapasowa (swap)", wartosc: "Brak", slowna: true, adres: adresObszaru(t.serwer, "pamiec"), opis: "Ten serwer nie ma pamięci zapasowej na dysku (swap)." },
      { etykieta: "Najbardziej zapełniony dysk", wartosc: dysk ? liczba(dysk.uzycie_proc, 0) : null, jednostka: dysk ? "%" : null, kontekst: dysk ? tekstLub(dysk.punkt, "") : null, adres: adresObszaru(t.serwer, "dyski"), plakietka: pozDysk === "ok" ? null : plakietkaOceny(pozDysk), opis: OPISY.karta.dysk },
    ],
    tresc: [
      h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(ctx)),
      blok({ klucz: "godzina", nadtytul: "Ostatnia godzina", tytul: "Procesor minuta po minucie", klasaTytulu: "k-tytul-karty", link: { tekst: "Cała ostatnia godzina", adres: adresObszaru(t.serwer, "trend") } },
        punkty.length ? h("div", null, wstega(punkty, t.serwer, "wstega|" + t.serwer), h("span", { klasa: "wstega-podpis" }, h("span", null, godzina(punkty[0].t) || "—"), h("span", null, "słupek to minuta, wysokość to zajęcie procesora"), h("span", null, "teraz")))
          : pustyKomunikat("Usługa zbiera dane. Wstęga pojawi się po kilku minutach pracy.", "info")),
      blok({ klucz: "alarmy-serwera", nadtytul: "Alarmy", tytul: alarmy.length ? "Najważniejsze alarmy" : "Alarmy", klasaTytulu: "k-tytul-karty", link: alarmy.length ? { tekst: "Wszystkie alarmy (" + alarmy.length + ")", adres: adresObszaru(t.serwer, "alarmy") } : null },
        alarmy.length ? h("ul", { klasa: "alarmy", klucz: "alarmy-serwera-lista" }, alarmy.slice(0, 3).map((a, i) => kartaAlarmu(a, t.serwer, st, { pozycja: i }))) : pustyKomunikat("Brak alarmów. Diagnostyka nie widzi żadnego problemu na tym serwerze.")),
      blok({ klucz: "obszary-serwera", nadtytul: "Obszary", tytul: "Co sprawdzić na serwerze", klasaTytulu: "k-tytul-karty" },
        h("ul", { klasa: "kafelek-lista-obszarow", klucz: "kafelki-obszarow" }, OBSZARY.map((o) => {
          const oc = oceny[o.id];
          return h("li", { klucz: "kafelek-obszaru|" + o.id, klasa: "kafelek-li" }, h("a", { klasa: ["kafelek", oc.poziom === "uwaga" || oc.poziom === "krytyczne" ? "kafelek-" + oc.poziom : null], href: adresObszaru(t.serwer, o.id) },
            h("div", { klasa: "kafelek-gora" }, plakietkaObszaru(oc), ikona("szewron-podwojny", "szewron kafelek-szewron")),
            h("h3", { klasa: "k-tytul-karty" }, o.tytul),
            h("p", { klasa: "k-maly" }, oc.fakt)));
        }))),
    ],
  });
}
