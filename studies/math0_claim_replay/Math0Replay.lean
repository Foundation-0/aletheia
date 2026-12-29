import SeriesParallelResistance

-- Spell out the four strict comparisons using Nat arithmetic. Only the
-- witnesses use Math0's lt, parallel and series definitions.
open SeriesParallelResistance
namespace Math0Replay

-- The weak witness has the expected non-strict type. Both it and the
-- series witness (checked below) must fail at the strict parallel type.
example : ∀ (a b : PosRat), (a.num * b.num) * a.den ≤ a.num * (a.num * b.den + b.num * a.den) :=
  @SeriesParallelResistance.parallel_le_left

theorem parallel_left : ∀ (a b : PosRat), (a.num * b.num) * a.den < a.num * (a.num * b.den + b.num * a.den) := by
  fail_if_success exact @SeriesParallelResistance.parallel_le_left
  fail_if_success exact @SeriesParallelResistance.series_gt_left
  exact @SeriesParallelResistance.parallel_lt_left
#print axioms Math0Replay.parallel_left

theorem parallel_right : ∀ (a b : PosRat), (a.num * b.num) * b.den < b.num * (a.num * b.den + b.num * a.den) :=
  @SeriesParallelResistance.parallel_lt_right
#print axioms Math0Replay.parallel_right

theorem series_left : ∀ (a b : PosRat), a.num * (a.den * b.den) < (a.num * b.den + b.num * a.den) * a.den :=
  @SeriesParallelResistance.series_gt_left
#print axioms Math0Replay.series_left

theorem series_right : ∀ (a b : PosRat), b.num * (a.den * b.den) < (a.num * b.den + b.num * a.den) * b.den :=
  @SeriesParallelResistance.series_gt_right
#print axioms Math0Replay.series_right

end Math0Replay
