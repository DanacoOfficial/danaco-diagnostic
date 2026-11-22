// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { bajty, ilosc, ms, odniesienie, wiek } from "../../common/formatting.js";
import { adresPomocy, adresPulpitu } from "../../common/routes.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { obszarZPakietuLubBrak } from "../alerts/area-load.js";

/* ---------- Kosz: ocena kafla i ładowanie rendering z pakietu „obszary” (README); widok (`trash-view.js`) leży w pakiecie, a „Brak strony” zostaje w programie głównym ---------- */
export function ocenaObszaruKosz(ctx) {
  const k = ctx.st.kosz;
  if (!k || typeof k !== "object" || k.dostepne === false) return { poziom: "neutralna", fakt: "Brak danych o koszu" };
  const za = ms(k.nastepne_czyszczenie);
  return { poziom: "info", fakt: (bajty(k.rozmiar_b) || "—") + (Number.isFinite(k.wpisy) ? ", " + ilosc(k.wpisy, "pozycja", "pozycje", "pozycji") : "") + (za !== null && za > odniesienie() ? ", czyszczenie za " + wiek((za - odniesienie()) / 1000) : "") };
}

export function trescKosz(ctx) { return obszarZPakietuLubBrak(ctx, "trashAreaContent", "Kosz", "kosz", "Kosz jest dostępny, gdy strona ma połączenie z usługą diagnostyki."); }

export function widokBrak(t, zdanie) {
  return {
    tytul: "Nie ma takiej strony", kicker: "Błąd adresu", h1: "Nie ma takiej strony",
    lead: zdanie || "Adres nie prowadzi do żadnej strony tego pulpitu. Mógł się zmienić albo zawierać literówkę.",
    akcjePasma: [linkStrzalka("Pulpit", adresPulpitu()), linkStrzalka("Pomoc", adresPomocy())],
    tresc: [],
  };
}
