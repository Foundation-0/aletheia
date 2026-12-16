import Init
namespace Codec
abbrev Bytes := List Nat
inductive BVal where
  | bint : Int → BVal
  | bbytes : Bytes → BVal
  | blist : List BVal → BVal
  | bdict : List (Bytes × BVal) → BVal

-- Increment the quotient and units digit together, carrying at ten.
def units : Nat → Nat × Nat
  | 0 => (0,0)
  | n+1 => let (q,r) := units n
           if r+1 < 10 then (q,r+1) else (q+1,0)

theorem splitTen (n : Nat) : (units n).2 < 10 ∧ 10*(units n).1 + (units n).2 = n := by
  induction n with
  | zero => exact ⟨by decide,rfl⟩
  | succ n ih =>
    rw [units]
    generalize units n = p at *
    cases p with
    | mk q r =>
      change r < 10 ∧ 10*q + r = n at ih
      dsimp only
      split
      next lt => exact ⟨lt, congrArg Nat.succ ih.2⟩
      next ge =>
        have e := Nat.le_antisymm ih.1 (Nat.le_of_not_lt ge)
        exact ⟨show 0 < 10 by decide, (Nat.mul_succ 10 q).trans
          ((congrArg (10*q + ·) e.symm).trans (congrArg Nat.succ ih.2))⟩

def decimal : Nat → Nat → Bytes → Bytes
  | 0, _, r => r
  | f+1, n, r =>
    let (q,d) := units n
    if q = 0 then (48+d)::r else decimal f q ((48+d)::r)

def scan : Bytes → Nat → Nat × Bytes
  | [], a => (a,[])
  | c::cs, a => if c < 58 then scan cs (10*a+(c-48)) else (a,c::cs)

theorem unshift (d k : Nat) : k+d-k = d := by
  induction k with
  | zero => rw [Nat.zero_add]; rfl
  | succ k ih => rw [Nat.succ_add, Nat.succ_sub_succ]; exact ih

theorem readDigits (f n : Nat) (ok : n < f) (r : Bytes) :
    scan (decimal f n r) 0 = scan r n := by
  induction f generalizing n r with
  | zero => exact absurd ok (Nat.not_lt_zero _)
  | succ f ih =>
    have a := splitTen n
    rw [decimal]
    generalize units n = p at *
    cases p with
    | mk q d =>
      change d < 10 ∧ 10*q+d = n at a
      have digit : 48+d < 58 := Nat.add_lt_add_left a.1 48
      dsimp only
      split
      next eq =>
        subst q
        rw [scan, ite_eq_left digit, unshift, a.2]
      next ne =>
        have lt : q < n := by
          rw [← a.2]
          exact Nat.lt_of_lt_of_le
            (show q < 10*q from by
              have h := Nat.mul_lt_mul_of_pos_right (show 1 < 10 by decide) (Nat.pos_of_ne_zero ne)
              rw [Nat.one_mul] at h
              exact h) (Nat.le_add_right _ _)
        rw [ih q (Nat.lt_of_lt_of_le lt (Nat.le_of_lt_succ ok)), scan, ite_eq_left digit,
          unshift, a.2]

def digits (n : Nat) := decimal (n+1) n

def Starts (b : Bytes) := ∃ c cs, b = c::cs ∧ 48 ≤ c ∧ c < 58

theorem starts (n : Nat) (r : Bytes) :
    Starts (digits n r) := by
  suffices h : ∀ f n r, n < f → Starts (decimal f n r) from
    h _ _ _ (Nat.lt_succ_self _)
  intro f
  induction f with
  | zero => exact fun n _ e => absurd e (Nat.not_lt_zero n)
  | succ f ih =>
    intro n r ok
    have a := splitTen n
    rw [decimal]
    generalize units n = p at *
    cases p with
    | mk q d =>
      change d < 10 ∧ 10*q+d = n at a
      dsimp only
      split
      next => exact ⟨_,_,rfl,Nat.le_add_right _ _,Nat.add_lt_add_left a.1 48⟩
      next ne =>
        have h := Nat.mul_lt_mul_of_pos_right (show 1 < 10 by decide) (Nat.pos_of_ne_zero ne)
        rw [Nat.one_mul] at h
        apply ih
        apply Nat.lt_of_lt_of_le _ (Nat.le_of_lt_succ ok)
        rw [← a.2]
        exact Nat.lt_of_lt_of_le h (Nat.le_add_right _ _)

