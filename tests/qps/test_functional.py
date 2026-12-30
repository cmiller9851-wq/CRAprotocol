"""Property, boundary, mutation, and cross-implementation tests for QPS."""

from __future__ import annotations

import json
import math
import subprocess
import unittest
from fractions import Fraction
from pathlib import Path

from QPS.functional import (
    QPSDomainError,
    bayes_posterior,
    constraint_fidelity,
    evaluate,
    fulfillment_fidelity,
    q_priority,
    quality_fidelity,
    rank_reviews,
    residual_from_anomaly,
    residual_from_entropy,
    singularity_accelerated_state,
    singularity_growth,
)

ROOT = Path(__file__).resolve().parents[2]


class TestBoundsAndMonotonicity(unittest.TestCase):
    def test_unit_interval_corners(self):
        corners = [Fraction(0), Fraction(1)]
        for D in corners:
            for P in corners:
                for G in corners:
                    for R in corners:
                        q = q_priority(D, P, G, R)
                        self.assertGreaterEqual(q, 0)
                        self.assertLessEqual(q, 1)

    def test_full_fidelity_zeros_q(self):
        self.assertEqual(q_priority(1, 1, 1, 1), 0)
        self.assertEqual(q_priority(1, 0, 0, 0), 0)

    def test_monotone_in_pgr_and_antitone_in_d(self):
        base = dict(D=Fraction(1, 4), P=Fraction(1, 5), G=Fraction(1, 3), R=Fraction(1, 2))
        q0 = q_priority(**base)
        self.assertGreaterEqual(q_priority(**{**base, "P": Fraction(2, 5)}), q0)
        self.assertGreaterEqual(q_priority(**{**base, "G": Fraction(2, 3)}), q0)
        self.assertGreaterEqual(q_priority(**{**base, "R": Fraction(3, 4)}), q0)
        self.assertLessEqual(q_priority(**{**base, "D": Fraction(1, 2)}), q0)

    def test_equal_weights_default(self):
        q = q_priority(0, 1, 0, 0)
        self.assertEqual(q, Fraction(1, 3))


class TestNormalizations(unittest.TestCase):
    def test_constraint_fidelity(self):
        self.assertEqual(constraint_fidelity(3, 4), Fraction(3, 4))
        with self.assertRaises(QPSDomainError):
            constraint_fidelity(0, 0)
        with self.assertRaises(QPSDomainError):
            constraint_fidelity(5, 4)

    def test_quality_and_fulfillment_adapters(self):
        self.assertEqual(quality_fidelity([100, 50]), Fraction(3, 4))
        self.assertEqual(
            fulfillment_fidelity("Sovereign Audit CRA", ["Sovereign", "Audit", "missing"]),
            Fraction(2, 3),
        )

    def test_bayes_posterior_and_scale_invariance(self):
        p = bayes_posterior(Fraction(1, 100), Fraction(1, 9), Fraction(1, 10))
        p2 = bayes_posterior(Fraction(1, 100), Fraction(2, 9), Fraction(2, 10))
        self.assertEqual(p, p2)
        self.assertGreaterEqual(p, 0)
        self.assertLessEqual(p, 1)
        with self.assertRaises(QPSDomainError):
            bayes_posterior(Fraction(1, 2), 0, 1)

    def test_singularity_growth_defined_and_bounded(self):
        a = singularity_accelerated_state(2)
        g = singularity_growth(a, 1)
        self.assertGreaterEqual(g, 0)
        self.assertLess(g, 1)
        self.assertEqual(singularity_growth(0, 1), 0)
        with self.assertRaises(QPSDomainError):
            singularity_growth(1, 0)

    def test_residual_domains(self):
        self.assertEqual(residual_from_anomaly(Fraction(85, 100)), Fraction(85, 100))
        self.assertEqual(residual_from_entropy(Fraction("9.96")), 0)
        r = residual_from_entropy(Fraction("10.96"))
        self.assertGreater(r, 0)
        self.assertLess(r, 1)
        with self.assertRaises(QPSDomainError):
            residual_from_anomaly(Fraction(3, 2))


