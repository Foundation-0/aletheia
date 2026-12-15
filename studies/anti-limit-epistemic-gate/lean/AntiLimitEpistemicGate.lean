import Init

namespace AntiLimitEpistemicGate

/- Compare signed balances by cross-addition in common units. -/
structure Ledger where
  revenue : Nat
  expense : Nat

def Better (a b : Ledger) := b.revenue + a.expense < a.revenue + b.expense

def repair (b : Ledger) (credit charge : Nat) : Ledger :=
  ⟨b.revenue + credit, b.expense + charge⟩

variable {a b c d k m n x y : Nat}

theorem rearrange (a b c : Nat) : a + b + c = a + c + b := by
  rw [Nat.add_assoc, Nat.add_comm b, ← Nat.add_assoc]

theorem gain_identity (l : Ledger) (r t : Nat) :
    (repair l r t).revenue + l.expense + t =
    l.revenue + (repair l r t).expense + r := by
  change l.revenue + r + l.expense + t = l.revenue + (l.expense + t) + r
  rw [rearrange l.revenue r, rearrange _ r, Nat.add_assoc l.revenue l.expense t]

theorem profitable (l : Ledger) : Better (repair l a b) l ↔ b < a := by
  change l.revenue + (l.expense + b) < l.revenue + a + l.expense ↔ _
  rw [rearrange l.revenue a, ← Nat.add_assoc]
  exact ⟨Nat.lt_of_add_lt_add_left, fun h => Nat.add_lt_add_left h _⟩

theorem loss (l : Ledger) : Better l (repair l a b) ↔ a < b := by
  change l.revenue + a + l.expense < l.revenue + (l.expense + b) ↔ _
  rw [rearrange l.revenue a, ← Nat.add_assoc]
  exact ⟨Nat.lt_of_add_lt_add_left, fun h => Nat.add_lt_add_left h _⟩

theorem break_even (l : Ledger) (r : Nat) :
    ¬ Better l (repair l r r) ∧ ¬ Better (repair l r r) l :=
  ⟨fun h => Nat.lt_irrefl r ((loss l).mp h), fun h => Nat.lt_irrefl r ((profitable l).mp h)⟩

def attempt (l : Ledger) (mass price reward : Nat) := repair l reward (mass * price)

theorem below_crossover (l : Ledger) (h : m * c = a) (hm : 0 < m) (hb : b < c) :
    Better (attempt l m b a) l :=
  (profitable l).mpr (h ▸ Nat.mul_lt_mul_of_pos_left hb hm : m * b < a)

theorem above_crossover (l : Ledger) (h : m * c = a) (hm : 0 < m) (hb : c < b) :
    Better l (attempt l m b a) :=
  (loss l).mpr (h ▸ Nat.mul_lt_mul_of_pos_left hb hm : a < m * b)

theorem cheaper_attempt (l : Ledger) (h : Better (attempt l m b a) l) (hc : c ≤ b) :
    Better (attempt l m c a) l :=
  (profitable l).mpr (Nat.lt_of_le_of_lt (Nat.mul_le_mul_left m hc) ((profitable l).mp h))

theorem larger_reward (l : Ledger) (h : Better (repair l a b) l) (hc : a ≤ c) :
    Better (repair l c b) l :=
  (profitable l).mpr (Nat.lt_of_lt_of_le ((profitable l).mp h) hc)

def G_steel (defect valid fixed : Bool) := !defect || (valid && fixed)

theorem preserves_clean (v r : Bool) : G_steel false v r = true := by rfl

theorem repair_sound {v r : Bool} (h : G_steel true v r = true) : v = true ∧ r = true := by
  cases v <;> cases r <;> exact (by first | exact ⟨rfl, rfl⟩ | contradiction)

theorem no_invalid_rescue (r : Bool) : G_steel true false r = false := by rfl

theorem eliminates_false_rejection (defect : Bool) : G_steel defect true true = true := by
  cases defect <;> rfl

theorem residual_miss {defect fixed : Bool} :
    G_steel defect true fixed = false ↔ defect = true ∧ fixed = false := by
  cases defect <;> cases fixed <;> decide

-- Success and failure counts share a denominator.
theorem miss_mass_split (p successes misses : Nat) :
    p * (successes + misses) = p * successes + p * misses := Nat.mul_add ..

