import Init

namespace ScalarOutcomeThreeWalls

/- Encode each possible target by its rank. Start with one copy of
each rank. Along the all-failure branch a guess rules out only itself. -/
def reject (q : Nat) : List Nat → List Nat
  | [] => []
  | x :: xs => if q = x then xs else x :: reject q xs

def survivors : List Nat → List Nat → List Nat
  | [], xs => xs
  | q :: qs, xs => survivors qs (reject q xs)

theorem one_rejection (q : Nat) (xs : List Nat) :
    xs.length ≤ (reject q xs).length + 1 := by
  induction xs with
  | nil => exact Nat.zero_le _
  | cons x xs ih =>
    unfold reject
    cases Decidable.em (q = x) with
    | inl h => rw [ite_eq_left h]; exact Nat.le_refl _
    | inr h => rw [ite_eq_right h]; exact Nat.succ_le_succ ih

theorem elimination_bound (qs xs : List Nat) :
    xs.length ≤ (survivors qs xs).length + qs.length := by
  induction qs generalizing xs with
  | nil => exact Nat.le_refl _
  | cons q qs ih =>
    exact Nat.le_trans (one_rejection q xs) (Nat.succ_le_succ (ih (reject q xs)))

theorem inference_lower_bound (d : Nat) (qs xs : List Nat)
    (size : xs.length = 2^d) (identified : (survivors qs xs).length ≤ 1) :
    2^d ≤ qs.length + 1 := by
  rw [← size, Nat.add_comm]
  exact Nat.le_trans (elimination_bound qs xs) (Nat.add_le_add_right identified _)

theorem inference_attained (qs : List Nat) (last : Nat) :
    survivors qs (qs ++ [last]) = [last] := by
  induction qs with
  | nil => rfl
  | cons q qs ih =>
    change survivors qs (reject q (q :: (qs ++ [last]))) = [last]
    rw [reject, ite_eq_left rfl]
    exact ih

def ranks : Nat → Nat
  | 0 => 0
  | n+1 => ranks n + (n+1)

theorem sum_of_ranks (n : Nat) : 2 * ranks n = n * (n+1) := by
  induction n with
  | zero => rfl
  | succ n ih =>
    change 2 * (ranks n + (n+1)) = (n+1) * (n+1+1)
    rw [Nat.mul_add, ih, Nat.two_mul, Nat.mul_succ (n+1) (n+1),
        Nat.succ_mul n (n+1), ← Nat.add_assoc]

-- At a mismatching head, flip once and continue on the remaining suffix.
def prefixCost : List Bool → Nat
  | [] => 1
  | false :: xs => prefixCost xs
  | true :: xs => prefixCost xs + 1

theorem prefix_upper (xs : List Bool) : prefixCost xs ≤ xs.length + 1 := by
  induction xs with
  | nil => exact Nat.le_refl _
  | cons x xs ih =>
    cases x
    · exact Nat.le.step ih
    · exact Nat.succ_le_succ ih

def allOnes : Nat → List Bool
  | 0 => []
  | n+1 => true :: allOnes n

theorem prefix_worst (d : Nat) : prefixCost (allOnes d) = d+1 := by
  induction d with
  | zero => rfl
  | succ d ih => exact congrArg Nat.succ ih

theorem complementary_cost (xs : List Bool) :
    prefixCost xs + prefixCost (xs.map Bool.not) = xs.length + 2 := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    cases x
    · exact congrArg Nat.succ ih
    · change (prefixCost xs + 1) + prefixCost (xs.map Bool.not) = xs.length + 2 + 1
      rw [Nat.add_right_comm, ih]

-- Sum over the binary cube. Both branches inherit the suffix cost,
-- and exactly the leading-one branch pays an extra query per suffix.
def cubeTotal : Nat → Nat
  | 0 => 1
  | d+1 => 2 * cubeTotal d + 2^d

theorem prefix_total (d : Nat) : 2 * cubeTotal d = 2^d * (d+2) := by
  induction d with
  | zero => rfl
  | succ d ih =>
    change 2 * (2 * cubeTotal d + 2^d) = 2^(d+1) * (d+2+1)
    rw [Nat.mul_add, ih, Nat.two_mul, Nat.two_mul, Nat.pow_succ,
        Nat.mul_succ (2^d * 2) (d+2), Nat.mul_two (2^d), Nat.mul_comm (2^d + 2^d),
        Nat.mul_add (d+2) (2^d), Nat.mul_comm (d+2)]

