/* ---------- Spis obszarów serwera bez DOM (testy w node): grupy zgodne z menu A′ (Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie), nazwy z menu, strony scalone ----------
   Grupa obszaru wynika z rejestru tras: `group` trasy (Sprzęt, System, Łączność, Bezpieczeństwo) albo zakładka „Utrzymanie” (Alarmy, Naprawy, Dzienniki, Kopie zapasowe).
   Obszary z innych zakładek menu, które na serwerze są zwykłymi stronami obszaru, mają stałe miejsce: Kosz — Utrzymanie, Sesje — System, Witryny Caddy — Łączność.
   Strony scalone w menu (`menuInto`: Agenci i konta modelu w Sesjach, Naprawy w Centrum napraw) nie mają własnej pozycji; ich stan zapala pozycję strony, do której należą. */
import { SERVER_GROUPS, TOPICS, routes, topicOfState } from "../../wspolne/route-registry.js";
import { TILE_STATE_ORDER } from "../../wspolne/tile-group-model.js";

/* Nadtytuł (kicker) strony = nazwa zakładki A′ z rejestru tras: według stanu trasy (`app.trasa`) albo identyfikatora trasy (np. „dashboard”, „server”, „area:alarmy”). */
function nazwaZakladki(idZakladki) {
  const zakladka = TOPICS.find((t) => t.id === idZakladki);
  return zakladka ? zakladka.label : "";
}

export function nadtytulStanu(stan) {
  return nazwaZakladki(topicOfState(stan));
}

export function nadtytulTrasy(idTrasy) {
  const trasa = routes[idTrasy];
  return trasa ? nazwaZakladki(trasa.topic) : "";
}

export const OBSZARY_GRUPY = SERVER_GROUPS.concat([{ id: "maintenance", label: "Utrzymanie" }]);
const OBSZARY_GRUPY_STALE = { kosz: "maintenance", sesje: "system", witryny: "connectivity" };

export function grupaObszaru(idObszaru) {
  const trasa = routes["area:" + idObszaru];
  if (!trasa) return "system";
  if (trasa.group) return trasa.group;
  if (trasa.topic === "maintenance") return "maintenance";
  return OBSZARY_GRUPY_STALE[idObszaru] || "system";
}

/* Nazwa pozycji w menu (np. „Naprawy” dla Centrum napraw, „Sesje” dla Sesji Claude); bez nazwy w menu — tytuł obszaru. */
export function nazwaObszaruWMenu(idObszaru, tytul) {
  const trasa = routes["area:" + idObszaru];
  return (trasa && trasa.menu && trasa.menu.label) || tytul;
}

/* Obszar scalony z pozycją innego obszaru (Naprawy w Centrum napraw): nie ma własnej pozycji. Obszar scalony ze stroną spoza obszarów serwera (Sesje → „Sesje i podagenci”) zostaje pozycją spisu. */
export function obszarScalony(idObszaru) {
  const trasa = routes["area:" + idObszaru];
  return !!trasa && typeof trasa.menuInto === "string" && trasa.menuInto.startsWith("area:");
}

/* Obszary scalone z danym obszarem (jego strony pomocnicze w menu). */
export function obszaryScalone(idObszaru) {
  return Object.values(routes).filter((trasa) => trasa.areaId && trasa.menuInto === "area:" + idObszaru).map((trasa) => trasa.areaId);
}

function kolejnoscWGrupie(idObszaru) {
  const trasa = routes["area:" + idObszaru];
  const order = trasa && trasa.menu && Number.isFinite(trasa.menu.order) ? trasa.menu.order : 99;
  return order + (trasa && !trasa.group && trasa.topic !== "maintenance" ? 100 : 0);
}

/* Pozycje spisu: grupy w kolejności menu, w grupie obszary według `menu.order`; obszary scalone pomijane. `ids` to obszary w kolejności rejestru. */
export function grupySpisuObszarow(ids) {
  return OBSZARY_GRUPY.map((grupa) => ({
    id: grupa.id, label: grupa.label,
    obszary: ids.filter((id) => !obszarScalony(id) && grupaObszaru(id) === grupa.id).sort((a, b) => kolejnoscWGrupie(a) - kolejnoscWGrupie(b)),
  })).filter((grupa) => grupa.obszary.length);
}

/* Gorszy z dwóch stanów oceny (reakcja → uwaga → informacja → w normie → bez oceny). */
export function gorszyStan(a, b) {
  const rank = (stan) => { const i = TILE_STATE_ORDER.indexOf(stan); return i < 0 ? TILE_STATE_ORDER.length : i; };
  return rank(a) <= rank(b) ? a : b;
}

/* Kafelki obszarów dla `tileGroup`: jeden na pozycję menu; stan strony scalonej podnosi stan pozycji, a jej opis dopisuje się, gdy to ona jest gorsza. */
export function kafelkiObszarowSerwera(obszary, oceny, adres) {
  return obszary.filter((o) => !obszarScalony(o.id)).map((o) => {
    let stan = oceny[o.id].poziom;
    let fakt = oceny[o.id].fakt;
    for (const scalony of obszaryScalone(o.id)) {
      const ocena = oceny[scalony];
      if (!ocena || gorszyStan(stan, ocena.poziom) === stan) continue;
      stan = ocena.poziom;
      fakt = ocena.fakt;
    }
    return { id: o.id, title: nazwaObszaruWMenu(o.id, o.tytul), state: stan, fact: fakt, href: adres(o.id), group: grupaObszaru(o.id) };
  });
}
