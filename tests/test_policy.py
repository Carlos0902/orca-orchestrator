import unittest

from scripts.routing import choose


def reading(weekly, **usage):
    return {"weekly": weekly, **usage}


class ChoosePolicyTests(unittest.TestCase):
    def test_lower_weekly_wins_regardless_of_session(self):
        self.assertEqual(
            choose({"flash": reading(40, session=90), "helium": reading(50, session=10)}),
            "flash",
        )
        self.assertEqual(
            choose({"flash": reading(50, session=10), "helium": reading(40, session=90)}),
            "helium",
        )

    def test_equal_weekly_prefers_flash(self):
        self.assertEqual(
            choose({"flash": reading(25, session=80), "helium": reading(25, session=10)}),
            "flash",
        )

    def test_fractional_weeks_and_zero_work(self):
        self.assertEqual(
            choose({"flash": reading(12.5), "helium": reading(12.75)}), "flash"
        )
        self.assertEqual(
            choose({"flash": reading(12.75), "helium": reading(12.5)}), "helium"
        )
        zero = reading(0, session=0, monthly=0)
        self.assertEqual(choose({"flash": zero, "helium": reading(0.25)}), "flash")
        self.assertEqual(choose({"flash": reading(0.25), "helium": zero}), "helium")

    def test_exhausted_usage_excludes_provider(self):
        for field in ("session", "monthly"):
            with self.subTest(field=field):
                exhausted = reading(10, **{field: 100})
                other = reading(50)
                self.assertEqual(choose({"flash": exhausted, "helium": other}), "helium")
                self.assertEqual(choose({"flash": other, "helium": exhausted}), "flash")
        with self.assertRaises(ValueError):
            choose({"flash": reading(100), "helium": reading(50, session=100)})

    def test_invalid_weekly_values_are_ineligible(self):
        invalid = [
            {"session": 0, "monthly": 0},
            reading(None),
            reading(float("nan")),
            reading(float("inf")),
            reading(float("-inf")),
            reading(-1),
            reading(101),
        ]
        for bad in invalid:
            with self.subTest(weekly=bad):
                good = reading(50)
                self.assertEqual(choose({"flash": bad, "helium": good}), "helium")
                self.assertEqual(choose({"flash": good, "helium": bad}), "flash")
                with self.assertRaises(ValueError):
                    choose({"flash": bad, "helium": dict(bad)})

    def test_invalid_optional_usage_values_are_ineligible(self):
        invalid = (None, float("nan"), float("inf"), float("-inf"), -1, 101)
        for field in ("session", "monthly"):
            for value in invalid:
                with self.subTest(field=field, value=value):
                    bad = reading(10, **{field: value})
                    good = reading(50)
                    self.assertEqual(choose({"flash": bad, "helium": good}), "helium")
                    self.assertEqual(choose({"flash": good, "helium": bad}), "flash")

    def test_both_unavailable_raises(self):
        cases = [
            {"flash": reading(100), "helium": reading(100)},
            {"flash": reading(10, session=100), "helium": reading(50, monthly=100)},
            {"flash": reading(None), "helium": {"session": 0}},
            {"flash": reading(10, session=None), "helium": reading(20, monthly=101)},
        ]
        for readings in cases:
            with self.subTest(readings=readings):
                with self.assertRaises(ValueError):
                    choose(readings)
