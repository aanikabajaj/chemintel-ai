"""Simple monthly forecasts, rolling-origin backtests and eligibility rules."""

from dataclasses import dataclass
from math import cos, sin, tau
from datetime import date
from statistics import mean, median

try:
    from sklearn.ensemble import RandomForestRegressor
except ImportError:  # allow quote-checking and non-ML tools without scikit-learn installed
    RandomForestRegressor = None

HORIZONS = (1, 2, 3)
FIRST_WINDOW = 36   # months of history before the first test forecast
HOLDOUT = 12        # latest months, never used to choose a model
MIN_POINTS = 60
MAX_GAP = 2
MAX_AGE_MONTHS = 3
SKILL = 0.05        # required error reduction against the best naive model
COVERAGE = (0.70, 0.90)


def naive(history, h):
    return history[-1]


def seasonal_naive(history, h):
    return history[-12 + h - 1]


def drift(history, h):
    return history[-1] + h * (history[-1] - history[0]) / (len(history) - 1)


def seasonal_trend(history, h):
    """Same month last year, moved by the change in the average between the last two years."""
    if len(history) < 24:
        return history[-1]
    return history[-12 + h - 1] + mean(history[-12:]) - mean(history[-24:-12])


def _smooth(history, alpha, beta, damping):
    """Exponential smoothing; returns (squared error, level, trend)."""
    level, trend, error = history[0], 0.0, 0.0
    for value in history[1:]:
        expected = level + damping * trend
        error += (value - expected) ** 2
        new_level = expected + alpha * (value - expected)
        trend = beta * (new_level - level) + (1 - beta) * damping * trend
        level = new_level
    return error, level, trend


def smoothing(history, h):
    grid = [i / 20 for i in range(1, 21)]
    _, level, _ = min(_smooth(history, a, 0.0, 0.0) for a in grid)
    return level


def damped_trend(history, h):
    grid = [i / 10 for i in range(1, 11)]
    _, level, trend = min(_smooth(history, a, b, 0.9) for a in grid for b in grid)
    return level + trend * sum(0.9 ** i for i in range(1, h + 1))


def _ml_features(history, h):
    """Lag, rolling-level and calendar features; only past observations are used."""
    lags = [history[-lag] for lag in (1, 2, 3, 6, 12)]
    means = [mean(history[-window:]) for window in (3, 6, 12)]
    target_month = (len(history) + h - 1) % 12
    season = tau * target_month / 12
    return lags + means + [sin(season), cos(season)]


def random_forest(history, h):
    """Small supervised ML model for an experimental, univariate monthly series.

    A model is fitted only to rolling-origin examples inside the supplied history.
    It is a candidate to be judged against the naive baselines, never a guaranteed
    forecast. Requires scikit-learn and at least 24 months of history.
    """
    if RandomForestRegressor is None or len(history) < 24:
        return seasonal_naive(history, h)
    features, targets = [], []
    for origin in range(12, len(history) - h + 1):
        features.append(_ml_features(history[:origin], h))
        targets.append(history[origin + h - 1])
    if len(targets) < 12:
        return seasonal_naive(history, h)
    model = RandomForestRegressor(n_estimators=80, max_depth=3, min_samples_leaf=2,
                                  max_features=0.8, random_state=17, n_jobs=1)
    model.fit(features, targets)
    return float(model.predict([_ml_features(history, h)])[0])


def _context_features(contexts, origin):
    """Summarize only context observations available before an origin month."""
    features = []
    for name in sorted(contexts):
        history = contexts[name][:origin]
        known = [(index, value) for index, value in enumerate(history) if value is not None]
        if not known:
            return None
        last_index, last_value = known[-1]
        age = origin - last_index - 1
        features.extend([last_value])
        for window in (3, 12):
            recent = [value for index, value in known if index >= origin - window]
            features.append(mean(recent) if recent else last_value)
        features.append(age)
    return features


def random_forest_with_context(history, h, contexts):
    """ML forecast with optional, past-only monthly supply/demand/economic features."""
    if RandomForestRegressor is None or len(history) < 24 or not contexts:
        return random_forest(history, h)
    features, targets = [], []
    for origin in range(12, len(history) - h + 1):
        extra = _context_features(contexts, origin)
        if extra is None:
            continue
        features.append(_ml_features(history[:origin], h) + extra)
        targets.append(history[origin + h - 1])
    current = _context_features(contexts, len(history))
    if len(targets) < 12 or current is None:
        return random_forest(history, h)
    model = RandomForestRegressor(n_estimators=60, max_depth=4, min_samples_leaf=2,
                                  max_features=0.8, random_state=23, n_jobs=1)
    model.fit(features, targets)
    return float(model.predict([_ml_features(history, h) + current])[0])


