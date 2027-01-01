import Upper
import PeakOrdered

/-!
A finer upper bound. Once the colours seen at the selectors are fixed,
record the free colours actually seen on the left at every pair. A colour
on any left copy is forbidden on every matching right copy. The same
record therefore covers all copies of every component simultaneously.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section
set_option maxRecDepth 8000
variable {t : ℕ} {T : Finset C} {B : Assignment}

def sideSpace (T : Finset C) (B : Assignment) :=
  Fintype.piFinset (fun _p : EdgeIndex => (free T B).powerset)

def fixedPair (T : Finset C) (B : Assignment) (p : EdgeIndex) (A : Finset C) :=
  words x (Tᶜ ∪ (endpoints B p ∪ A)) ×ˢ words y (endpoints B p ∪ A)ᶜ

def fixedBox (T : Finset C) (B : Assignment) (S : EdgeIndex → Finset C) : Finset Paint :=
  Fintype.piFinset (fun i => words w (Tᶜ ∪ B i)) ×ˢ
    Fintype.piFinset (fun p => fixedPair T B p (S p))

theorem covered_fixed {f : Trial t} (h : f ∈ event t T) :
    ∃ S ∈ sideSpace T (observed T f), f ∈ copies t (fixedBox T (observed T f) S) := by
  let F := observed T f
  let S : EdgeIndex → Finset C := fun p => (free T F).filter fun c => onLeft f p c
  refine ⟨S, Fintype.mem_piFinset.mpr (fun p => mem_powerset.mpr (filter_subset _ _)), ?_⟩
  apply mem_copies.mpr
  intro k
  apply mem_product.mpr
  constructor
  · apply Fintype.mem_piFinset.mpr
    intro i
    apply mem_words.mpr
    intro a
    by_cases hc : (f k).1 i a ∈ T
    · exact mem_union_right _ (mem_filter.mpr ⟨hc, k, a, rfl⟩)
    · exact mem_union_left _ (mem_compl.mpr hc)
  · apply Fintype.mem_piFinset.mpr
    intro p
    change ((f k).2 p) ∈ fixedPair T F p (S p)
    apply mem_product.mpr
    constructor
    · apply mem_words.mpr
      intro a
      let c := ((f k).2 p).1 a
      have hl : onLeft f p c := ⟨k,a,rfl⟩
      by_cases hc : c ∈ T
      · apply mem_union_right
        by_cases hu : c ∈ used F
        · obtain ⟨i,_,hi⟩ := mem_biUnion.mp hu
          have hit := (mem_event.mp h c hc).left i p (mem_filter.mp hi).2 hl
          exact mem_union_left _ ((endpoint_facts p c).mpr ⟨i,hit,hi⟩)
        · exact mem_union_right _ (mem_filter.mpr ⟨mem_sdiff.mpr ⟨hc, hu⟩, hl⟩)
      · exact mem_union_left _ (mem_compl.mpr hc)
    · apply mem_words.mpr
      intro b
      let c := ((f k).2 p).2 b
      have hr : onRight f p c := ⟨k,b,rfl⟩
      apply mem_compl.mpr
      intro hc
      rcases mem_union.mp hc with hB | hA
      · obtain ⟨i,hit,hi⟩ := (endpoint_facts p c).mp hB
        obtain ⟨ht,hs⟩ := mem_filter.mp hi
        exact (mem_event.mp h c ht).right i p hs hr hit
      · obtain ⟨hu,hl⟩ := mem_filter.mp hA
        exact (mem_event.mp h c (mem_sdiff.mp hu).1).separate p hl hr

lemma free_card (hT : T.card = 6) (h : Valid T B) :
    (free T B).card = unused (occupancy B) := by
  rw [free, card_sdiff_of_subset h.used_sub, h.used_card, hT, unused]

lemma fixedPair_card (p : EdgeIndex) (hT : T.card = 6) (h : Valid T B)
    {A : Finset C} (hA : A ∈ (free T B).powerset) :
    (fixedPair T B p A).card = block ((B p.1.1).card + (B p.1.2).card + A.card) := by
  have he : endpoints B p ⊆ used B := by
    intro c hc
    obtain ⟨i,_,hi⟩ := (endpoint_facts p c).mp hc
    exact mem_biUnion.mpr ⟨i,mem_univ _,hi⟩
  have hd : (endpoints B p).card = (B p.1.1).card + (B p.1.2).card :=
    card_union_of_disjoint (h.disj _ _ (ne_of_lt p.2))
  have ha := mem_powerset.mp hA
  have hdis : Disjoint (endpoints B p) A :=
    disjoint_left.mpr fun _ he' ha' => (mem_sdiff.mp (ha ha')).2 (he he')
  have hsub : endpoints B p ∪ A ⊆ T :=
    union_subset (he.trans h.used_sub) (fun _ h' => (mem_sdiff.mp (ha h')).1)
  rw [fixedPair, card_product, card_words, card_words, ext_card hT hsub, card_compl,
    card_union_of_disjoint hdis, hd, Fintype.card_fin]
  rfl