def number : Int → Bytes → Bytes
  | .ofNat n, r => digits n (101::r)
  | .negSucc n, r => 45::digits (n+1) (101::r)

def readInt (b : Bytes) : Int × Bytes :=
  if b.headD 0 < 48 then let p := scan b.tail 0; (.negSucc (p.1.pred), p.2.tail)
  else let p := scan b 0; (.ofNat p.1, p.2.tail)

theorem scanned (n c : Nat) (r : Bytes) (e : 58 ≤ c) :
    scan (digits n (c::r)) 0 = (n,c::r) := by
  rw [digits, readDigits _ _ (Nat.lt_succ_self _), scan, ite_eq_right (Nat.not_lt_of_ge e)]

theorem integerRoundTrip (i : Int) (r : Bytes) : readInt (number i r) = (i,r) := by
  cases i with
  | negSucc n =>
    change (Int.negSucc (scan (digits (n+1) (101::r)) 0).1.pred,
      (scan (digits (n+1) (101::r)) 0).2.tail) = _
    rw [scanned _ _ _ (by decide)]
    rfl
  | ofNat n =>
    obtain ⟨c,cs,e,l,_⟩ := starts n (101::r)
    have h := scanned n 101 r (by decide)
    rw [e] at h
    rw [number,e,readInt,ite_eq_right (show ¬ (c::cs).headD 0 < 48 from Nat.not_lt_of_ge l)]
    rw [h]; rfl

def string (k r : Bytes) := digits k.length (58::(k ++ r))

def grab : Nat → Bytes → Bytes × Bytes
  | n+1, c::cs => let p := grab n cs; (c::p.1,p.2)
  | 0, b => ([],b)
  | _+1, [] => ([],[])

def readString (b : Bytes) := let p := scan b 0; grab p.1 p.2.tail

theorem stringRoundTrip (k r : Bytes) : readString (string k r) = (k,r) := by
  unfold readString string
  rw [scanned _ _ _ (by decide)]
  change grab k.length (k ++ r) = _
  induction k with
  | nil => rfl
  | cons c cs ih =>
    change (c::(grab cs.length (cs ++ r)).1,(grab cs.length (cs ++ r)).2) = _
    rw [ih]

mutual
  def emit : BVal → Bytes → Bytes
    | .bint i, r => 105::number i r
    | .bbytes k, r => string k r
    | .blist xs, r => 108::items xs r
    | .bdict xs, r => 100::entries xs r
  def items : List BVal → Bytes → Bytes
    | [], r => 101::r
    | x::xs, r => emit x (items xs r)
  def entries : List (Bytes × BVal) → Bytes → Bytes
    | [], r => 101::r
    | (k,x)::xs, r => string k (emit x (entries xs r))
end

def encode (v : BVal) := emit v []

structure Readers where
  many : Bytes → List BVal × Bytes
  fields : Bytes → List (Bytes × BVal) × Bytes

def one (s : Readers) (b : Bytes) : BVal × Bytes :=
  if b.headD 0 < 58 then let p := readString b; (.bbytes p.1,p.2)
  else if b.headD 0 = 105 then let p := readInt b.tail; (.bint p.1,p.2)
  else if b.headD 0 = 108 then let p := s.many b.tail; (.blist p.1,p.2)
  else let p := s.fields b.tail; (.bdict p.1,p.2)

def readers : Nat → Readers
  | 0 => ⟨fun b => ([],b),fun b => ([],b)⟩
  | f+1 =>
    let s := readers f
    ⟨fun b =>
      if b.headD 0 = 101 then ([],b.tail)
      else
        let p := one s b
        let q := s.many p.2
        (p.1::q.1,q.2),
     fun b =>
      if b.headD 0 = 101 then ([],b.tail)
      else
        let k := readString b
        let p := one s k.2
        let q := s.fields p.2
        ((k.1,p.1)::q.1,q.2)⟩

theorem decimalAppend (f n : Nat) (a b : Bytes) :
    decimal f n (a ++ b) = decimal f n a ++ b := by
  induction f generalizing n a with
  | zero => rfl
  | succ f ih =>
    rw [decimal,decimal]
    cases units n
    dsimp only
    split
    next => rfl
    next => exact ih _ (_::a)

