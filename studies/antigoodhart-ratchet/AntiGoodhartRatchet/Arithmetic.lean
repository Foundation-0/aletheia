import Init

/-! Elementary arithmetic without propositional extensionality. -/
namespace Ratchet

private def diff := Int.subNatNat

private theorem shift (a b k : Nat) : diff (a+k) (b+k) = diff a b := by
  induction k with
  | zero => rfl
  | succ k ih =>
    change Int.subNatNat (a+k).succ (b+k).succ = _
    unfold Int.subNatNat
    rw [Nat.succ_sub_succ_eq_sub, Nat.succ_sub_succ_eq_sub]
    exact ih

private theorem pos (a : Nat) : diff a 0 = Int.ofNat a := by
  unfold diff Int.subNatNat
  rw [Nat.zero_sub, Nat.sub_zero]

private theorem addForm (x y : Int) :
    x + y = diff (x.toNat + y.toNat) ((-x).toNat + (-y).toNat) := by
  cases x with
  | ofNat a =>
    cases y with
    | ofNat b =>
      cases a <;> cases b <;> exact (pos _).symm
    | negSucc b =>
      rw [show (-Int.ofNat a).toNat = 0 from by cases a <;> rfl, Nat.zero_add]
      cases a <;> rfl
  | negSucc a =>
    cases y with
    | ofNat b =>
      rw [show (Int.negSucc a).toNat = 0 from rfl, Nat.zero_add]
      cases b <;> rfl
    | negSucc b =>
      change Int.negSucc (a+b).succ = diff 0 (a.succ + b.succ)
      rw [Nat.succ_add]
      rfl

private theorem reprInt (x : Int) : diff x.toNat (-x).toNat = x := by
  cases x with
  | ofNat a => cases a <;> exact pos _
  | negSucc a => rfl

private theorem normalize (a b : Nat) :
    ∃ k, a = (diff a b).toNat + k ∧ b = (-(diff a b)).toNat + k := by
  cases Nat.le_total a b with
  | inl h =>
    obtain ⟨k,rfl⟩ := Nat.le.dest h
    rw [Nat.add_comm a k, show diff a (k+a) = diff 0 k from by
      exact (congrArg (fun n => diff n (k+a)) (Nat.zero_add a).symm).trans (shift 0 k a)]
    refine ⟨a, ?_, ?_⟩
    · cases k <;> exact (Nat.zero_add a).symm
    · cases k <;> rfl
  | inr h =>
    obtain ⟨k,rfl⟩ := Nat.le.dest h
    rw [Nat.add_comm b k, show diff (k+b) b = diff k 0 from by
      exact (congrArg (diff (k+b)) (Nat.zero_add b).symm).trans (shift k 0 b), pos]
    refine ⟨b, rfl, ?_⟩
    cases k <;> exact (Nat.zero_add b).symm

private theorem swap (a b c d : Nat) :
    (a+b)+(c+d) = (a+c)+(b+d) := by
  rw [Nat.add_assoc, ← Nat.add_assoc b, Nat.add_comm b c, Nat.add_assoc c, Nat.add_assoc]

private theorem combine (a b c d : Nat) :
    diff a b + diff c d = diff (a+c) (b+d) := by
  obtain ⟨k, ha, hb⟩ := normalize a b
  obtain ⟨l, hc, hd⟩ := normalize c d
  exact (addForm _ _).trans ((shift _ _ (k+l)).symm.trans
    (congr (congrArg diff ((swap _ _ _ _).trans (congr (congrArg Nat.add ha.symm) hc.symm)))
      ((swap _ _ _ _).trans (congr (congrArg Nat.add hb.symm) hd.symm))))

theorem zAssoc (x y z : Int) : (x+y)+z = x+(y+z) := by
  obtain ⟨a,b,hx⟩ : ∃ a b, x = diff a b := ⟨_,_,(reprInt x).symm⟩
  obtain ⟨c,d,hy⟩ : ∃ c d, y = diff c d := ⟨_,_,(reprInt y).symm⟩
  obtain ⟨e,f,hz⟩ : ∃ e f, z = diff e f := ⟨_,_,(reprInt z).symm⟩
  rw [hx,hy,hz,combine,combine,combine,combine,Nat.add_assoc,Nat.add_assoc b]

theorem zComm (x y : Int) : x+y = y+x := by
  rw [addForm, addForm y, Nat.add_comm, Nat.add_comm (-x).toNat]

theorem zCancel (x : Int) : x - x = 0 := by
  change x + -x = 0
  rw [addForm, Int.neg_neg, Nat.add_comm (-x).toNat]
  have h := shift 0 0 (x.toNat + (-x).toNat)
  rw [Nat.zero_add] at h
  exact h

