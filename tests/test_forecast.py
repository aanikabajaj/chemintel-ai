import unittest
from datetime import date

import test_checker  # noqa: F401  (puts src on the path)

from chemintel import forecast


def points(values, start="2021-10"):
    first = forecast.month_index(start)
    return {forecast.month_name(first + i): v for i, v in enumerate(values)}


class ForecastTests(unittest.TestCase):
    def test_seasonal_naive_uses_the_same_month_last_year(self):
        history = list(range(1, 25))
        self.assertEqual(forecast.seasonal_naive(history, 1), 13)
        self.assertEqual(forecast.seasonal_naive(history, 3), 15)

    def test_steady_trend_beats_naive(self):
        for result in forecast.backtest([100.0 + 5 * i for i in range(60)]):
            self.assertGreater(result.skill, 0.5)

    def test_compared_with_the_stronger_naive_forecast(self):
        values = [100.0 + 5 * i for i in range(60)]  # last month beats last year
        for result in forecast.backtest(values):
            self.assertEqual(result.baseline, "naive")

    def test_flat_series_gives_no_improvement(self):
        for result in forecast.backtest([100.0] * 60):
            self.assertIn("does not beat", forecast.accuracy_problems(result)[0])

    def test_backtest_never_sees_the_future(self):
        values = [100.0 + (i % 7) for i in range(60)]
        changed = values[:-1] + [140.0]  # only the last month differs
        series = forecast.clean(values)[0]
        self.assertEqual(forecast.clean(changed)[0][:-1], series[:-1])

    def test_extreme_month_is_replaced_and_not_scored(self):
        series, skipped = forecast.clean([100.0] * 10 + [5000.0, 100.0])
        self.assertEqual((series[10], skipped), (100.0, {10}))

    def test_short_old_or_gappy_data_is_refused(self):
        data = points([100.0] * 60)
        self.assertEqual(forecast.data_problems(data, date(2026, 11, 1)), [])
        self.assertIn("old", forecast.data_problems(data, date(2027, 6, 1))[0])
        for month in ("2023-01", "2023-02", "2023-03"):
            del data[month]
        self.assertIn("gap", forecast.data_problems(data, date(2026, 11, 1))[0])
        self.assertIn("only", forecast.data_problems(points([1.0] * 20), date(2023, 6, 1))[0])


if __name__ == "__main__":
    unittest.main()