class TestDomainRejection(unittest.TestCase):
    def test_rejects_out_of_range_and_bad_weights(self):
        with self.assertRaises(QPSDomainError):
            q_priority(-0.1, 0, 0, 0)
        with self.assertRaises(QPSDomainError):
            q_priority(0, 1.1, 0, 0)
        with self.assertRaises(QPSDomainError):
            q_priority(0, 0, 0, 0, alpha=0.5, beta=0.5, gamma=0.5)
        with self.assertRaises(QPSDomainError):
            q_priority(0, 0, 0, 0, alpha=-0.1, beta=0.6, gamma=0.5)


class TestPurposeAndRanking(unittest.TestCase):
    def test_result_cannot_authorize(self):
        payload = evaluate(D=0, P=1, G=1, R=1).as_dict()
        self.assertEqual(payload["purpose"], "REVIEW_PRIORITY_ONLY")
        self.assertFalse(payload["authorizes_transaction"])
        self.assertFalse(payload["certifies_truth"])
        self.assertFalse(payload["asserts_asset_ownership"])

    def test_rank_reviews_orders_by_q(self):
        ranked = rank_reviews(
            [
                {"id": "low", "D": 1, "P": 1, "G": 1, "R": 1},
                {"id": "high", "D": 0, "P": 1, "G": 1, "R": 1},
            ]
        )
        self.assertEqual([row["id"] for row in ranked], ["high", "low"])


class TestMutationDetectors(unittest.TestCase):
    """Each mutant changes the algebra; the oracle must reject it."""

    def _oracle(self, D, P, G, R):
        return (1 - D) * ((P + G + R) / 3)

    def test_mutants_disagree_with_oracle(self):
        D, P, G, R = map(Fraction, ("1/5", "1/4", "1/3", "3/4"))
        honest = q_priority(D, P, G, R)
        self.assertEqual(honest, self._oracle(D, P, G, R))

        mutants = {
            "drop_fidelity_gate": ((P + G + R) / 3),
            "use_D_instead_of_complement": D * ((P + G + R) / 3),
            "unweighted_sum": (1 - D) * (P + G + R),
            "flip_monotonicity": (1 - D) * ((1 - P + G + R) / 3),
            "replace_mix_with_max": (1 - D) * max(P, G, R),
        }
        for name, value in mutants.items():
            self.assertNotEqual(value, honest, msg=name)


class TestCrossCheckJavaScript(unittest.TestCase):
    def test_js_matches_python_on_shared_fixtures(self):
        fixtures = [
            {"D": 0, "P": 0, "G": 0, "R": 0},
            {"D": 1, "P": 1, "G": 1, "R": 1},
            {"D": 0.25, "P": 0.5, "G": 0.75, "R": 1},
            {"D": 0.1, "P": 0.2, "G": 0.3, "R": 0.4, "alpha": 0.2, "beta": 0.3, "gamma": 0.5},
        ]
        script = """
import { evaluate } from './supreme/qps_priority.js';
const fixtures = JSON.parse(process.argv[1]);
const out = fixtures.map((row) => evaluate(row).Q);
process.stdout.write(JSON.stringify(out));
"""
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script, json.dumps(fixtures)],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        js_values = json.loads(proc.stdout)
        for fixture, js_q in zip(fixtures, js_values):
            py_q = float(
                q_priority(
                    fixture["D"],
                    fixture["P"],
                    fixture["G"],
                    fixture["R"],
                    fixture.get("alpha", Fraction(1, 3)),
                    fixture.get("beta", Fraction(1, 3)),
                    fixture.get("gamma", Fraction(1, 3)),
                )
            )
            self.assertTrue(math.isclose(py_q, js_q, rel_tol=0, abs_tol=1e-12))


if __name__ == "__main__":
    unittest.main()