theorem zChain (x y z : Int) : (x-y)+(y-z) = x-z := by
  change (x + -y) + (y + -z) = x + -z
  rw [← zAssoc, zAssoc x, zComm (-y), show y + -y = 0 from zCancel y, Int.add_zero]

theorem zRestore (x y : Int) : (x-y)+y = x := by
  change (x + -y) + y = x
  rw [zAssoc, zComm (-y), show y + -y = 0 from zCancel y, Int.add_zero]

theorem zUndo (x y : Int) : (x+y)-y = x := by
  change (x+y) + -y = x
  rw [zAssoc, show y + -y = 0 from zCancel y, Int.add_zero]

theorem zRefl (x : Int) : x ≤ x := by
  change Int.NonNeg (x-x)
  rw [zCancel]
  exact .mk 0

theorem zGap {x y : Int} (h : x ≤ y) : ∃ n : Nat, y-x = ↑n := by
  have aux : ∀ t : Int, t.NonNeg → ∃ n : Nat, t = ↑n := by
    intro t ht
    cases ht with | mk n => exact ⟨n,rfl⟩
  exact aux _ h

theorem zLe {x y : Int} {n : Nat} (h : y-x = ↑n) : x ≤ y := by
  change Int.NonNeg (y-x)
  rw [h]
  exact .mk n

theorem zTrans {x y z : Int} (h : x ≤ y) (g : y ≤ z) : x ≤ z := by
  obtain ⟨a,ha⟩ := zGap g
  obtain ⟨b,hb⟩ := zGap h
  apply zLe (n := a+b)
  rw [← zChain z y x,ha,hb]
  rfl

theorem zAdvance (x : Int) (n : Nat) : x ≤ x + ↑n := by
  apply zLe (n := n)
  rw [zComm, zUndo]

theorem zWeak {x y : Int} (h : x < y) : x ≤ y := zTrans (zAdvance x 1) h

theorem zReverse (x y : Int) : y-x = -(x-y) := by
  have h := zChain y x y
  rw [zCancel] at h
  exact (zUndo (y-x) (x-y)).symm.trans (by rw [h]; exact (zComm 0 _).trans (Int.add_zero _))

theorem zFloor (a h b : Int) : a-b ≤ h ↔ a-h ≤ b := by
  change Int.NonNeg (h-(a-b)) ↔ Int.NonNeg (b-(a-h))
  have e : h-(a-b) = b-(a-h) := by
    change h + -(a-b) = b + -(a-h)
    rw [← zReverse, ← zReverse]
    change h + (b + -a) = b + (h + -a)
    rw [← zAssoc, zComm h, zAssoc]
  rw [e]

theorem zZeroLoss {x y : Int} (h : (x-y).toNat = 0) : x ≤ y := by
  change Int.NonNeg (y-x)
  rw [zReverse]
  generalize x-y = t at *
  cases t with
  | ofNat n =>
    change n = 0 at h
    subst n
    exact .mk 0
  | negSucc n => exact .mk n.succ

theorem zLossBound (x y : Int) : x-y ≤ ↑(x-y).toNat := by
  generalize x-y = t
  cases t with
  | ofNat n => exact zRefl _
  | negSucc n =>
    apply zLe (n := n.succ)
    change (0 : Int) + Int.ofNat n.succ = Int.ofNat n.succ
    rw [zComm, Int.add_zero]

theorem zCastLe {a b : Nat} (h : a ≤ b) : (a : Int) ≤ ↑b := by
  obtain ⟨k,rfl⟩ := Nat.le.dest h
  exact zAdvance a k

theorem zAddLe {x y a b : Int} (h : x ≤ a) (g : y ≤ b) : x+y ≤ a+b := by
  obtain ⟨k,hk⟩ := zGap h
  obtain ⟨l,hl⟩ := zGap g
  have ha := zRestore a x
  have hb := zRestore b y
  rw [hk] at ha
  rw [hl] at hb
  rw [← ha, ← hb, zComm (↑k), zComm (↑l), zAssoc, ← zAssoc (↑k), zComm (↑k) y,
    zAssoc y, ← zAssoc]
  exact zAdvance _ (k+l)

theorem zPotential {x y p : Int} (h : x < y) (g : y ≤ p) :
    (p-y).toNat < (p-x).toNat := by
  obtain ⟨a,ha⟩ := zGap g
  obtain ⟨b,hb⟩ := zGap (x := x+1) h
  have e : x+1-x = 1 := by rw [zComm, zUndo]
  rw [← zChain p y x, ← zChain y (x+1) x, ha, hb, e]
  exact Nat.add_lt_add_left (Nat.zero_lt_succ b) a

end Ratchet
