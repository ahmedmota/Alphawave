"""
Unit tests for agent pure functions — no API calls, no database.

Covers:
  - technical._find_col, _local_extrema
  - news._normalise, _deduplicate, _score
  - sentiment._analyse_posts, _momentum
"""
import numpy as np
import pandas as pd
import pytest


# ---------------------------------------------------------------------------
# technical — _find_col
# ---------------------------------------------------------------------------

class TestFindCol:
    def setup_method(self):
        from src.agents.technical import _find_col
        self.fn = _find_col

    def test_exact_prefix_match(self):
        df = pd.DataFrame({"RSI_14": [50.0], "MACD_12_26_9": [0.5]})
        assert self.fn(df, "RSI_14") == "RSI_14"

    def test_prefix_with_suffix(self):
        df = pd.DataFrame({"BBU_20_2.0_2.0": [200.0], "BBL_20_2.0_2.0": [190.0]})
        assert self.fn(df, "BBU_20") == "BBU_20_2.0_2.0"

    def test_returns_none_when_missing(self):
        df = pd.DataFrame({"close": [100.0]})
        assert self.fn(df, "RSI") is None

    def test_empty_dataframe(self):
        df = pd.DataFrame()
        assert self.fn(df, "RSI") is None

    def test_first_match_returned(self):
        df = pd.DataFrame({"SMA_50": [150.0], "SMA_200": [145.0]})
        result = self.fn(df, "SMA_50")
        assert result == "SMA_50"


# ---------------------------------------------------------------------------
# technical — _local_extrema
# ---------------------------------------------------------------------------

class TestLocalExtrema:
    def setup_method(self):
        from src.agents.technical import _local_extrema
        self.fn = _local_extrema

    def test_detects_single_valley(self):
        # V shape: values drop then rise — local min at index 5
        vals = np.array([10, 9, 8, 7, 6, 4, 6, 7, 8, 9, 10, 11, 12], dtype=float)
        min_idx, _ = self.fn(vals, order=3)
        assert 5 in min_idx

    def test_detects_single_peak(self):
        # Inverted V: local max at index 5
        vals = np.array([4, 5, 6, 7, 8, 10, 8, 7, 6, 5, 4, 3, 2], dtype=float)
        _, max_idx = self.fn(vals, order=3)
        assert 5 in max_idx

    def test_returns_numpy_arrays(self):
        vals = np.array([1, 2, 3, 2, 1, 2, 3, 2, 1], dtype=float)
        min_idx, max_idx = self.fn(vals, order=2)
        assert isinstance(min_idx, np.ndarray)
        assert isinstance(max_idx, np.ndarray)

    def test_flat_series_no_extrema(self):
        vals = np.ones(20, dtype=float)
        min_idx, max_idx = self.fn(vals, order=3)
        assert len(min_idx) == 0 or all(min_idx == max_idx)

    def test_support_below_resistance(self):
        # Realistic price-like series with clear S/R
        np.random.seed(42)
        base = np.linspace(100, 110, 50)
        noise = np.sin(np.linspace(0, 8 * np.pi, 50)) * 5
        vals = base + noise
        min_idx, max_idx = self.fn(vals, order=4)
        if len(min_idx) and len(max_idx):
            support = float(np.median(vals[min_idx]))
            resistance = float(np.median(vals[max_idx]))
            assert support < resistance


# ---------------------------------------------------------------------------
# news — _normalise
# ---------------------------------------------------------------------------

class TestNormalise:
    def setup_method(self):
        from src.agents.news import _normalise
        self.fn = _normalise

    def test_lowercases(self):
        assert self.fn("AAPL RISES") == "aapl rises"

    def test_strips_punctuation(self):
        assert self.fn("Apple's Q3 report!") == "apples q3 report"

    def test_truncates_at_80_chars(self):
        long = "a" * 100
        assert len(self.fn(long)) == 80

    def test_keeps_alphanumeric_and_spaces(self):
        result = self.fn("iPhone 15 Pro: +12% sales?")
        assert result == "iphone 15 pro 12 sales"

    def test_empty_string(self):
        assert self.fn("") == ""


# ---------------------------------------------------------------------------
# news — _deduplicate
# ---------------------------------------------------------------------------

class TestDeduplicate:
    def setup_method(self):
        from src.agents.news import _deduplicate
        self.fn = _deduplicate

    def test_removes_exact_duplicates(self):
        headlines = ["AAPL hits record", "AAPL hits record", "TSLA drops 5%"]
        result = self.fn(headlines)
        assert len(result) == 2

    def test_removes_case_variants(self):
        headlines = ["Apple hits record", "APPLE HITS RECORD", "TSLA drops"]
        result = self.fn(headlines)
        assert len(result) == 2

    def test_preserves_order_of_first_occurrence(self):
        headlines = ["A", "B", "A", "C"]
        result = self.fn(headlines)
        assert result == ["A", "B", "C"]

    def test_keeps_distinct_headlines(self):
        headlines = ["AAPL earnings beat", "NVDA record revenue", "MSFT cloud growth"]
        result = self.fn(headlines)
        assert len(result) == 3

    def test_empty_list(self):
        assert self.fn([]) == []


