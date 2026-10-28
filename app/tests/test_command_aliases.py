"""Dawna nazwa podpolecenia usługi: jednostka systemd z danaco-config uruchamia `danaco-diagnostic usluga`."""

import unittest

from danaco_diagnostic import __main__ as program


class TestCommandAliases(unittest.TestCase):
    def test_legacy_service_name_runs_service(self):
        argumenty = program.zbuduj_parser().parse_args(["usluga"])
        self.assertIs(program.POLECENIA[argumenty.polecenie], program.POLECENIA["serve"])

    def test_serve_runs_service(self):
        argumenty = program.zbuduj_parser().parse_args(["serve"])
        self.assertIs(program.POLECENIA[argumenty.polecenie], program.polecenie_usluga)


if __name__ == "__main__":
    unittest.main()
