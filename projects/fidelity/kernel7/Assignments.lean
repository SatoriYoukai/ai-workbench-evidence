import Lift
import Ordered
import Mathlib.Data.Nat.Choose.Sum
import Mathlib.Data.Fintype.Perm
import Mathlib.Algebra.BigOperators.Fin
import Mathlib.Algebra.Order.BigOperators.Group.Finset
import Mathlib.Algebra.Order.BigOperators.Ring.Finset
import Mathlib.Data.Fintype.BigOperators
import Mathlib.Tactic.NormNum

/-!
Occupancy sums without symmetry assumptions. Each selector takes a subset
of the colours left over from the preceding selectors. The disjoint choices
are bounded via the ordered recursion certified in Ordered.lean.
-/
namespace Kernel7
open Finset

abbrev C := Fin 7
abbrev Pair (n : ℕ) := {p : Fin n × Fin n // p.1 < p.2}

theorem card_pair : Fintype.card (Pair 7) = 21 := by decide +kernel

lemma fact_eq (n : ℕ) : fact n = Nat.factorial n := by
  induction n with
  | zero => rfl
  | succ n ih => rw [fact, Nat.factorial_succ, ih]

lemma prod_eq (l : List ℕ) : Kernel7.prod l = l.prod := by
  induction l with
  | nil => rfl
  | cons a l ih => rw [Kernel7.prod, List.prod_cons, ih]

lemma sum_subsets (T : Finset C) (g : ℕ → ℕ) :
    ∑ A ∈ T.powerset, g A.card =
      ((List.range (T.card+1)).map (fun r => choose T.card r * g r)).sum := by
  rw [Finset.sum_powerset_apply_card, ← List.sum_toFinset _ List.nodup_range,
    List.toFinset_range]
  refine Finset.sum_congr rfl fun r hr => ?_
  rw [smul_eq_mul, Nat.choose_eq_factorial_div_factorial
    (Nat.le_of_lt_succ (Finset.mem_range.mp hr)), choose, fact_eq, fact_eq, fact_eq]

lemma pair_product_aux (g : ℕ → ℕ) {n : ℕ} (f : Fin n → ℕ) :
    pairProduct g (List.ofFn f) =
      ∏ i, ∏ j, if i < j then g (f i + f j) else 1 := by
  induction n with
  | zero => simp [pairProduct]
  | succ n ih =>
    rw [List.ofFn_succ, pairProduct, prod_eq, List.map_ofFn, List.prod_ofFn, ih]
    simp [Fin.prod_univ_succ]

lemma pair_product (g : ℕ → ℕ) {n : ℕ} (f : Fin n → ℕ) :
    pairProduct g (List.ofFn f) =
      ∏ p : Pair n, g (f p.1.1 + f p.1.2) := by
  let pred := fun p : Fin n × Fin n => p.1 < p.2
  have ht := Finset.prod_subtype (p := pred) (F := inferInstanceAs (Fintype (Pair n))) (univ.filter pred)
    (fun p => by simp) (fun p => g (f p.1 + f p.2))
  rw [Finset.prod_filter, Fintype.prod_prod_type] at ht
  exact (pair_product_aux g f).trans ht

structure Valid {n : ℕ} (T : Finset C) (B : Fin n → Finset C) : Prop where
  sub : ∀ i, B i ⊆ T
  disj : ∀ i j, i ≠ j → Disjoint (B i) (B j)

def occupancy {n : ℕ} (B : Fin n → Finset C) : List ℕ := List.ofFn fun i => (B i).card

open scoped Classical in
noncomputable def family (T : Finset C) (n : ℕ) : Finset (Fin n → Finset C) :=
  univ.filter (Valid T)

variable {n : ℕ} {T : Finset C}

lemma mem_family {B : Fin n → Finset C} : B ∈ family T n ↔ Valid T B := by
  simp [family]

def used (B : Fin n → Finset C) := univ.biUnion B

lemma Valid.used_sub {B : Fin n → Finset C} (h : Valid T B) : used B ⊆ T :=
  Finset.biUnion_subset.mpr (fun i _ => h.sub i)

lemma Valid.used_card {B : Fin n → Finset C} (h : Valid T B) :
    (used B).card = (occupancy B).sum := by
  have hd : (↑(univ : Finset (Fin n)) : Set (Fin n)).PairwiseDisjoint B :=
    fun i _ j _ hij => h.disj i j hij
  rw [used, Finset.card_biUnion hd, occupancy, List.sum_ofFn]

def prepend (A : Finset C) (B : Fin n → Finset C) : Fin (n+1) → Finset C :=
  Fin.cons A B

lemma prepend_inj (A : Finset C) : Function.Injective (prepend (n := n) A) := by
  intro B F h
  funext i
  simpa [prepend] using congrFun h i.succ

lemma occupancy_prepend (A : Finset C) (B : Fin n → Finset C) :
    occupancy (prepend A B) = A.card :: occupancy B := by
  simp only [occupancy, List.ofFn_succ, prepend, Fin.cons_zero, Fin.cons_succ]

lemma Valid.tail {B : Fin (n+1) → Finset C} (h : Valid T B) :
    Valid (T \ B 0) (fun i : Fin n => B i.succ) := by
  constructor
  · intro i c hc
    exact mem_sdiff.mpr ⟨h.sub i.succ hc, disjoint_left.mp
      (h.disj i.succ 0 (Fin.succ_ne_zero i)) hc⟩
  · intro i j hij
    exact h.disj i.succ j.succ (fun e => hij (Fin.succ_injective _ e))

theorem family_sum (T : Finset C) (n : ℕ) (g : List ℕ → ℕ) :
    ∑ B ∈ family T n, g (occupancy B) ≤ weighted g n T.card := by
  classical
  induction n generalizing T g with
  | zero =>
    refine (Finset.sum_le_sum_of_subset (Finset.subset_univ (family T 0))).trans ?_
    simp [occupancy, weighted]
  | succ n ih =>
    let children (A : Finset C) := (family (T \ A) n).image (prepend A)
    have hsub : family T (n+1) ⊆ T.powerset.biUnion children := by
      intro B hB
      have h := mem_family.mp hB
      refine Finset.mem_biUnion.mpr ⟨B 0, mem_powerset.mpr (h.sub 0), ?_⟩
      exact mem_image.mpr ⟨_, mem_family.mpr h.tail, Fin.cons_self_tail B⟩
    have hd : (↑T.powerset : Set (Finset C)).PairwiseDisjoint children := by
      intro A _ A' _ hne
      apply disjoint_left.mpr
      intro B hB hB'
      obtain ⟨F, _, hF⟩ := mem_image.mp hB
      obtain ⟨G, _, hG⟩ := mem_image.mp hB'
      exact hne (by simpa [prepend] using congrFun (hF.trans hG.symm) 0)
    refine (Finset.sum_le_sum_of_subset hsub).trans ?_
    rw [Finset.sum_biUnion hd, weighted]
    rw [← sum_subsets T (fun r => weighted (fun ds => g (r :: ds)) n (T.card-r))]
    refine Finset.sum_le_sum fun A hA => ?_
    unfold children
    rw [Finset.sum_image (prepend_inj A).injOn]
    simp only [occupancy_prepend]
    simpa only [card_sdiff_of_subset (mem_powerset.mp hA)] using
      ih (T \ A) (fun ds => g (A.card :: ds))

lemma le_peak {i : ℕ} {l : List ℕ} (h : i ∈ l) : i ≤ peak l := by
  induction l with
  | nil => simp at h
  | cons a l ih =>
    rw [peak]
    rcases List.mem_cons.mp h with rfl | h
    · exact le_max_left _ _
    · exact (ih h).trans (le_max_right _ _)

theorem biggest_bounds (g : List ℕ → ℕ) (b : ℕ) (d : List ℕ) (h : d.sum ≤ b) :
    g d ≤ biggest g d.length b := by
  induction d generalizing g b with
  | nil => exact le_rfl
  | cons a d ih =>
    rw [List.sum_cons] at h
    rw [List.length_cons, biggest]
    refine (ih (fun ds => g (a :: ds)) (b-a) (by omega)).trans (le_peak ?_)
    exact List.mem_map.mpr ⟨a, List.mem_range.mpr (by omega), rfl⟩

theorem assigned_le_W {B : Fin 7 → Finset C} (hT : T.card = 6) (h : Valid T B) :
    assignmentBound (occupancy B) ≤ W := by
  have hb : (occupancy B).sum ≤ 6 := by
    rw [← h.used_card, ← hT]
    exact Finset.card_le_card h.used_sub
  have hmax := biggest_bounds assignmentBound 6 (occupancy B) hb
  rw [show (occupancy B).length = 7 by simp [occupancy], ordered_W] at hmax
  exact hmax

theorem assigned_sum_le_U (hT : T.card = 6) :
    ∑ B ∈ family T 7, assignmentBound (occupancy B) ≤ U := by
  have h := family_sum T 7 assignmentBound
  rw [hT, ordered_U] at h
  exact h

end Kernel7