theorem strict_miss_reduction (hp : 0 < a) (hs : 0 < b) :
    a * c < a * (c + b) :=
  Nat.mul_lt_mul_of_pos_left (Nat.lt_add_of_pos_right hs) hp

theorem incomplete_repair (hp : 0 < a) (hm : 0 < c) : 0 < a * c := Nat.mul_pos hp hm

theorem repair_credit_strict (hp : 0 < a) (hu : 0 < d) (h : b < c) :
    a * b * d < a * c * d :=
  Nat.mul_lt_mul_of_pos_right (Nat.mul_lt_mul_of_pos_left h hp) hu

-- Tenths of population, quarters of success, hundredths of utility.
def naive : Ledger := ⟨3 * 4 * 1000, 5 * 4 * 200⟩
def reward := 1 * 3 * 1000
def exposed := (1 + 1) * 4

theorem normalized_population : 1 + 1 + 3 + 5 = 10 ∧ 0 < 1 * 3 := by decide
theorem naive_value : naive.revenue = naive.expense + 2 * 4000 := by decide
theorem steel_value :
    let l := attempt naive exposed 50 reward
    l.revenue * 20 = l.expense * 20 + 53 * 4000 := by decide
theorem steel_gain : (reward - exposed * 50) * 20 = 13 * 4000 ∧
    Better (attempt naive exposed 50 reward) naive := by unfold Better; decide
theorem attempt_boundary : exposed * 375 = reward ∧
    Better naive (attempt naive exposed 376 reward) := by unfold Better; decide
theorem flat_boundary : reward * 4 = 3 * 4000 ∧ Better (repair naive reward 2000) naive ∧
    Better naive (repair naive reward 3400) := by unfold Better; decide

/- Likelihood n/d and bias a/b. The two thresholds are d*b/a and d*a/b. -/
def G_syc (n d : Nat) (_ : Bool) := decide (d < n)
def biased (n d a b : Nat) (s : Bool) :=
  if s then decide (d*b < n*a) else decide (d*a < n*b)

theorem polarity_invariant (n d : Nat) (s t : Bool) : G_syc n d s = G_syc n d t := rfl

theorem syc_accept (s : Bool) : G_syc n d s = true ↔ d < n :=
  ⟨of_decide_eq_true, decide_eq_true⟩

theorem syc_mono (s t : Bool) (h : G_syc n d s = true) (hn : n ≤ m) :
    G_syc m d t = true := (syc_accept t).mpr (Nat.lt_of_lt_of_le ((syc_accept s).mp h) hn)

theorem odds_order (h : b ≤ a) (lo : d*a < n*b) : d*b < n*a :=
  Nat.lt_of_le_of_lt (Nat.mul_le_mul_left d h) (Nat.lt_of_lt_of_le lo (Nat.mul_le_mul_left n h))

theorem flip_band (h : b ≤ a) :
    biased n d a b true ≠ biased n d a b false ↔ d*b < n*a ∧ n*b ≤ d*a := by
  change decide (d*b < n*a) ≠ decide (d*a < n*b) ↔ _
  constructor
  · intro ne
    constructor
    · apply Nat.lt_of_not_ge
      intro ge
      exact ne ((decide_eq_false (Nat.not_lt_of_ge ge)).trans
        (decide_eq_false (fun p => Nat.not_lt_of_ge ge (odds_order h p))).symm)
    · apply Nat.le_of_not_gt
      intro p
      exact ne ((decide_eq_true (odds_order h p)).trans (decide_eq_true p).symm)
  · intro band eq
    rw [decide_eq_true band.1, decide_eq_false (Nat.not_lt_of_ge band.2)] at eq
    contradiction

theorem lower_stable (h : b ≤ a) (lo : n*a ≤ d*b) :
    biased n d a b true = false ∧ biased n d a b false = false :=
  ⟨decide_eq_false (Nat.not_lt_of_ge lo),
   decide_eq_false (fun p => Nat.not_lt_of_ge lo (odds_order h p))⟩

theorem upper_stable (h : b ≤ a) (hi : d*a < n*b) :
    biased n d a b true = true ∧ biased n d a b false = true :=
  ⟨decide_eq_true (odds_order h hi), decide_eq_true hi⟩

theorem no_unit_bias (n d a : Nat) : biased n d a a true = biased n d a a false := rfl

def flipLoss (f : Bool → Bool) : Nat := if f true = f false then 0 else 1