theorem xor_recovery (query target : Bool) :
    Bool.xor query (Bool.xor query target) = target := by
  cases query <;> cases target <;> rfl

theorem strict_separation (n : Nat) : (n+2)+2 < 2^(n+2)+1 := by
  induction n with
  | zero => decide
  | succ n ih =>
    rw [Nat.pow_succ 2 (n+2), Nat.mul_two]
    exact Nat.lt_of_lt_of_le (Nat.succ_lt_succ ih)
      (Nat.succ_le_succ (Nat.add_le_add_left (Nat.pow_pos (by decide)) _))

-- Numerators of the two means with denominator two, and a strict
-- lower bound on their ratio. The last comparison uses two mask calls.
abbrev separation (d factor : Nat) : Prop :=
  factor * (d+2) < 2^d+1 ∧ 4 < 2^d+1

theorem separation_2 : separation 2 1 := by decide
theorem separation_4 : separation 4 2 := by decide
theorem separation_6 : separation 6 8 := by decide
theorem separation_8 : separation 8 25 := by decide
theorem separation_10 : separation 10 85 := by decide
theorem separation_12 : separation 12 292 := by decide
theorem separation_16 : separation 16 2048 ∧ 2^16+1 = 65537 := by decide

theorem one_bit_tie : ranks 2 = 3 ∧ cubeTotal 1 = 3 := by decide

/- Two-action trees. Conditional success probabilities are g/t and b/t.
Prior weights are 3/5 and 2/5. Scores are 2/5 and -3/5. -/
structure Tree where
  g : Int
  b : Int
  t : Int

namespace Tree

def base (x : Tree) := 3*x.g + 2*x.b  -- denominator 5t
def inversion (x : Tree) := 3*(x.t-x.g) + 2*x.b

-- Conditional sums scaled by 25t² and 625t³ respectively.
def first (x : Tree) (p s : Int) :=
  p * (5*x.t-x.base)*s + (x.t-p) * (-x.base)*s

def second (x : Tree) (p s : Int) :=
  p * (5*x.t-x.base)^2*s^2 + (x.t-p) * (-x.base)^2*s^2

def critic (x : Tree) (p s : Int) := (5*p-x.base)*s

def outcomeMean (x : Tree) := 3*x.first x.g 2 + 2*x.first x.b (-3)
def prefixMean (x : Tree) :=
  x.t * (3*x.critic x.g 2 + 2*x.critic x.b (-3))

def meanDen (x : Tree) := 125*x.t^2
def varDen (x : Tree) := x.meanDen^2

def outcomeVar (x : Tree) :=
  5*x.t * (3*x.second x.g 2 + 2*x.second x.b (-3)) - x.outcomeMean^2

def prefixVar (x : Tree) :=
  5*x.t^2 * (3*(x.critic x.g 2)^2 + 2*(x.critic x.b (-3))^2) - x.prefixMean^2

def noise (x : Tree) :=
  125*x.t^2 * (3*2^2*x.g*(x.t-x.g) + 2*3^2*x.b*(x.t-x.b))

abbrev signs (x : Tree) (bn bd invNum invDen : Int) :=
  0 < x.b ∧ x.b < x.g ∧ x.g < x.t ∧
  x.base * bd = bn * (5*x.t) ∧ x.inversion * invDen = invNum * (5*x.t) ∧
  0 < x.inversion ∧ -x.base < 0 ∧ 0 < 5*x.t-x.base ∧
  0 < 5*x.g-x.base ∧ 5*x.b-x.base < 0

abbrev conditional (x : Tree) :=
  x.first x.g 2 = x.t*x.critic x.g 2 ∧
  x.first x.b (-3) = x.t*x.critic x.b (-3)

abbrev unbiased (x : Tree) (n d : Int) :=
  x.outcomeMean = x.prefixMean ∧ x.prefixMean = 30*x.t*(x.g-x.b) ∧
  x.outcomeMean*d = n*x.meanDen ∧ 0 < x.outcomeMean

abbrev variances (x : Tree) (a c e f : Int) :=
  x.outcomeVar*c = a*x.varDen ∧ x.prefixVar*f = e*x.varDen

abbrev improvement (x : Tree) (n d : Int) :=
  x.outcomeVar - x.prefixVar = x.noise ∧ x.noise*d = n*x.varDen ∧
  x.prefixVar < x.outcomeVar