lemma fixedBox_card (hT : T.card = 6) (h : Valid T B) (S : EdgeIndex → Finset C) :
    (fixedBox T B S).card = selectors (occupancy B) *
      ∏ p : EdgeIndex, (fixedPair T B p (S p)).card := by
  rw [fixedBox, card_product, Fintype.card_piFinset, Fintype.card_piFinset]
  unfold selectors occupancy
  rw [prod_eq, List.map_ofFn, List.prod_ofFn]
  congr 1
  refine Finset.prod_congr rfl fun i _ => ?_
  rw [card_words, ext_card hT (h.sub i)]
  rfl

lemma fixedBox_sum (hT : T.card = 6) (h : Valid T B) :
    ∑ S ∈ sideSpace T B, (fixedBox T B S).card = assignmentBound (occupancy B) := by
  simp_rw [fixedBox_card hT h]
  rw [← Finset.mul_sum, sideSpace,
    Finset.sum_prod_piFinset _ (fun p A => (fixedPair T B p A).card)]
  unfold assignmentBound occupancy
  rw [pair_product]
  refine congrArg (fun n => selectors (occupancy B) * n) ?_
  refine Finset.prod_congr rfl fun p _ => ?_
  let g := fun r => block ((B p.1.1).card + (B p.1.2).card + r)
  calc
    _ = ∑ A ∈ (free T B).powerset, g A.card := by
      exact Finset.sum_congr rfl fun A hA => fixedPair_card p hT h hA
    _ = _ := by rw [sum_subsets, free_card hT h]; rfl

lemma fixedBox_peak (hT : T.card = 6) (h : Valid T B)
    {S : EdgeIndex → Finset C} (hS : S ∈ sideSpace T B) :
    (fixedBox T B S).card ≤ V := by
  have hsum : (occupancy B).sum ≤ 6 := by
    rw [← h.used_card, ← hT]
    exact card_le_card h.used_sub
  have hp := biggest_bounds peakTerm 6 (occupancy B) hsum
  rw [show (occupancy B).length = 7 by simp [occupancy], ordered_V] at hp
  refine le_trans ?_ hp
  rw [fixedBox_card hT h, peakTerm]
  apply Nat.mul_le_mul_left
  unfold occupancy
  rw [pair_product]
  refine Finset.prod_le_prod' fun p _ => ?_
  have ha := Fintype.mem_piFinset.mp hS p
  rw [fixedPair_card p hT h ha]
  have hr := card_le_card (mem_powerset.mp ha)
  rw [free_card hT h] at hr
  exact le_peak (List.mem_map.mpr ⟨(S p).card, List.mem_range.mpr (Nat.lt_succ_of_le hr), rfl⟩)

theorem six_count_peak (s : ℕ) (hT : T.card = 6) :
    (event (s+1) T).card ≤ upper6 s := by
  have hs : event (s+1) T ⊆
      (family T 7).biUnion (fun B => (sideSpace T B).biUnion
        (fun S => copies (s+1) (fixedBox T B S))) := by
    intro f hf
    refine mem_biUnion.mpr ⟨observed T f,
      (mem_family (B := observed T f) (T := T)).mpr (observed_valid hf), ?_⟩
    exact mem_biUnion.mpr (covered_fixed hf)
  refine (card_le_card hs).trans (card_biUnion_le.trans ?_)
  refine le_trans ?_ (Nat.mul_le_mul_right (V^s) (assigned_sum_le_U hT))
  rw [Finset.sum_mul]
  refine Finset.sum_le_sum fun B hB => ?_
  have hv := (mem_family (B := B) (T := T)).mp hB
  refine card_biUnion_le.trans ?_
  rw [← fixedBox_sum hT hv, Finset.sum_mul]
  refine Finset.sum_le_sum fun S hS => ?_
  rw [card_copies, Nat.pow_succ, Nat.mul_comm]
  exact Nat.mul_le_mul_left _ (Nat.pow_le_pow_left (fixedBox_peak hT hv hS) s)

end
end Kernel7

