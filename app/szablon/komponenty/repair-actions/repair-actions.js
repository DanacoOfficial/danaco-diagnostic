import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { kontekstNaprawy, krokiPoNaprawie, planNaprawy } from "./repair-actions-model.js";

/* ---------- Naprawy z karty alarmu (pakiet na żądanie „repairs”): „Przygotuj naprawę” otwiera zwykłe okno naprawy ----------
   Każda naprawa przechodzi przygotuj → potwierdzenie → wykonaj; okno pokazuje dokładne polecenie, kontrole skutku, cofnięcie i ryzyko z usługi.
   Co zaproponować, wylicza model (`repair-actions-model.js`); tu są przyciski, pobieranie odczytów wyboru i otwarcie okna. */
const ODSWIEZANIE_WYBORU_MS = 60000;

function otworz(serwer, akcja, cel, dodatkowe) {
  const nastepne = krokiPoNaprawie(akcja, dodatkowe);
  const kroki = (dane) => nastepne(dane).map((k) => ({ tekst: k.tekst, opis: "Otwiera okno potwierdzenia kolejnej naprawy.", dziala: () => otworz(serwer, k.akcja, k.cel) }));
  otworzOknoAkcji(kontekstNaprawy(serwer, akcja, cel, kroki));
}

/* Odczyt wyboru celu (bez zmian na serwerze): pobierany przy pierwszym rysowaniu karty i potem najwyżej raz na minutę. */
function wybor(serwer, odczyt) {
  const klucz = serwer + "|" + odczyt;
  const w = wpisZarzadzania(klucz);
  if (app.tryb === "na-zywo" && !w.trwa && Date.now() - w.pobrano >= ODSWIEZANIE_WYBORU_MS) pobierzOdczytZarzadzania(serwer, odczyt, {}, klucz);
  return w;
}

export function przyciskiNaprawy(a, nazwa, st, ctx) {
  const plan = planNaprawy(a, nazwa, st, wybor);
  return plan.pozycje.map((p) => {
    const klucz = "naprawa|" + plan.serwer + "|" + a.id + "|" + p.klucz;
    if (p.notatka) return h("span", { klasa: "przyciszone", klucz }, p.notatka);
    return przyciskAkcji({
      klucz, tekst: p.tekst, maly: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: p.tekst,
      opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : p.opis, dziala: () => otworz(plan.serwer, p.akcja, p.cel, p.dodatkowe),
    });
  });
}