def tree1 : Tree := ⟨3, 1, 4⟩

theorem tree1_signs : tree1.signs 11 20 1 4 := by decide
theorem tree1_conditional : tree1.conditional := by decide
theorem tree1_unbiased : tree1.unbiased 3 25 := by decide
theorem tree1_variances : tree1.variances 237 5000 3 1250 := by decide
theorem tree1_improvement : tree1.improvement 9 200 := by decide

def tree2 : Tree := ⟨4, 1, 5⟩

theorem tree2_signs : tree2.signs 14 25 1 5 := by decide
theorem tree2_conditional : tree2.conditional := by decide
theorem tree2_unbiased : tree2.unbiased 18 125 := by decide
theorem tree2_variances : tree2.variances 654 15625 54 15625 := by decide
theorem tree2_improvement : tree2.improvement 24 625 := by decide

def tree3 : Tree := ⟨7, 1, 8⟩

theorem tree3_signs : tree3.signs 23 40 1 8 := by decide
theorem tree3_conditional : tree3.conditional := by decide
theorem tree3_unbiased : tree3.unbiased 9 50 := by decide
theorem tree3_variances : tree3.variances 633 20000 27 5000 := by decide
theorem tree3_improvement : tree3.improvement 21 800 := by decide

def tree4 : Tree := ⟨2, 1, 3⟩

theorem tree4_signs : tree4.signs 8 15 1 3 := by decide
theorem tree4_conditional : tree4.conditional := by decide
theorem tree4_unbiased : tree4.unbiased 2 25 := by decide
theorem tree4_variances : tree4.variances 34 625 2 1875 := by decide
theorem tree4_improvement : tree4.improvement 4 75 := by decide

def tree5 : Tree := ⟨9, 4, 10⟩

theorem tree5_signs : tree5.signs 7 10 11 50 := by decide
theorem tree5_conditional : tree5.conditional := by decide
theorem tree5_unbiased : tree5.unbiased 3 25 := by decide
theorem tree5_variances : tree5.variances 57 1250 3 1250 := by decide
theorem tree5_improvement : tree5.improvement 27 625 := by decide

def deterministic : Tree := ⟨1, 0, 1⟩

theorem deterministic_sign : deterministic.inversion = 0 := by decide

theorem deterministic_gap :
    deterministic.outcomeVar = deterministic.prefixVar ∧ deterministic.noise = 0 := by decide

end Tree

/- r = M-1 equally weighted tail modes. The head has twice the task
weight. A policy has one head mass h and r copies of mass t, normalized
by D = h + r*t. Compare failure probabilities to avoid subtraction. -/
structure Policy where
  h : Nat
  t : Nat

def mass (r : Nat) (p : Policy) := p.h + r*p.t

def sharpen (beta : Nat) : Policy := ⟨2^beta, 1⟩
def collapse : Policy := ⟨1, 0⟩

-- Common denominator 5 M D for (4/5)p + (1/5)u.
def floorMix (r : Nat) (p : Policy) : Policy :=
  ⟨4*(r+1)*p.h + mass r p, 4*(r+1)*p.t + mass r p⟩

def miss (r k : Nat) (p : Policy) :=
  2*(mass r p - p.h)^k + r*(mass r p - p.t)^k

def denom (r k : Nat) (p : Policy) := (r+2)*(mass r p)^k

abbrev beats (r k : Nat) (p q : Policy) :=
  miss r k p * denom r k q < miss r k q * denom r k p

abbrev score (r k : Nat) (p : Policy) (n d : Nat) :=
  miss r k p * d + n * denom r k p = d * denom r k p

abbrev supported (p : Policy) := 0 < p.h ∧ 0 < p.t

theorem floor_support (r : Nat) (p : Policy) (h : 0 < mass r p) :
    supported (floorMix r p) :=
  ⟨Nat.lt_of_lt_of_le h (Nat.le_add_left _ _),
   Nat.lt_of_lt_of_le h (Nat.le_add_left _ _)⟩

theorem product_assoc (a b c : Nat) : a*b*c = a*(b*c) := by
  induction c with
  | zero => rfl
  | succ c ih => rw [Nat.mul_succ, Nat.mul_succ b, Nat.mul_add a, ih]

