import test from "node:test";
import assert from "node:assert/strict";
import {
  bayesPosterior,
  constraintFidelity,
  evaluate,
  qPriority,
  rankReviews,
  singularityGrowth,
} from "../../supreme/qps_priority.js";

test("Q stays in [0,1] on corners and vanishes at D=1", () => {
  for (const D of [0, 1]) {
    for (const P of [0, 1]) {
      for (const G of [0, 1]) {
        for (const R of [0, 1]) {
          const q = qPriority(D, P, G, R);
          assert.ok(q >= 0 && q <= 1);
        }
      }
    }
  }
  assert.equal(qPriority(1, 1, 1, 1), 0);
});

test("Q is monotone in P,G,R and antitone in D", () => {
  const q0 = qPriority(0.25, 0.2, 0.3, 0.4);
  assert.ok(qPriority(0.25, 0.4, 0.3, 0.4) >= q0);
  assert.ok(qPriority(0.25, 0.2, 0.5, 0.4) >= q0);
  assert.ok(qPriority(0.25, 0.2, 0.3, 0.8) >= q0);
  assert.ok(qPriority(0.5, 0.2, 0.3, 0.4) <= q0);
});

test("normalizations reject zero denominators", () => {
  assert.throws(() => constraintFidelity(0, 0));
  assert.throws(() => bayesPosterior(0.5, 0, 1));
  assert.throws(() => singularityGrowth(1, 0));
});

test("Bayes posterior is invariant under common likelihood scaling", () => {
  const p1 = bayesPosterior(0.01, 1 / 9, 1 / 10);
  const p2 = bayesPosterior(0.01, 2 / 9, 2 / 10);
  assert.equal(p1, p2);
});

test("evaluate never authorizes and ranking is by Q", () => {
  const row = evaluate({ D: 0, P: 1, G: 1, R: 1 });
  assert.equal(row.purpose, "REVIEW_PRIORITY_ONLY");
  assert.equal(row.authorizes_transaction, false);
  assert.equal(row.certifies_truth, false);
  assert.equal(row.asserts_asset_ownership, false);
  const ranked = rankReviews([
    { id: "a", D: 1, P: 1, G: 1, R: 1 },
    { id: "b", D: 0, P: 1, G: 1, R: 1 },
  ]);
  assert.deepEqual(ranked.map((x) => x.id), ["b", "a"]);
});

test("mutated formulas disagree with the verified functional", () => {
  const D = 0.2, P = 0.5, G = 0.25, R = 0.75;
  const honest = qPriority(D, P, G, R);
  const mutants = [
    (P + G + R) / 3,
    D * ((P + G + R) / 3),
    (1 - D) * (P + G + R),
    (1 - D) * Math.max(P, G, R),
  ];
  for (const mutant of mutants) {
    assert.notEqual(mutant, honest);
  }
});