theorem assoc (k a b : Bytes) : k ++ (a ++ b) = (k ++ a) ++ b := by
  induction k with
  | nil => rfl
  | cons c _ ih => exact congrArg (c::·) ih

theorem strAppend (k a b : Bytes) : string k (a ++ b) = string k a ++ b := by
  unfold string digits
  rw [assoc]
  exact decimalAppend _ _ (58::(k ++ a)) b

theorem numAppend (i : Int) (a b : Bytes) : number i (a ++ b) = number i a ++ b := by
  cases i with
  | ofNat n => exact decimalAppend _ _ (101::a) b
  | negSucc n => exact congrArg (45::·) (decimalAppend _ _ (101::a) b)

theorem emitAppend (v : BVal) : ∀ a b, emit v (a ++ b) = emit v a ++ b := by
  apply BVal.rec
    (motive_1 := fun x => ∀ a b, emit x (a ++ b) = emit x a ++ b)
    (motive_2 := fun xs => ∀ a b, items xs (a ++ b) = items xs a ++ b)
    (motive_3 := fun xs => ∀ a b, entries xs (a ++ b) = entries xs a ++ b)
    (motive_4 := fun p => ∀ a b, emit p.2 (a ++ b) = emit p.2 a ++ b)
  · exact fun i a b => congrArg (105::·) (numAppend i a b)
  · exact strAppend
  · exact fun _ ih a b => congrArg (108::·) (ih a b)
  · exact fun _ ih a b => congrArg (100::·) (ih a b)
  · exact fun _ _ => rfl
  · intro x xs h t a b
    rw [items,t,h,items]
  · exact fun _ _ => rfl
  · intro p xs h t a b
    cases p
    rw [entries,t,h,strAppend,entries]
  · exact fun _ _ ih => ih

theorem grows (a b : Bytes) : b.length ≤ (a ++ b).length := by
  induction a with
  | nil => exact Nat.le_refl _
  | cons _ _ ih => exact Nat.le_succ_of_le ih

theorem strGrows (k b : Bytes) : b.length ≤ (string k b).length := by
  rw [show string k b = string k [] ++ b from strAppend k [] b]
  exact grows _ _

theorem nonEnd (v : BVal) (b : Bytes) :
    (emit v b).headD 0 ≠ 101 ∧ b.length < (emit v b).length := by
  have nz : (emit v b).headD 0 ≠ 101 := by
    cases v with
    | bbytes k =>
      obtain ⟨c,cs,e,_,h⟩ := starts k.length (58::(k ++ b))
      rw [emit,string,e]
      exact Nat.ne_of_lt (Nat.lt_trans h (show 58 < 101 by decide))
    | bint => exact (show 105 ≠ 101 by decide)
    | blist => exact (show 108 ≠ 101 by decide)
    | bdict => exact (show 100 ≠ 101 by decide)
  refine ⟨nz,?_⟩
  rw [show emit v b = encode v ++ b from emitAppend v [] b]
  have ne : encode v ≠ [] := by
    cases v with
    | bbytes k =>
      obtain ⟨c,cs,h,_,_⟩ := starts k.length (58::(k ++ []))
      rw [encode,emit,string,h]
      intro eq; contradiction
    | _ => intro eq; contradiction
  cases eq : encode v with
  | nil => exact absurd eq ne
  | cons c cs => exact Nat.succ_le_succ (grows cs b)

def Reads (v : BVal) := ∀ r f, (emit v r).length ≤ f+1 → one (readers f) (emit v r) = (v,r)