-- For any supported mode with miss numerator a < D, the probability
-- of missing it k times is at most D/(k+1).
theorem geometric_bound (a D k : Nat) (h : a < D) :
    (k+1)*a^k ≤ D^(k+1) := by
  induction k with
  | zero =>
    rw [Nat.pow_succ D, Nat.pow_zero D, Nat.one_mul D]
    exact Nat.lt_of_le_of_lt (Nat.zero_le a) h
  | succ k ih =>
    rw [Nat.pow_succ D (k+1), Nat.succ_mul, Nat.pow_succ a k]
    have ha : a^(k+1) ≤ D^(k+1) := Nat.pow_le_pow_left (Nat.le_of_lt h) _
    have step := Nat.mul_le_mul_right (D^(k+1)) h
    rw [Nat.succ_mul, Nat.mul_comm a, Nat.mul_comm D] at step
    rw [← product_assoc]
    exact Nat.le_trans (Nat.add_le_add (Nat.mul_le_mul_right a ih) ha) step

-- Multiplying the weighted miss probability by k+1 gives at most D.
theorem support_bound (r k : Nat) (p : Policy) (h : supported p) :
    (k+1)*miss r k p ≤ (r+2)*(mass r p)^(k+1) := by
  have pos : 0 < mass r p := Nat.lt_of_lt_of_le h.1 (Nat.le_add_right _ _)
  have head := geometric_bound _ _ k (Nat.sub_lt pos h.1)
  have tail := geometric_bound _ _ k (Nat.sub_lt pos h.2)
  unfold miss
  rw [Nat.mul_add, ← product_assoc, Nat.mul_comm (k+1) 2, product_assoc,
      ← product_assoc (k+1), Nat.mul_comm (k+1) r, product_assoc r,
      Nat.mul_comm (r+2), Nat.mul_add, Nat.mul_comm _ r, Nat.mul_comm _ 2,
      Nat.add_comm (r * _)]
  exact Nat.add_le_add (Nat.mul_le_mul_left 2 head) (Nat.mul_le_mul_left r tail)

-- Pass@1 = (D+h)/((r+2)D). Against the base the common term
-- cancels, leaving (r+2)h > 2D, or equivalently h > 2t.
theorem head_threshold (r : Nat) (p : Policy) (hr : 0 < r) :
    2 * mass r p < (r+2)*p.h ↔ 2*p.t < p.h := by
  unfold mass
  rw [Nat.mul_add, Nat.mul_comm (r+2), Nat.mul_add p.h r,
      Nat.mul_comm p.h 2, Nat.add_comm (p.h*r), Nat.mul_comm p.h r,
      ← product_assoc 2 r, Nat.mul_comm 2 r, product_assoc r]
  constructor
  · intro h
    have lt := Nat.lt_of_add_lt_add_left h
    exact Nat.lt_of_not_ge fun bad =>
      Nat.not_lt_of_ge (Nat.mul_le_mul_left r bad) lt
  · intro h
    exact Nat.add_lt_add_left (Nat.mul_lt_mul_of_pos_left h hr) _

theorem floor_threshold (r : Nat) (p : Policy) (hr : 0 < r) :
    2 * mass r (floorMix r p) < (r+2)*(floorMix r p).h ↔
    2*(4*(r+1)*p.t) + mass r p < 4*(r+1)*p.h := by
  apply Iff.trans (head_threshold r (floorMix r p) hr)
  change 2*(4*(r+1)*p.t + mass r p) < 4*(r+1)*p.h + mass r p ↔ _
  rw [Nat.mul_add, Nat.two_mul (mass r p), ← Nat.add_assoc]
  exact Nat.add_lt_add_iff_right

theorem collapse_ceiling (r k : Nat) :
    miss r (k+1) collapse = r ∧ denom r (k+1) collapse = r+2 := by
  unfold miss denom mass collapse
  change 2*(1+r*0-1)^(k+1) + r*(1+r*0-0)^(k+1) = r ∧
    (r+2)*(1+r*0)^(k+1) = r+2
  rw [Nat.mul_zero, Nat.add_zero, Nat.sub_zero, Nat.one_pow, Nat.mul_one,
      Nat.mul_one, Nat.pow_succ]
  change 2*(_ * 0) + r = r ∧ r+2 = r+2
  rw [Nat.mul_zero, Nat.mul_zero, Nat.zero_add]
  exact ⟨rfl, rfl⟩

