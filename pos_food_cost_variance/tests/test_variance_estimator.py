# -*- coding: utf-8 -*-
"""Statistical tests of the Variance Explainer core on simulated kitchens.

Every scenario is generated with known true values, so the tests check the
estimator against the truth, not against itself.
"""

import numpy as np

from odoo.tests import BaseCase, tagged

from odoo.addons.pos_food_cost_variance.tools import variance_estimator as ve

TRUE_LEAKAGE = 0.3              # kg per day
TRUE_USAGE = [0.18, 0.05, 0.12]  # kg per recipe unit


def simulate(rng, n, usage=TRUE_USAGE, leakage=TRUE_LEAKAGE, sd_process=0.05, sd_count=0.08,
             gross_count=None):
    """Simulate ``n`` consecutive count intervals of one ingredient.

    :param int gross_count: index of a count (0..n) that gets a gross error
    :return: (y, days, triggers)
    """
    days = rng.uniform(0.8, 1.6, n)
    p = len(usage)
    base = rng.uniform(20, 60, p)
    triggers = (np.column_stack([rng.poisson(base[j] * days * rng.uniform(0.6, 1.4, n)) for j in range(p)])
                if p else np.zeros((n, 0)))
    count_errors = rng.normal(0, sd_count, n + 1)
    if gross_count is not None:
        count_errors[gross_count] += 25 * sd_count + 3.0
    y = (leakage * days + triggers @ np.asarray(usage, dtype=float)
         + rng.normal(0, sd_process * np.sqrt(days)) + count_errors[:-1] - count_errors[1:])
    return y, days, triggers


