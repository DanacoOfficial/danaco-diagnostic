"""Wyciszanie alarmów, szybkie działania na karcie alarmu, historia minionych alarmów i informacje na Pulpicie w prawdziwej przeglądarce."""

from .pomoce import przegladarka


class TestAlarmowIDzialanWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "alarmy-dzialania.cjs"
