// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { przyciskAkcji } from "../button/button.js";
import { potwierdzAkcje } from "../confirm-adapter/confirm-adapter.js";
import { bulkAfter } from "../alerts/area-bulk.js";
import { kontekstNaprawy, krokiPoNaprawie, planNaprawy } from "./repair-actions-model.js";

/* ---------- Naprawy z karty alarmu (pakiet na żądanie „repairs”): „Przygotuj naprawę” otwiera zwykłe okno naprawy ----------
   Każda naprawa przechodzi przygotuj → potwierdzenie → wykonaj; okno pokazuje dokładne polecenie, kontrole skutku, cofnięcie i ryzyko z usługi.
   Co zaproponować, wylicza model (`repair-actions-model.js`); tu są przyciski, pobieranie odczytów wyboru i otwarcie okna. */
const ODSWIEZANIE_WYBORU_MS = 60000;

/* Kontekst naprawy z krokami po niej: `dalej` (konteksty dla `potwierdzAkcje`: każdy krok przechodzi to samo potwierdzenie) i `nastepne` (przyciski w dawnym oknie, do którego adapter
   przekazuje czynność z hasłem Danaco Official, dopóki `confirm` nie zbiera hasła w adapterze). */
function kontekst(serwer, akcja, cel, dodatkowe) {
  const kroki = krokiPoNaprawie(akcja, dodatkowe);
  const nastepne = (dane) => kroki(dane).map((k) => ({ tekst: k.tekst, opis: "Otwiera okno potwierdzenia kolejnej naprawy.", dziala: () => potwierdzAkcje(kontekst(serwer, k.akcja, k.cel)) }));
  return Object.assign(kontekstNaprawy(serwer, akcja, cel, nastepne), { poSukcesie: bulkAfter, dalej: (dane) => kroki(dane).map((k) => kontekst(serwer, k.akcja, k.cel)) });
}

function otworz(serwer, akcja, cel, dodatkowe) {
  potwierdzAkcje(kontekst(serwer, akcja, cel, dodatkowe));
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