theorem reads (v : BVal) : Reads v := by
  apply BVal.rec (motive_1 := Reads)
    (motive_2 := fun xs => ∀ r f, (items xs r).length ≤ f →
      (readers f).many (items xs r) = (xs,r))
    (motive_3 := fun xs => ∀ r f, (entries xs r).length ≤ f →
      (readers f).fields (entries xs r) = (xs,r))
    (motive_4 := fun p => Reads p.2)
  · intro i r f _
    change (BVal.bint (readInt (number i r)).1,(readInt (number i r)).2) = _
    rw [integerRoundTrip]
  · intro k r f _
    have lt : (string k r).headD 0 < 58 := by
      obtain ⟨c,cs,e,_,h⟩ := starts k.length (58::(k ++ r))
      rw [string,e]; exact h
    rw [emit,one,ite_eq_left lt,stringRoundTrip]
  · intro xs ih r f le
    change (BVal.blist ((readers f).many (items xs r)).1,((readers f).many (items xs r)).2) = _
    rw [ih r f (Nat.le_of_succ_le_succ le)]
  · intro xs ih r f le
    change (BVal.bdict ((readers f).fields (entries xs r)).1,((readers f).fields (entries xs r)).2) = _
    rw [ih r f (Nat.le_of_succ_le_succ le)]
  · intro r f le
    cases f with
    | zero => exact absurd le (Nat.not_succ_le_zero _)
    | succ => rfl
  · intro x xs h t r f le
    rw [items] at *
    obtain ⟨ne,lt⟩ := nonEnd x (items xs r)
    cases f with
    | zero => exact absurd (Nat.lt_of_lt_of_le lt le) (Nat.not_lt_zero _)
    | succ f =>
      have l := Nat.le_of_lt_succ (Nat.lt_of_lt_of_le lt le)
      rw [readers]
      dsimp only
      rw [ite_eq_right ne,h _ _ le]
      exact congrArg (fun p : List BVal × Bytes => (x::p.1,p.2)) (t r f l)
  · intro r f le
    cases f with
    | zero => exact absurd le (Nat.not_succ_le_zero _)
    | succ => rfl
  · intro p xs h t r f le
    cases p with
    | mk k x =>
      rw [entries] at *
      let b := emit x (entries xs r)
      have ne : (string k b).headD 0 ≠ 101 := by
        obtain ⟨c,cs,e,_,lt⟩ := starts k.length (58::(k ++ b))
        rw [string,e]
        exact Nat.ne_of_lt (Nat.lt_trans lt (show 58 < 101 by decide))
      have lb := Nat.le_trans (strGrows k b) le
      have lt := Nat.lt_of_lt_of_le (nonEnd x (entries xs r)).2 lb
      cases f with
      | zero => exact absurd lt (Nat.not_lt_zero _)
      | succ f =>
        rw [readers]
        dsimp only
        rw [ite_eq_right ne,stringRoundTrip]
        change Reads x at h
        dsimp only
        rw [h _ _ lb]
        exact congrArg (fun q : List (Bytes × BVal) × Bytes => ((k,x)::q.1,q.2))
          (t r f (Nat.le_of_lt_succ lt))
  · exact fun _ _ ih => ih

def lex : Bytes → Bytes → Bool
  | [], [] => false
  | [], _::_ => true
  | _::_, [] => false
  | a::as, b::bs => if a = b then lex as bs else decide (a < b)

def octets (b : Bytes) := b.all (fun c => decide (c < 256))

mutual
  def valid : BVal → Bool
    | .bint _ => true
    | .bbytes k => octets k
    | .blist xs => validList xs
    | .bdict xs => validDict xs
  def validList : List BVal → Bool
    | [] => true
    | x::xs => valid x && validList xs
  def validDict : List (Bytes × BVal) → Bool
    | [] => true
    | (k,x)::xs => octets k && valid x && validDict xs &&
      (match xs with | [] => true | p::_ => lex k p.1)
end

def IsCanonical (v : BVal) := valid v = true

def same : Bytes → Bytes → Bool
  | [], [] => true
  | [], _::_ => false
  | _::_, [] => false
  | x::xs, y::ys => if x = y then same xs ys else false

theorem reflexive (b : Bytes) : same b b = true := by
  induction b with
  | nil => rfl
  | cons x xs ih => rw [same,ite_eq_left rfl,ih]

-- Check the entire consumed prefix against its canonical spelling.
def decode (b : Bytes) : Option (BVal × Bytes) :=
  let p := one (readers b.length) b
  if valid p.1 && same (emit p.1 p.2) b then some p else none

theorem roundTrip (v : BVal) (ok : IsCanonical v) (r : Bytes) :
    decode (encode v ++ r) = some (v,r) := by
  rw [show encode v ++ r = emit v r from (emitAppend v [] r).symm]
  unfold decode
  rw [reads v r _ (Nat.le_succ _)]
  change valid v = true at ok
  dsimp only
  rw [ok,reflexive]
  rfl