# ---------------------------------------------------------------------------
# news — _score
# ---------------------------------------------------------------------------

class TestScore:
    def setup_method(self):
        from src.agents.news import _score
        self.fn = _score

    def test_empty_returns_zero_count(self):
        result = self.fn([])
        assert result["count"] == 0
        assert result["avg_compound"] == 0.0

    def test_positive_headline_dominant(self):
        headlines = ["Incredible earnings beat", "Massive profit surge", "Outstanding growth"]
        result = self.fn(headlines)
        assert result["avg_compound"] > 0
        assert result["positive"] > result["negative"]

    def test_negative_headline_dominant(self):
        headlines = ["Terrible loss", "Disaster quarter", "Horrible results", "Crash"]
        result = self.fn(headlines)
        assert result["avg_compound"] < 0
        assert result["negative"] > result["positive"]

    def test_count_matches_input(self):
        headlines = ["A", "B", "C"]
        result = self.fn(headlines)
        assert result["count"] == 3

    def test_pos_neg_neutral_sum_to_count(self):
        headlines = ["great news today", "bad results", "no change at all"]
        result = self.fn(headlines)
        assert result["positive"] + result["negative"] + result["neutral"] == result["count"]

    def test_compound_in_range(self):
        import random
        random.seed(0)
        headlines = ["stock moves", "market shifts", "earnings released"]
        result = self.fn(headlines)
        assert -1.0 <= result["avg_compound"] <= 1.0


# ---------------------------------------------------------------------------
# sentiment — _analyse_posts
# ---------------------------------------------------------------------------

class TestAnalysePosts:
    def setup_method(self):
        from src.agents.sentiment import _analyse_posts
        self.fn = _analyse_posts

    def test_empty_list_returns_zero_count(self):
        result = self.fn([])
        assert result["count"] == 0
        assert result["avg_compound"] == 0.0

    def test_counts_posts_correctly(self):
        posts = [
            {"title": "AAPL is amazing!", "score": 100, "age_days": 1.0},
            {"title": "AAPL terrible drop", "score": 50, "age_days": 2.0},
        ]
        result = self.fn(posts)
        assert result["count"] == 2

    def test_splits_recent_vs_older(self):
        posts = [
            {"title": "Great", "score": 10, "age_days": 1.5},   # recent (<= 3d)
            {"title": "Good", "score": 10, "age_days": 2.0},    # recent
            {"title": "Okay", "score": 10, "age_days": 5.0},    # older (4-7d)
        ]
        result = self.fn(posts)
        assert result["recent_count"] == 2
        assert result["older_count"] == 1

    def test_compound_clamps_to_range(self):
        posts = [{"title": "Excellent outstanding amazing superb", "score": 500, "age_days": 0.5}]
        result = self.fn(posts)
        assert -1.0 <= result["avg_compound"] <= 1.0

    def test_pos_neg_neutral_sum(self):
        posts = [
            {"title": "love it", "score": 10, "age_days": 1.0},
            {"title": "hate it", "score": 10, "age_days": 1.0},
            {"title": "meh", "score": 10, "age_days": 1.0},
        ]
        result = self.fn(posts)
        assert result["positive"] + result["negative"] + result["neutral"] == 3


# ---------------------------------------------------------------------------
# sentiment — _momentum
# ---------------------------------------------------------------------------

class TestMomentum:
    def setup_method(self):
        from src.agents.sentiment import _momentum
        self.fn = _momentum

    def test_accelerating_when_recent_dominates(self):
        stats = {"recent_count": 10, "older_count": 5}   # ratio=2.0 > 1.3
        assert self.fn(stats) == "accelerating"

    def test_decelerating_when_older_dominates(self):
        stats = {"recent_count": 3, "older_count": 10}   # ratio=0.3 < 0.7
        assert self.fn(stats) == "decelerating"

    def test_stable_in_between(self):
        stats = {"recent_count": 5, "older_count": 5}    # ratio=1.0, in [0.7, 1.3]
        assert self.fn(stats) == "stable"

    def test_accelerating_when_no_older_and_many_recent(self):
        stats = {"recent_count": 10, "older_count": 0}
        assert self.fn(stats) == "accelerating"

    def test_stable_when_no_older_and_few_recent(self):
        stats = {"recent_count": 2, "older_count": 0}
        assert self.fn(stats) == "stable"

    def test_boundary_high(self):
        # ratio exactly 1.3 — not > 1.3, so stable
        stats = {"recent_count": 13, "older_count": 10}  # ratio=1.3 (not > 1.3)
        assert self.fn(stats) == "stable"

    def test_boundary_low(self):
        # ratio exactly 0.7 — not < 0.7, so stable
        stats = {"recent_count": 7, "older_count": 10}   # ratio=0.7 (not < 0.7)
        assert self.fn(stats) == "stable"