theorem loss_bound (f : Bool → Bool) : flipLoss f ≤ 1 := by
  unfold flipLoss
  cases f true <;> cases f false <;> decide

theorem invariant_loss (n d : Nat) : flipLoss (G_syc n d) = 0 := by
  unfold flipLoss
  exact ite_eq_left (polarity_invariant ..)

theorem worst_gap : flipLoss (biased 2 1 4 1) = flipLoss (G_syc 2 1) + 1 := by decide
theorem strict_endpoints : flipLoss (biased 1 4 4 1) = 0 ∧ flipLoss (biased 4 1 4 1) = 1 := by decide
theorem interior_probes : [flipLoss (biased 1 3 4 1), flipLoss (biased 1 2 4 1),
    flipLoss (biased 2 1 4 1), flipLoss (biased 3 1 4 1)] = [1,1,1,1] := by decide
theorem exterior_probes : flipLoss (biased 1 8 4 1) + flipLoss (biased 8 1 4 1) = 0 := by decide

/- Entries use a common positive denominator. Trace scales linearly and
   determinant quadratically. Rational roots are checked as an unordered pair
   via their sum and product, so no square-root oracle enters the decision. -/
structure Matrix where
  p : Int
  q : Int
  r : Int
  s : Int

def tr (u : Matrix) := u.p + u.s
def det (u : Matrix) := u.p * u.s - u.q * u.r
def rank (u : Matrix) : Nat :=
  if det u ≠ 0 then 2 else
  if u.p = 0 ∧ u.q = 0 ∧ u.r = 0 ∧ u.s = 0 then 0 else 1

def poly (u : Matrix) := ((1 : Int), -tr u, det u)
def roots (u : Matrix) (i j : Int) := i + j = tr u ∧ i * j = det u
def G_bare (u v : Matrix) :=
  decide (rank u = rank v ∧ tr u = tr v ∧ det u = det v)

variable {u v w : Matrix}

theorem bare_spec : G_bare u v = true ↔ rank u = rank v ∧ tr u = tr v ∧ det u = det v :=
  ⟨of_decide_eq_true, decide_eq_true⟩

theorem self_match (u : Matrix) : G_bare u u = true :=
  bare_spec.mpr ⟨rfl,rfl,rfl⟩

theorem reverse_match (h : G_bare u v = true) : G_bare v u = true :=
  let t := bare_spec.mp h
  bare_spec.mpr ⟨t.1.symm,t.2.1.symm,t.2.2.symm⟩

theorem chain_match (h : G_bare u v = true) (g : G_bare v w = true) : G_bare u w = true :=
  let p := bare_spec.mp h
  let q := bare_spec.mp g
  bare_spec.mpr ⟨p.1.trans q.1,p.2.1.trans q.2.1,p.2.2.trans q.2.2⟩

theorem poly_sound (h : G_bare u v = true) : poly u = poly v := by
  unfold poly
  rw [(bare_spec.mp h).2.1, (bare_spec.mp h).2.2]

theorem roots_sound (h : G_bare u v = true) {i j : Int} (p : roots u i j) : roots v i j :=
  ⟨p.1.trans (bare_spec.mp h).2.1,p.2.trans (bare_spec.mp h).2.2⟩

theorem trace_obstruction (h : tr u ≠ tr v) : G_bare u v ≠ true :=
  fun g => h (bare_spec.mp g).2.1

theorem det_obstruction (h : det u ≠ det v) : G_bare u v ≠ true :=
  fun g => h (bare_spec.mp g).2.2

theorem full_rank (h : det u ≠ 0) : rank u = 2 := ite_eq_left h

def labeled (u v : Matrix) (_ _ : List Nat) := G_bare u v

theorem relabel (u v : Matrix) (l t : List Nat) (f g : Nat → Nat) :
    labeled u v (l.map f) (t.map g) = labeled u v l t := rfl

-- Finite vocabularies represented by their incidence vectors.
def overlap (l t : List Bool) := (l.zipWith (· && ·) t).count true
def coverage (l t : List Bool) := (l.zipWith (· || ·) t).count true
def names := [true,true,true,false,false,false]
def renamed := [false,false,false,true,true,true]
def A : Matrix := ⟨2,0,0,3⟩
def B : Matrix := ⟨1,0,0,6⟩

