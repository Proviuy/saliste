import datetime as dt
import unittest
from refresh_exchange import validate,select_quote

TODAY=dt.date(2026,12,24)
OLD={"base":"USD","quote":"UYU","rate":41.363,"date":"2026-12-23","source":"BCU"}

class TestExchange(unittest.TestCase):
    def test_updates_valid_new_quote(self):
        self.assertEqual(select_quote(OLD,{**OLD,"date":"2026-12-24","rate":42},TODAY)["rate"],42)
    def test_keeps_latest_on_older_quote(self):
        self.assertEqual(select_quote(OLD,{**OLD,"date":"2026-12-22","rate":40},TODAY),OLD)
    def test_rejects_invalid(self):
        for value in [0,-1,True,"41.3",float("nan"),float("inf")]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                validate({**OLD,"rate":value},TODAY)
        for patch in [{"quote":"ARS"},{"base":"EUR"},{"date":"2026-12-25"},{"date":"wrong"}]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                validate({**OLD,**patch},TODAY)

if __name__=="__main__":unittest.main()
