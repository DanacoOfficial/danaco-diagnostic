import { h } from "../../wspolne/drzewo-dom.js";

// Odświeżenie widoku przerysowuje stronę co kilka sekund, więc stan otwarcia trzymamy poza drzewem DOM.
const otwarteBloki = new Set();

const zamkniete = new Set();

export function rozwijanyBlok(klucz, tytul, tresc, domyslnieOtwarty) {
  const otwarty = otwarteBloki.has(klucz) || (domyslnieOtwarty === true && !zamkniete.has(klucz));
  return h("details", {
    klasa: "rozwijany-blok", klucz, open: otwarty ? true : null,
    ontoggle: (e) => {
      if (e.currentTarget.open) {
        otwarteBloki.add(klucz);
        zamkniete.delete(klucz);
      } else {
        otwarteBloki.delete(klucz);
        zamkniete.add(klucz);
      }
    },
  }, h("summary", null, tytul), h("div", { klasa: "rozwijany-blok-tresc" }, tresc));
}