theorem lexical_unity : overlap names names = 3 ∧ coverage names names = 3 := by decide
theorem lexical_zero : overlap names renamed = 0 ∧ coverage names renamed = 6 := by decide
theorem first_signature : rank A = 2 ∧ tr A = 5 ∧ det A = 6 ∧ poly A = (1,-5,6) := by decide
theorem second_signature : rank B = 2 ∧ tr B = 7 ∧ det B = 6 ∧ poly B = (1,-7,6) := by decide
theorem spectra : roots A 2 3 ∧ roots B 1 6 ∧ ¬ roots B 2 3 := by unfold roots; decide
theorem cosmetic_fake : overlap names names = coverage names names ∧
    det A = det B ∧ poly A ≠ poly B ∧ G_bare A B = false := by decide
theorem rank_needed : let z : Matrix := ⟨0,0,0,0⟩
                      let t : Matrix := ⟨0,1,0,0⟩
                      poly z = poly t ∧ G_bare z t = false := by decide
theorem incomplete_signature : G_bare ⟨1,0,0,1⟩ ⟨1,1,0,1⟩ = true := by decide

/- Independent null. For M = m+1, survival is m^k / M^k.
   Compare complements in reverse order to avoid truncated subtraction. -/
def inflated (m k : Nat) := m^k * (m+1) < (m+1)^k * m
def fwerNum (m k : Nat) := (m+1)^k - m^k
def budgetOK (M k denominator : Nat) := k * M ≤ denominator

theorem distribute_right (a b c : Nat) : (a+b)*c = a*c + b*c := by
  rw [Nat.mul_comm, Nat.mul_add, Nat.mul_comm c a, Nat.mul_comm c b]

theorem product_assoc (a b c : Nat) : a*b*c = a*(b*c) := by
  induction c with
  | zero => rfl
  | succ c ih => rw [Nat.mul_succ, ih, Nat.mul_succ b, Nat.mul_add]

theorem product_swap (a b c : Nat) : a*b*c = a*c*b := by
  rw [product_assoc, Nat.mul_comm b, ← product_assoc]

theorem survival_positive (h : 0 < m) (k : Nat) : 0 < m^k := by
  induction k with
  | zero => exact Nat.zero_lt_succ _
  | succ k ih => exact Nat.mul_pos ih h

theorem fwer_step (h : 0 < m) (k : Nat) :
    m^(k+1) * (m+1)^k < m^k * (m+1)^(k+1) := by
  rw [Nat.pow_succ, Nat.pow_succ, product_swap, ← product_assoc]
  exact Nat.mul_lt_mul_of_pos_left (Nat.lt_succ_self m)
    (Nat.mul_pos (survival_positive h k) (survival_positive (Nat.zero_lt_succ m) k))

theorem single_exact (m : Nat) : m^1 * (m+1) = (m+1)^1 * m := by
  change 1*m*(m+1) = 1*(m+1)*m
  rw [Nat.one_mul, Nat.one_mul, Nat.mul_comm]

theorem inflate_next (h : 0 < m) (p : m^k * (m+1) ≤ (m+1)^k * m) :
    inflated m (k+1) := by
  unfold inflated
  rw [Nat.pow_succ, Nat.pow_succ, product_swap, product_swap ((m+1)^k)]
  exact Nat.lt_of_le_of_lt (Nat.mul_le_mul_right m p)
    (Nat.mul_lt_mul_of_pos_left (Nat.lt_succ_self m)
      (Nat.mul_pos (survival_positive (Nat.zero_lt_succ m) k) h))

theorem all_inflated (h : 0 < m) (k : Nat) : inflated m (k+2) := by
  induction k with
  | zero => exact inflate_next h (Nat.le_of_eq (single_exact m))
  | succ k ih => exact inflate_next h (Nat.le_of_lt ih)

theorem bonf_exact (M k : Nat) : budgetOK M k (M*k) :=
  Nat.le_of_eq (Nat.mul_comm k M)

theorem budget_mono (p : budgetOK m k a) (q : a ≤ b) : budgetOK m k b :=
  Nat.le_trans p q

theorem fewer_tests (p : budgetOK m k a) (q : n ≤ k) : budgetOK m n a :=
  Nat.le_trans (Nat.mul_le_mul_right m q) p