theorem prefixFree (x y : BVal) (hx : IsCanonical x) (hy : IsCanonical y)
    (a b : Bytes) (e : encode x ++ a = encode y ++ b) : x = y ∧ a = b := by
  have h := roundTrip x hx a
  rw [e,roundTrip y hy] at h
  have p := (Option.some.inj h).symm
  exact ⟨congrArg Prod.fst p, congrArg Prod.snd p⟩

theorem injective (x y : BVal) (hx : IsCanonical x) (hy : IsCanonical y)
    (e : encode x = encode y) : x = y :=
  (prefixFree x y hx hy [] [] (congrArg (· ++ []) e)).1

structure Stats where
  containers : Nat
  guarded : Nat
  scalar : Bool

def combine (a b : Stats) : Stats :=
  ⟨max a.containers b.containers, max a.guarded b.guarded, a.scalar || b.scalar⟩

def wrap (a : Stats) : Stats := ⟨a.containers+1,a.guarded+1,a.scalar⟩

mutual
  def stats : BVal → Stats
    | .bint _ => ⟨0,0,true⟩
    | .bbytes _ => ⟨0,0,true⟩
    | .blist [] => ⟨1,0,false⟩
    | .blist (x::xs) => wrap (combine (stats x) (listStats xs))
    | .bdict [] => ⟨1,0,false⟩
    | .bdict ((_,x)::xs) => wrap (combine (stats x) (dictStats xs))
  def listStats : List BVal → Stats
    | [] => ⟨0,0,false⟩
    | x::xs => combine (stats x) (listStats xs)
  def dictStats : List (Bytes × BVal) → Stats
    | [] => ⟨0,0,false⟩
    | (_,x)::xs => combine (stats x) (dictStats xs)
end

def cdepth (v : BVal) := (stats v).containers
def sdepth (v : BVal) := (stats v).guarded
def hasScalar (v : BVal) := (stats v).scalar

def emptyTower : Nat → BVal
  | 0 => .blist []
  | n+1 => towerFrom n (.blist [])
where
  towerFrom : Nat → BVal → BVal
    | 0, v => v
    | k+1, v => .blist [towerFrom k v]

theorem leftMax (a b : Nat) : a ≤ max a b := by
  rw [Nat.max_def]
  split
  next h => exact h
  next => exact Nat.le_refl _

theorem rightMax (a b : Nat) : b ≤ max a b := by
  rw [Nat.max_def]
  split
  next => exact Nat.le_refl _
  next h => exact Nat.le_of_lt (Nat.lt_of_not_ge h)

theorem maxZero (a : Nat) : max a 0 = a := by
  rw [Nat.max_def]
  split
  next h => exact Nat.le_antisymm (Nat.zero_le _) h
  next => rfl

theorem singleton (v : BVal) : stats (.blist [v]) = wrap (stats v) := by
  change Stats.mk (max (stats v).containers 0 + 1) (max (stats v).guarded 0 + 1)
    ((stats v).scalar || false) = _
  rw [maxZero,maxZero,Bool.or_false]
  rfl

theorem emptyDepth (d : Nat) : stats (emptyTower (d+1)) = ⟨d+1,d,false⟩ := by
  induction d with
  | zero => rfl
  | succ d ih =>
    change stats (.blist [emptyTower (d+1)]) = _
    rw [singleton,ih]
    rfl

theorem separation (d : Nat) :
    hasScalar (emptyTower (d+1)) = false ∧ cdepth (emptyTower (d+1)) = d+1 ∧
    sdepth (emptyTower (d+1)) ≤ d := by
  unfold hasScalar cdepth sdepth
  rw [emptyDepth]
  exact ⟨rfl,rfl,Nat.le_refl _⟩

theorem listBound (v : BVal) (xs : List BVal) (m : v ∈ xs) :
    sdepth v ≤ (listStats xs).guarded := by
  induction m with
  | head => exact leftMax _ _
  | tail _ _ ih => exact Nat.le_trans ih (rightMax _ _)

theorem dictBound (p : Bytes × BVal) (xs : List (Bytes × BVal)) (m : p ∈ xs) :
    sdepth p.2 ≤ (dictStats xs).guarded := by
  induction m with
  | head => exact leftMax _ _
  | tail _ _ ih => exact Nat.le_trans ih (rightMax _ _)

