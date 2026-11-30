// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";

// Odświeżenie widoku przerysowuje stronę co kilka sekund, więc stan otwarcia trzymamy poza drzewem DOM.
const otwarteBloki = new Set();

const zamkniete = new Set();

export function rozwijanyBlok(klucz, tytul, tresc, domyslnieOtwarty) {
  const otwarty = otwarteBloki.has(klucz) || (domyslnieOtwarty === true && !zamkniete.has(klucz));
  return h("details", {
    klasa: "expandable-block", klucz, open: otwarty ? true : null,
    ontoggle: (e) => {
      if (e.currentTarget.open) {
        otwarteBloki.add(klucz);
        zamkniete.delete(klucz);
      } else {
        otwarteBloki.delete(klucz);
        zamkniete.add(klucz);
      }
    },
  }, h("summary", null, tytul), h("div", { klasa: "expandable-block-tresc" }, tresc));
}
