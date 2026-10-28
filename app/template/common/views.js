import { app } from "./stale.js";
import { h } from "./dom-tree.js";
import { OPISY } from "./descriptions.js";
import { kolejnoscSerwerow } from "./servers.js";
import { cyklTeraz } from "./communication.js";
import { blok } from "../components/block/block.js";
import { widokBrak } from "../components/trash/trash.js";
import { widokZadanie } from "../components/tasks/tasks.js";
import { widokCelStrony, widokStrony } from "../components/pages/pages.js";
import { widokPulpit } from "../components/pulpit/pulpit.js";
import { widokZPakietuNaZadanie } from "./on-demand-package.js";
import { routeOfState } from "./route-registry.js";
import { widokSerwer } from "../components/server-page/server-page.js";
import { widokObszar } from "../components/area-page/area-page.js";
import { widokAlarm, widokGrupa, widokKontener, widokMaszyna, widokProces, widokSesja, widokUsluga } from "../components/details/details.js";
import { widokPomoc } from "../components/help/help.js";
import { widokProfil } from "../components/profile/profile.js";
import { widokDodajSerwer } from "../components/server-addition/server-addition.js";
import { widokPliki } from "../components/explorer/explorer.js";
import { widokEdycji } from "../components/editor/editor.js";

/* ---------- Router widoków: adres w części # na widok strony ---------- */
function widokLadowania() {
  const trwa = app.tryb === "ladowanie";
  return {
    tytul: null, kicker: "Danaco Group · Infrastruktura", h1: "Stan serwerów", znakWodny: true,
    lead: trwa ? "Łączę się z usługą diagnostyki…" : "Brak danych do pokazania.",
    tresc: trwa
      ? [h("div", { klasa: "tile-lista-serwerow", klucz: "szkielety" }, h("div", { klasa: "tile-szkielet" }), h("div", { klasa: "tile-szkielet" })),
        h("p", { klasa: "loading", rola: "status", klucz: "status" }, h("span", { klasa: "loading-kolko" }), "Łączę się z usługą diagnostyki…")]
      : [blok({ klucz: "brak-danych", tytul: "Brak danych do pokazania", klasaTytulu: "k-tytul-karty" },
        h("p", null, "Ta strona nie ma zapisanego stanu serwerów i nie może połączyć się z usługą diagnostyki. Sprawdź, czy komputer jest połączony z tunelem danaco-vrack."),
        h("button", { type: "button", klasa: "button window-przycisk", onclick: () => cyklTeraz(), opis: OPISY.przyciski.ponow }, "Spróbuj ponownie"))],
  };
}

export function zbudujWidok(t) {
  if (!app.stan) return widokLadowania();
  if (t.serwer && t.widok !== "brak" && !kolejnoscSerwerow().includes(t.serwer)) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  // Listy starzeją się nawzajem: kosz po zmianach w eksploratorze, a lista katalogu po przywróceniu z kosza. Wejście do drugiego widoku wczytuje ją od nowa.
  if (t.widok === "obszar" && t.obszar === "kosz") app.pliki.klucz = null;
  else Object.assign(app.kosz, { klucz: null, komunikat: null, oproznianie: null });
  switch (t.widok) {
    case "pulpit": return widokPulpit();
    case "serwer": return widokSerwer(t);
    case "obszar": return widokObszar(t);
    case "proces": return widokProces(t);
    case "usluga": return widokUsluga(t);
    case "zadanie": return widokZadanie(t);
    case "kontener": return widokKontener(t);
    case "maszyna": return widokMaszyna(t);
    case "sesja": return widokSesja(t);
    case "alarm": return widokAlarm(t);
    case "grupa": return widokGrupa(t);
    // Widoki z pakietów na żądanie (Wydania, Zlecenia, Koszty, Konta modelu, Dostępy, Danaco Config, Drukarka, Odwiedziny, Poczta, Repozytorium konfiguracji) wskazuje rejestr tras:
    // `lazyPackage` (pakiet), `loader` (funkcja widoku w pakiecie) i `intro` (nagłówek do czasu załadowania pakietu).
    case "wydania": case "zlecenia": case "koszty": case "konta-modelu": case "dostepy": case "danaco-config": case "danaco-config-miejsce": case "danaco-config-edycja":
    case "printer": case "scanner": case "odwiedziny": case "odwiedziny-wizyta": case "projekty": case "projekt": case "repozytoria": case "repozytorium": case "activity-log":
    case "ssh-tunnel": case "terminals": case "logowania": case "git": case "git-repo": case "sessions": case "session": case "shared-files":
    case "poczta": case "poczta-konto": case "poczta-domena": case "poczta-skrzynka": case "konfiguracja": case "examples": case "terminal":
    case "platforms": case "platform": case "company-services": case "przywracanie": case "przegladarka": case "sprzedaz": case "analityka": case "chmura": case "chmura-dostawca": {
      const r = routeOfState(t);
      return widokZPakietuNaZadanie(t, r.loader, r.intro, r.lazyPackage);
    }
    case "pomoc": return widokPomoc(t);
    case "profil": return widokProfil();
    case "strony": return widokStrony();
    case "cel-strony": return widokCelStrony(t);
    case "dodaj-serwer": return widokDodajSerwer();
    case "pliki": return widokPliki(t);
    case "edycja": return widokEdycji(t);
    default: return widokBrak(t, t.serwer && !kolejnoscSerwerow().includes(t.serwer) ? "Serwera " + t.serwer + " nie ma w danych." : null);
  }
}