NAIVE = {"naive": naive, "seasonal naive": seasonal_naive}
CANDIDATES = {"drift": drift, "smoothing": smoothing, "damped trend": damped_trend,
              "seasonal trend": seasonal_trend}
if RandomForestRegressor is not None:
    CANDIDATES["random forest (ML)"] = random_forest
MODELS = {**NAIVE, **CANDIDATES}


def month_index(period: str) -> int:
    year, month = map(int, period.split("-"))
    return year * 12 + month - 1


def month_name(index: int) -> str:
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def monthly(points: dict):
    """points maps 'YYYY-MM' to a value. Missing months become None."""
    first, last = month_index(min(points)), month_index(max(points))
    return [points.get(month_name(i)) for i in range(first, last + 1)]


def clean(values):
    """Fill gaps and replace extreme months, using only earlier months.

    Returns (series for the models, positions that must not be scored).
    """
    series, skipped = [], set()
    for i, value in enumerate(values):
        typical = median(series[-12:]) if len(series) >= 6 else None
        if value is None:
            series.append(series[-1])
            skipped.add(i)
        elif typical and not typical / 3 <= value <= typical * 3:
            series.append(typical)
            skipped.add(i)
        else:
            series.append(value)
    return series, skipped


def _errors(series, skipped, model, h, targets):
    """(actual, forecast) pairs, each forecast made h months before its target."""
    return [(series[t], model(series[:t - h + 1], h)) for t in targets if t not in skipped]


def _mae(pairs):
    return mean(abs(a - f) for a, f in pairs)


def _quantile(ordered, q):
    position = q * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (position - low) * (ordered[high] - ordered[low])


@dataclass
class Horizon:
    h: int
    model: str
    baseline: str
    mae: float
    baseline_mae: float
    coverage: float
    tested: int
    forecast: float
    low: float
    high: float

    @property
    def skill(self) -> float:
        return 1 - self.mae / self.baseline_mae if self.baseline_mae else 0.0


def backtest(values, exogenous=None):
    series, skipped = clean(values)
    split = len(series) - HOLDOUT
    models = dict(MODELS)
    candidates = dict(CANDIDATES)
    if exogenous and RandomForestRegressor is not None:
        def with_context(history, horizon):
            past_context = {name: values[:len(history)] for name, values in exogenous.items()}
            return random_forest_with_context(history, horizon, past_context)
        models["random forest + context (ML)"] = with_context
        candidates["random forest + context (ML)"] = with_context
    results = []
    for h in HORIZONS:
        select = range(FIRST_WINDOW + h - 1, split)
        predictions = {}

        def pairs(name, model, targets):
            found = []
            for target in targets:
                if target in skipped:
                    continue
                key = (name, target)
                if key not in predictions:
                    history = series[:target - h + 1]
                    predictions[key] = (series[target], model(history, h))
                found.append(predictions[key])
            return found

        scores = {n: _mae(pairs(n, m, select)) for n, m in models.items()}
        model = min(candidates, key=scores.get)
        baseline = min(NAIVE, key=lambda name: scores[name])
        # 80% range from relative errors in the selection period
        ratios = sorted(a / f for a, f in pairs(model, models[model], select))
        low, high = _quantile(ratios, 0.10), _quantile(ratios, 0.90)
        test = pairs(model, models[model], range(split, len(series)))
        baseline_test = pairs(baseline, NAIVE[baseline], range(split, len(series)))
        point = models[model](series, h)
        results.append(Horizon(
            h, model, baseline, _mae(test), _mae(baseline_test),
            mean(f * low <= a <= f * high for a, f in test), len(test),
            point, point * low, point * high))
    return results


def data_problems(points: dict, today: date) -> list[str]:
    values = monthly(points)
    problems = []
    if len(points) < MIN_POINTS:
        problems.append(f"only {len(points)} months (needs {MIN_POINTS})")
    gap = longest = 0
    for value in values:
        gap = gap + 1 if value is None else 0
        longest = max(longest, gap)
    if longest > MAX_GAP:
        problems.append(f"gap of {longest} months")
    age = today.year * 12 + today.month - 1 - month_index(max(points))
    if age > MAX_AGE_MONTHS:
        problems.append(f"latest data is {age} months old (limit {MAX_AGE_MONTHS})")
    return problems


def accuracy_problems(result: Horizon) -> list[str]:
    problems = []
    if result.skill < SKILL:
        problems.append("does not beat the naive forecast by 5%")
    if not COVERAGE[0] <= result.coverage <= COVERAGE[1]:
        problems.append(f"80% range held {result.coverage:.0%} of actuals")
    return problems