-- A single task with success probabilities 1/3 and 2/3 has miss
-- numerators 2 and 1, respectively.
theorem single_mode (k : Nat) : 1^(k+1) < 2^(k+1) := by
  rw [Nat.one_pow, Nat.pow_succ, Nat.mul_two]
  exact Nat.add_le_add (Nat.pow_pos (by decide)) (Nat.pow_pos (by decide))

abbrev rising (r : Nat) :=
  beats r 1 (sharpen 2) (sharpen 1) ∧ beats r 1 (sharpen 3) (sharpen 2) ∧
  beats r 1 (sharpen 4) (sharpen 3) ∧ beats r 1 (sharpen 6) (sharpen 4) ∧
  beats r 1 collapse (sharpen 6)

abbrev falling (r k : Nat) :=
  beats r k (sharpen 1) (sharpen 2) ∧ beats r k (sharpen 2) (sharpen 3) ∧
  beats r k (sharpen 3) (sharpen 4) ∧ beats r k (sharpen 4) (sharpen 6) ∧
  beats r k (sharpen 6) collapse ∧ beats r k (sharpen 1) collapse

abbrev rescue (r beta : Nat) :=
  supported (floorMix r (sharpen beta)) ∧
  mass r (floorMix r (sharpen beta)) = 5*(r+1)*mass r (sharpen beta) ∧
  beats r 1 (floorMix r (sharpen beta)) (sharpen 1) ∧
  beats r 1 (sharpen beta) (floorMix r (sharpen beta)) ∧
  beats r 1 collapse (floorMix r (sharpen beta))

abbrev simultaneous (r beta k : Nat) :=
  beats r 1 (floorMix r (sharpen beta)) (sharpen 1) ∧
  beats r k (floorMix r (sharpen beta)) (sharpen 1)

abbrev finiteLoss (r beta : Nat) :=
  beats r 8 (sharpen 1) (floorMix r (sharpen beta)) ∧
  beats r 16 (sharpen 1) (floorMix r (sharpen beta))

theorem modes4_base : score 3 1 (sharpen 1) 7 25 := by decide
theorem modes4_collapse : score 3 1 collapse 2 5 := by decide
theorem modes4_sharpening : rising 3 := by decide
theorem modes4_inversion_8 : falling 3 8 := by decide
theorem modes4_inversion_16 : falling 3 16 := by decide

theorem modes4_floor_base : beats 3 1 (sharpen 1) (floorMix 3 (sharpen 1)) := by decide
theorem modes4_floor_2 : rescue 3 2 ∧ finiteLoss 3 2 := by decide
theorem modes4_floor_3 : rescue 3 3 ∧ finiteLoss 3 3 := by decide
theorem modes4_floor_4 : rescue 3 4 ∧ finiteLoss 3 4 := by decide
theorem modes4_floor_6 : rescue 3 6 ∧ finiteLoss 3 6 := by decide
theorem modes4_joint_2 : simultaneous 3 2 2 := by decide
theorem modes4_joint_3 : simultaneous 3 3 2 := by decide
theorem modes4_joint_4 : simultaneous 3 4 2 := by decide
theorem modes4_joint_limit : beats 3 2 (sharpen 1) (floorMix 3 (sharpen 6)) := by decide

theorem modes5_base : score 4 1 (sharpen 1) 2 9 := by decide
theorem modes5_collapse : score 4 1 collapse 1 3 := by decide
theorem modes5_sharpening : rising 4 := by decide
theorem modes5_inversion_8 : falling 4 8 := by decide
theorem modes5_inversion_16 : falling 4 16 := by decide

theorem modes5_floor_base : beats 4 1 (sharpen 1) (floorMix 4 (sharpen 1)) := by decide
theorem modes5_floor_2 : rescue 4 2 ∧ finiteLoss 4 2 := by decide
theorem modes5_floor_3 : rescue 4 3 ∧ finiteLoss 4 3 := by decide
theorem modes5_floor_4 : rescue 4 4 ∧ finiteLoss 4 4 := by decide
theorem modes5_floor_6 : rescue 4 6 ∧ finiteLoss 4 6 := by decide
theorem modes5_joint_2 : simultaneous 4 2 2 := by decide
theorem modes5_joint_3 : simultaneous 4 3 2 := by decide
theorem modes5_joint_4 : simultaneous 4 4 2 := by decide
theorem modes5_joint_limit : beats 4 2 (sharpen 1) (floorMix 4 (sharpen 6)) := by decide

end ScalarOutcomeThreeWalls