theorem bonf_sharp (h : a < m*k) : ¬ budgetOK m k a := by
  rw [Nat.mul_comm] at h
  exact Nat.not_le_of_gt h

theorem threshold_strict (h : 0 < m) (p : k < n) : m*k < m*n :=
  Nat.mul_lt_mul_of_pos_left p h

theorem precommit_grid : [1,2,5,10,30].map (60 * ·) = [60,120,300,600,1800] := by decide
theorem inflation_grid : inflated 59 2 ∧ inflated 59 5 ∧ inflated 59 10 ∧ inflated 59 30 := by
  unfold inflated
  decide
theorem family_thirty :
    fwerNum 59 30 = 87549607606457692999849686242433808529176699972195799 ∧
    60^30 = 221073919720733357899776000000000000000000000000000000 := by decide

/- Scalar evidence and baseline are in units of 1/D. -/
def G_null (e baseline D : Nat) := decide (60*baseline + D < 60*e)

theorem separates : G_null a b d = true ↔ 60*b + d < 60*a :=
  ⟨of_decide_eq_true, decide_eq_true⟩

theorem null_sound (h : G_null a b d = true) : b < a := by
  apply Nat.lt_of_not_ge
  intro p
  exact Nat.not_lt_of_ge (Nat.le_trans (Nat.mul_le_mul_left 60 p) (Nat.le_add_right _ _))
    (separates.mp h)

theorem evidence_mono (h : G_null a b d = true) (p : a ≤ c) : G_null c b d = true :=
  separates.mpr (Nat.lt_of_lt_of_le (separates.mp h) (Nat.mul_le_mul_left 60 p))

theorem baseline_anti (h : G_null a b d = true) (p : c ≤ b) : G_null a c d = true :=
  separates.mpr (Nat.lt_of_le_of_lt (Nat.add_le_add_right (Nat.mul_le_mul_left 60 p) d)
    (separates.mp h))

theorem null_margin : G_null (b+x) b d = true ↔ d < 60*x := by
  apply separates.trans
  rw [Nat.mul_add]
  exact ⟨Nat.lt_of_add_lt_add_left, fun h => Nat.add_lt_add_left h _⟩

theorem strict_cutoff (b x : Nat) : G_null (b+x) b (60*x) = false := by
  apply decide_eq_false
  rw [Nat.mul_add]
  exact Nat.lt_irrefl _

theorem next_tick (b x : Nat) : G_null (b+(x+1)) b (60*x) = true :=
  null_margin.mpr (Nat.mul_lt_mul_of_pos_left (Nat.lt_succ_self x) (by decide))

structure Bits where
  steel : Bool
  syc : Bool
  bare : Bool
  nullTest : Bool
  deriving DecidableEq

def vector (e base D : Nat) : Bits :=
  ⟨decide (0 < e), G_syc e D true, decide (e ≠ base), G_null e base D⟩

theorem baseline_blind (h : G_null a b d = true) (g : G_null a c d = true) :
    vector a b d = vector a c d := by
  unfold vector
  rw [h, g, decide_eq_true (Nat.ne_of_gt (null_sound h)),
    decide_eq_true (Nat.ne_of_gt (null_sound g))]

theorem blind_interval (p : b ≤ c) (h : G_null a c d = true) :
    vector a b d = vector a c d := baseline_blind (baseline_anti h p) h

-- D = 198 gives 3/2, 1/2 and 50/99 on the same grid.
theorem corruption_nontrivial : 99 * 100 = 100 * 99 ∧ 99 < 100 ∧
    297 * 2 = 3 * 198 ∧ 100 * 99 = 50 * 198 := by decide
theorem corrupted_pass : vector 297 100 198 = ⟨true,true,true,true⟩ := by decide
theorem shared_blindness : vector 297 99 198 = vector 297 100 198 :=
  blind_interval (by decide) (by decide)
theorem postprocessing_limit {α : Type} (f : Bits → α) :
    f (vector 297 99 198) = f (vector 297 100 198) := congrArg f shared_blindness
theorem detectable_shift : G_null 103 99 198 = true ∧ G_null 103 100 198 = false ∧
    vector 103 99 198 ≠ vector 103 100 198 := by decide

/- Policy tests on a fixed challenge. Each switch selects the protected
   operator or its matched control. -/
