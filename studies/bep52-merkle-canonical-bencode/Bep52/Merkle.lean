import Init

namespace Bep52

def nextPow2 : Nat → Nat
  | 0 => 1
  | n+1 => if nextPow2 n < n+1 then 2 * nextPow2 n else nextPow2 n

def IsPow2 (p : Nat) := ∃ h : Nat, p = 2^h
def padCount (n : Nat) := nextPow2 n - n

theorem bounds (n : Nat) :
    n+1 ≤ nextPow2 (n+1) ∧ nextPow2 (n+1) < 2*(n+1) ∧ IsPow2 (nextPow2 (n+1)) := by
  induction n with
  | zero => exact ⟨Nat.le_refl _, Nat.lt_succ_self _, 0, rfl⟩
  | succ n ih =>
    obtain ⟨lo, hi, h, eq⟩ := ih
    rw [nextPow2]
    split
    next lt =>
      have e := Nat.le_antisymm (Nat.le_of_lt_succ lt) lo
      rw [e]
      exact ⟨by rw [Nat.two_mul]; exact Nat.add_le_add_left (Nat.succ_pos n) _,
        Nat.mul_lt_mul_of_pos_left (Nat.lt_succ_self _) (by decide),
        h+1, by rw [Nat.pow_succ, Nat.mul_comm, ← eq, e]⟩
    next ge =>
      exact ⟨Nat.le_of_not_lt ge, Nat.lt_trans hi
        (Nat.mul_lt_mul_of_pos_left (Nat.lt_succ_self _) (by decide)), h, eq⟩

theorem cut (a b c : Nat) (p : 0 < c) (e : a < c+b) : a-b < c := by
  induction b generalizing a with
  | zero => exact e
  | succ b ih => cases a with
    | zero => rw [Nat.zero_sub]; exact p
    | succ a => rw [Nat.succ_sub_succ]; exact ih a (Nat.lt_of_succ_lt_succ e)

theorem congrArg2 {A B C : Type} (f : A → B → C) {a a' b b'} (e : a = a') (d : b = b') :
    f a b = f a' b' := by cases e; cases d; rfl

theorem padding (n : Nat) (pos : 0 < n) :
    n ≤ nextPow2 n ∧ nextPow2 n < 2*n ∧ IsPow2 (nextPow2 n) ∧ padCount n < n := by
  cases n with
  | zero => exact absurd pos (Nat.lt_irrefl _)
  | succ n =>
    obtain ⟨l,u,p⟩ := bounds n
    exact ⟨l,u,p, cut _ _ _ pos (by rw [Nat.two_mul] at u; exact u)⟩

inductive MTree (α : Type) : Nat → Type
  | leaf : α → MTree α 0
  | node {h} : MTree α h → MTree α h → MTree α (h+1)

variable {α : Type} {h : Nat} (H : α → α → α)

def root : {n : Nat} → MTree α n → α
  | _, .leaf x => x
  | _, .node l r => H (root l) (root r)

def zeroHash (z : α) : Nat → α
  | 0 => z
  | n+1 => H (zeroHash z n) (zeroHash z n)

def allZero (z : α) : {n : Nat} → MTree α n → Prop
  | _, .leaf x => x = z
  | _, .node l r => allZero z l ∧ allZero z r

theorem collapse (z : α) (t : MTree α h) (a : allZero z t) :
    root H t = zeroHash H z h := by
  induction t with
  | leaf => exact a
  | node l r il ir => exact congrArg2 H (il a.1) (ir a.2)

def InjectivePair := ∀ {a b c d}, H a b = H c d → a = c ∧ b = d

def Shape : (n : Nat) → MTree α n → Prop
  | 0, t => ∃ x, t = .leaf x
  | n+1, t => ∃ l r : MTree α n, t = .node l r

theorem shape (t : MTree α h) : Shape h t := by
  cases t with
  | leaf x => exact ⟨x,rfl⟩
  | node l r => exact ⟨l,r,rfl⟩

theorem rootInjective (inj : InjectivePair H) (t u : MTree α h)
    (e : root H t = root H u) : t = u := by
  induction t with
  | leaf x => obtain ⟨y, rfl⟩ := shape u; exact congrArg MTree.leaf e
  | node l r il ir =>
    obtain ⟨a,b,rfl⟩ := shape u
    have p := inj (a := root H l) (b := root H r) (c := root H a) (d := root H b) e
    exact congrArg2 MTree.node (il a p.1) (ir b p.2)

-- Root-first sibling paths. The index is local to each subtree.
inductive Path (α : Type) : Nat → Type
  | stop : Path α 0
  | step {n} : α → Path α n → Path α (n+1)

def leafAt : {n : Nat} → MTree α n → Nat → α
  | _, .leaf x, _ => x
  | n+1, .node l r, i => if i < 2^n then leafAt l i else leafAt r (i - 2^n)

theorem leafAgreement (inj : InjectivePair H) (t u : MTree α h)
    (e : root H t = root H u) (i : Fin (2^h)) : leafAt t i = leafAt u i :=
  congrArg (fun v => leafAt v i) (rootInjective H inj t u e)

def extractProof : {n : Nat} → MTree α n → Nat → Path α n
  | _, .leaf _, _ => .stop
  | n+1, .node l r, i => if i < 2^n then .step (root H r) (extractProof l i)
    else .step (root H l) (extractProof r (i - 2^n))

def foldProof : {n : Nat} → Nat → α → Path α n → α
  | _, _, x, .stop => x
  | n+1, i, x, .step s p => if i < 2^n then H (foldProof i x p) s
    else H s (foldProof (i - 2^n) x p)

def verifyProof [DecidableEq α] (r : α) (i : Fin (2^h)) (x : α) (p : Path α h) :=
  decide (foldProof H i x p = r)

theorem complete (t : MTree α h) (i : Nat) :
    foldProof H i (leafAt t i) (extractProof H t i) = root H t := by
  induction t generalizing i with
  | leaf => rfl
  | node l r il ir =>
    rw [leafAt, extractProof, root]
    split
    next lt => rw [foldProof, ite_eq_left lt, il]
    next ge => rw [foldProof, ite_eq_right ge, ir]

theorem pathInjective (inj : InjectivePair H) (p : Path α h) (i : Nat) (x y : α)
    (e : foldProof H i x p = foldProof H i y p) : x = y := by
  induction p generalizing i with
  | stop => exact e
  | step s p ih =>
    rw [foldProof, foldProof] at e
    split at e
    next lt => exact ih i (inj e).1
    next ge => exact ih _ (inj e).2

theorem sound (inj : InjectivePair H) (t : MTree α h) (i : Nat) (x : α)
    (e : foldProof H i x (extractProof H t i) = root H t) : x = leafAt t i :=
  pathInjective H inj _ i x _ (e.trans (complete H t i).symm)

end Bep52
