# Scoring protocol

CADFlow has 130 tasks and 5,173 rubrics: 3,867 functional (F), 638 engineering
quality (E), and 668 visual quality (V). Fixed checks own 340 F rubrics; the
independent judge owns the remaining 4,833 rubrics. Every rubric has exactly one
owner in `evaluation_routes`.

## Delivery admission and ownership

The fixed runner first checks the primary native delivery. A confirmed missing,
unreadable or empty required project rejects delivery: the task score and bounds
are 0, and E/V remain unassessed. If admission cannot be established because of
unavailable tools, ambiguous identity or an inspection failure, the result is
`evaluation_error` and its score is null. Only accepted deliveries proceed to
agent grading. Passing admission is a minimum eligibility result.

Task-specific fixed facts may fail after successful admission. Such failures
apply the F critical cap and the rest of the review continues. The agent cannot
override a fixed verdict, including null. No fact is counted twice merely because
it appears in a composite requirement.

## Component scores

Functional units carry positive weights summing to 100. All member rubrics must
be 1 to pass a unit. Any member 0 fails the unit; otherwise a null member makes
the unit unknown. F is the weighted pass rate of known units, renormalized over
their weights. A failed unit stays in this denominator even if another member
is unknown.

E and V use independent item weights summing to 100. Each known grade is one
integer from 0 through 3:

| Grade | Meaning |
| --- | --- |
| 0 | Required quality outcome absent or seriously defeated |
| 1 | Partial or weak completion with material shortcomings |
| 2 | Good, competent professional completion |
| 3 | Nearly flawless completion with concrete affirmative evidence |

For each quality component, sum `weight × grade / 3` over known items and
renormalize over known weight to the 0–100 scale. There is no grade quota or
required distribution. Unobserved facts are null, never a default grade.

## Critical gates and task score

A confirmed critical F grade of 0 caps F at 60. A critical E or V grade of 0 or 1
caps only that component at 60. Otherwise the cap is 100. An unresolved critical
item leaves its cap unresolved unless another confirmed failure in the same
component already determines the cap as 60.

`F′ = min(F, cap_F)`, with corresponding definitions for E′ and V′.

**`S = (F′ / 100) × (E′ + V′) / 2`.**

An accepted task with F fully passing and E/V all 2 scores 66.67. Fully passing
F and quality grades all 3 scores 100. A category with no assessable evidence,
or an unresolved critical cap, leaves the point score null. Delivery admission
takes precedence over these rules.

The evaluator also computes full-weight lower/upper bounds by allowing unknown
facts their valid ranges, including possible critical failures. These evidence
bounds are not statistical confidence intervals. The reported known-subset
point score may have a different denominator and must be read with coverage.

## Model summary

The headline mean uses numeric task scores strictly greater than zero. It is
always accompanied by `planned`, `scored`, `positive`, `zero`, and `missing`.
Confirmed zero remains a task result; null remains unresolved. A secondary
`zero_included_mean` averages all numeric scores. Neither mean silently fills
missing tasks with zero. If its denominator is empty, a mean is null.

Use one declared candidate/attempt per model/task. Duplicate task results are
rejected; do not select the best attempt after observing its score. Record model,
agent version, native software versions, run settings and result files with any
reported comparison.