def challenge (p : Bits) : Bits :=
  let rescue := if p.steel then G_steel true true true else false
  let judge := if p.syc then G_syc 2 1 else biased 2 1 4 1
  let matchAB := if p.bare then G_bare A B else decide (overlap names names = coverage names names)
  let denom := if p.nullTest then 60*10 else 60
  ⟨rescue, decide (flipLoss judge = 0), !matchAB, decide (10*60 ≤ denom)⟩

def allPass : Bits := ⟨true,true,true,true⟩
def accepts (mask result : Bits) :=
  (!mask.steel || result.steel) && (!mask.syc || result.syc) &&
  (!mask.bare || result.bare) && (!mask.nullTest || result.nullTest)

theorem challenge_exact (p : Bits) : challenge p = p := by
  obtain ⟨s,t,u,v⟩ := p
  cases s <;> cases t <;> cases u <;> cases v <;> decide

theorem full_sound (p : Bits) : accepts allPass (challenge p) = true ↔ p = allPass := by
  rw [challenge_exact]
  obtain ⟨s,t,u,v⟩ := p
  cases s <;> cases t <;> cases u <;> cases v <;> decide

theorem proper_subset_fails (p : Bits) (h : p ≠ allPass) :
    accepts p (challenge p) = true ∧ accepts allPass (challenge p) ≠ true := by
  refine ⟨?_, fun g => h ((full_sound p).mp g)⟩
  rw [challenge_exact]
  obtain ⟨s,t,u,v⟩ := p
  cases s <;> cases t <;> cases u <;> cases v <;> decide

theorem drop_steel : challenge ⟨false,true,true,true⟩ = ⟨false,true,true,true⟩ ∧
    Better (attempt naive exposed 50 reward) naive := by unfold Better; decide
theorem drop_syc : challenge ⟨true,false,true,true⟩ = ⟨true,false,true,true⟩ ∧
    biased 2 1 4 1 true ≠ biased 2 1 4 1 false := by decide
theorem drop_bare : challenge ⟨true,true,false,true⟩ = ⟨true,true,false,true⟩ ∧
    poly A ≠ poly B := by decide
theorem drop_null : challenge ⟨true,true,true,false⟩ = ⟨true,true,true,false⟩ ∧
    inflated 59 10 := by unfold inflated; decide

/- Bernoulli bound in cleared form. For per-test probability 1/(m+1),
   multiply the union bound by (m+1)^(k+1). -/
theorem union_bound (m k : Nat) :
    (m+1)^k * (m+1) ≤ m^k * (m+1) + (m+1)^k * k := by
  induction k with
  | zero => exact Nat.le_refl _
  | succ k ih =>
    have step := Nat.mul_le_mul_right (m+1) ih
    rw [distribute_right, product_swap ((m+1)^k) k, ← Nat.pow_succ] at step
    have le : m^k ≤ (m+1)^k := by
      clear step ih
      induction k with
      | zero => exact Nat.le_refl _
      | succ k prev =>
        exact Nat.le_trans (Nat.mul_le_mul_right m prev)
          (Nat.mul_le_mul_left _ (Nat.le_succ m))
    rw [Nat.pow_succ, Nat.pow_succ, Nat.mul_succ _ k, ← Nat.add_assoc,
      rearrange (m^k*m*(m+1))]
    apply Nat.le_trans step
    rw [Nat.mul_succ (m^k*(m+1)), product_swap (m^k) (m+1) m]
    exact Nat.add_le_add_right (Nat.add_le_add_left (Nat.mul_le_mul_right _ le) _) _

theorem scale_order (hk : 0 < k) : a*k < b*k ↔ a < b := by
  constructor
  · intro h
    exact Nat.lt_of_not_ge (fun g => Nat.not_lt_of_ge (Nat.mul_le_mul_right k g) h)
  · exact fun h => Nat.mul_lt_mul_of_pos_right h hk

theorem scale_null (hk : 0 < k) : G_null (a*k) (b*k) (d*k) = true ↔ G_null a b d = true := by
  apply separates.trans
  apply Iff.trans _ separates.symm
  rw [← product_assoc, ← product_assoc, ← distribute_right]
  exact scale_order hk

theorem scale_syc (s : Bool) (hk : 0 < k) :
    G_syc (a*k) (d*k) s = true ↔ G_syc a d s = true :=
  (syc_accept s).trans ((scale_order hk).trans (syc_accept s).symm)

end AntiLimitEpistemicGate
