// Podział scenariuszy między równoległe procesy jednego pliku: każdy proces przechodzi tę samą listę, a scenariusz wykonuje
// ten, który pierwszy założy jego znacznik we wspólnym katalogu DANACO_KOLEJKA (mkdir jest niepodzielny). Bez zmiennej
// proces wykonuje wszystkie scenariusze. Proces, który padnie przed pętlą, nie zabiera żadnego scenariusza pozostałym.
const fs = require("fs");
const path = require("path");

function przejmij(nazwa) {
  const katalog = process.env.DANACO_KOLEJKA;
  if (!katalog) return true;
  try {
    fs.mkdirSync(path.join(katalog, nazwa));
    return true;
  } catch (blad) {
    if (blad.code === "EEXIST") return false;
    throw blad;
  }
}

module.exports = { przejmij };