@tagged('post_install', '-at_install', 'pos_food_cost_variance')
class TestVarianceEstimator(BaseCase):

    def test_exact_recovery_without_noise(self):
        """Noise-free data gives the exact values with a (numerically) zero-width interval."""
        rng = np.random.default_rng(1)
        y, days, triggers = simulate(rng, 20, sd_process=0.0, sd_count=0.0)
        result = ve.estimate(y, days, triggers)
        self.assertEqual(result.status, ve.STATUS_OK)
        self.assertAlmostEqual(result.leakage['estimate'], TRUE_LEAKAGE, places=8)
        for coefficient, truth in zip(result.coefficients, TRUE_USAGE):
            self.assertAlmostEqual(coefficient['estimate'], truth, places=8)
            self.assertLess(coefficient['ci_high'] - coefficient['ci_low'], 1e-6)

    def test_confidence_intervals_cover_the_truth(self):
        """95% intervals contain the true values at least ~95% of the time."""
        rng = np.random.default_rng(7)
        sims, hits = 60, np.zeros(4)
        for _sim in range(sims):
            y, days, triggers = simulate(rng, 30)
            result = ve.estimate(y, days, triggers, confidence=0.95)
            self.assertEqual(result.status, ve.STATUS_OK)
            for i, (c, truth) in enumerate(zip([result.leakage] + result.coefficients,
                                               [TRUE_LEAKAGE] + TRUE_USAGE)):
                hits[i] += c['ci_low'] <= truth <= c['ci_high']
        # With 60 simulations, a true 95% coverage stays above 85% with very high probability.
        self.assertTrue((hits / sims >= 0.85).all(), 'coverage %s' % (hits / sims))

    def test_gross_count_error_is_rejected(self):
        """A typo-sized count error is found and its count excluded."""
        rng = np.random.default_rng(3)
        for _sim in range(10):
            y, days, triggers = simulate(rng, 30, gross_count=15)
            result = ve.estimate(y, days, triggers)
            self.assertEqual(result.excluded_counts, [14])
            for c, truth in zip(result.coefficients, TRUE_USAGE):
                self.assertTrue(c['ci_low'] <= truth <= c['ci_high'] or abs(c['estimate'] - truth) < 0.01)

    def test_gross_error_in_first_or_latest_count_is_rejected(self):
        """The first and the latest count touch one interval only: a typo there
        is found too, and only that interval is left out."""
        for gross_count, excluded in ((0, -1), (30, 29)):
            rng = np.random.default_rng(3)
            for _sim in range(10):
                y, days, triggers = simulate(rng, 30, gross_count=gross_count)
                result = ve.estimate(y, days, triggers)
                self.assertEqual(result.excluded_counts, [excluded])
                self.assertEqual(result.n_intervals, 29)
                for c, truth in zip(result.coefficients, TRUE_USAGE):
                    self.assertTrue(c['ci_low'] <= truth <= c['ci_high'] or abs(c['estimate'] - truth) < 0.01)

    def test_latest_count_error_on_short_interval(self):
        """A wrong count closing a short interval with few sales (e.g. a spot
        count at closing) would otherwise pull every estimate."""
        rng = np.random.default_rng(5)
        y, days, triggers = simulate(rng, 20, sd_process=0.0, sd_count=0.0)
        days[-1] = 0.3
        triggers[-1] = [2, 1, 0]
        y[-1] = TRUE_LEAKAGE * days[-1] + triggers[-1] @ np.asarray(TRUE_USAGE) - 0.4
        result = ve.estimate(y, days, triggers)
        self.assertEqual(result.excluded_counts, [19])
        self.assertAlmostEqual(result.leakage['estimate'], TRUE_LEAKAGE, places=6)
        for coefficient, truth in zip(result.coefficients, TRUE_USAGE):
            self.assertAlmostEqual(coefficient['estimate'], truth, places=6)

    def test_no_false_rejection_on_clean_data(self):
        rng = np.random.default_rng(11)
        rejected = sum(bool(ve.estimate(*simulate(rng, 30)).excluded_counts) for _i in range(40))
        self.assertLessEqual(rejected, 1)

    def test_inseparable_lines_are_reported(self):
        """Two recipe lines always sold in the same proportion cannot be separated."""
        rng = np.random.default_rng(4)
        y, days, triggers = simulate(rng, 30, usage=[0.18, 0.05])
        triggers = np.column_stack([triggers[:, 0], 2 * triggers[:, 0], triggers[:, 1]])
        result = ve.estimate(y, days, triggers)
        self.assertEqual(result.status, ve.STATUS_OK)
        separable = [c['separable'] for c in result.coefficients]
        self.assertEqual(separable, [False, False, True])
        self.assertTrue(result.leakage['separable'])
        self.assertIsNone(result.coefficients[0]['estimate'])

    def test_insufficient_data(self):
        rng = np.random.default_rng(5)
        y, days, triggers = simulate(rng, 6)
        result = ve.estimate(y, days, triggers, min_dof=5)
        self.assertEqual(result.status, ve.STATUS_INSUFFICIENT)
        self.assertTrue(result.message)
        self.assertFalse(any(c['separable'] for c in result.coefficients))

    def test_leakage_only(self):
        """Ingredients sold as-is have no recipe line: only the leakage is estimated."""
        rng = np.random.default_rng(5)
        y, days, triggers = simulate(rng, 15, usage=[], leakage=0.4, sd_count=0.05)
        result = ve.estimate(y, days, triggers)
        self.assertEqual(result.status, ve.STATUS_OK)
        self.assertEqual(result.coefficients, [])
        self.assertLess(result.leakage['ci_low'], 0.4)
        self.assertGreater(result.leakage['ci_high'], 0.4)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            ve.estimate([1.0] * 10, [1.0] * 9 + [0.0], np.zeros((10, 0)))
        with self.assertRaises(ValueError):
            ve.estimate([1.0] * 9 + [float('nan')], [1.0] * 10, np.zeros((10, 0)))
        result = ve.estimate([], [], np.zeros((0, 0)))
        self.assertEqual(result.status, ve.STATUS_INSUFFICIENT)