inductive ScalarAt : Nat → BVal → Prop
  | int (i) : ScalarAt 0 (.bint i)
  | bytes (b) : ScalarAt 0 (.bbytes b)
  | list {n x xs} : ScalarAt n x → x ∈ xs → ScalarAt (n+1) (.blist xs)
  | dict {n k x xs} : ScalarAt n x → (k,x) ∈ xs → ScalarAt (n+1) (.bdict xs)

theorem scalarBound (n : Nat) (v : BVal) (a : ScalarAt n v) : n ≤ sdepth v := by
  induction a with
  | int | bytes => exact Nat.zero_le _
  | @list n x xs _ m ih =>
    cases xs with
    | nil => cases m
    | cons => exact Nat.succ_le_succ (Nat.le_trans ih (listBound x _ m))
  | @dict n k x xs _ m ih =>
    cases xs with
    | nil => cases m
    | cons => exact Nat.succ_le_succ (Nat.le_trans ih (dictBound (k,x) _ m))

theorem reject (d : Nat) (v : BVal) (p : ScalarAt (d+1) v) : ¬ sdepth v ≤ d :=
  Nat.not_le_of_lt (scalarBound _ _ p)

theorem boundary :
    cdepth (emptyTower 33) = 33 ∧ sdepth (emptyTower 33) = 32 ∧
    sdepth (emptyTower.towerFrom 32 (.bint 0)) = 32 ∧
    sdepth (emptyTower.towerFrom 33 (.bint 0)) = 33 := by
  exact ⟨rfl,rfl,rfl,rfl⟩

theorem sameSound (x y : Bytes) (h : same x y = true) : x = y := by
  induction x generalizing y with
  | nil => cases y with
    | nil => rfl
    | cons => contradiction
  | cons a xs ih =>
    cases y with
    | nil => contradiction
    | cons b ys =>
      rw [same] at h
      split at h
      next e => cases e; exact congrArg (a::·) (ih ys h)
      next => contradiction

theorem canonicalPrefix (b r : Bytes) (v : BVal) (h : decode b = some (v,r)) :
    IsCanonical v ∧ b = encode v ++ r := by
  unfold decode at h
  generalize one (readers b.length) b = p at h
  dsimp only at h
  split at h
  next ok =>
    have e := Option.some.inj h
    rw [e] at ok
    change (valid v && same (emit v r) b) = true at ok
    cases ev : valid v with
    | false => rw [ev] at ok; contradiction
    | true =>
      rw [ev] at ok
      exact ⟨ev,(sameSound _ _ ok).symm.trans (emitAppend v [] r)⟩
  next => contradiction

theorem deterministic (v : BVal) (b : Bytes) (h : decode b = some (v,[])) :
    b = encode v := by
  have e := (canonicalPrefix b [] v h).2
  exact e.trans (emitAppend v [] []).symm

def Bounded (a : Stats) := a.guarded ≤ a.containers

theorem combineBound {a b : Stats} (l : Bounded a) (r : Bounded b) :
    Bounded (combine a b) := by
  change max a.guarded b.guarded ≤ max a.containers b.containers
  rw [Nat.max_def]
  split
  next => exact Nat.le_trans r (rightMax _ _)
  next => exact Nat.le_trans l (leftMax _ _)

theorem depthBound (v : BVal) : sdepth v ≤ cdepth v := by
  apply BVal.rec (motive_1 := fun x => Bounded (stats x))
    (motive_2 := fun xs => Bounded (listStats xs))
    (motive_3 := fun xs => Bounded (dictStats xs))
    (motive_4 := fun p => Bounded (stats p.2))
  · exact fun _ => Nat.le_refl _
  · exact fun _ => Nat.le_refl _
  · intro xs h
    cases xs with
    | nil => exact Nat.zero_le _
    | cons => exact Nat.succ_le_succ h
  · intro xs h
    cases xs with
    | nil => exact Nat.zero_le _
    | cons p => cases p; exact Nat.succ_le_succ h
  · exact Nat.le_refl _
  · exact fun _ _ h t => combineBound h t
  · exact Nat.le_refl _
  · intro p _ h t
    cases p
    exact combineBound h t
  · exact fun _ _ h => h

theorem scalarExact (d : Nat) (v : BVal) (p : ScalarAt d v) (h : cdepth v = d) :
    sdepth v = d :=
  Nat.le_antisymm (Nat.le_trans (depthBound v) (Nat.le_of_eq h)) (scalarBound d v p)

end Codec
