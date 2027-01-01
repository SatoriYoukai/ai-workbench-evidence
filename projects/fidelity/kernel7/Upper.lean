import Model

/-!
Upper bound for six designated colours. The sets recorded at selectors
are shared by every copy. Free colours on one two-part component may be
assigned to either side. The resulting boxes need not be disjoint.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section

abbrev Assignment := C → Finset C
variable {t : ℕ} {T : Finset C} {B : Assignment}

def endpoints (B : Assignment) (p : EdgeIndex) := B p.1.1 ∪ B p.1.2
def free (T : Finset C) (B : Assignment) := T \ used B

def paired (T : Finset C) (B : Assignment) (p : EdgeIndex) : Finset TwoWords :=
  (free T B).powerset.biUnion fun A =>
    words x (Tᶜ ∪ (endpoints B p ∪ A)) ×ˢ words y (endpoints B p ∪ A)ᶜ

def allowed (T : Finset C) (B : Assignment) : Finset Paint :=
  Fintype.piFinset (fun i => words w (Tᶜ ∪ B i)) ×ˢ
    Fintype.piFinset (fun p => paired T B p)

def observed (T : Finset C) (f : Trial t) : Assignment :=
  fun i => T.filter fun c => onSeat f i c

lemma observed_valid {f : Trial t} (h : f ∈ event t T) : Valid T (observed T f) := by
  constructor
  · exact fun i => filter_subset _ _
  · intro i j hij
    apply disjoint_left.mpr
    intro c hi hj
    obtain ⟨hc,hi⟩ := mem_filter.mp hi
    exact hij ((mem_event.mp h c hc).unique i j hi (mem_filter.mp hj).2)

lemma endpoint_facts (p : EdgeIndex) (c : C) :
    c ∈ endpoints B p ↔ ∃ i, hits p i ∧ c ∈ B i := by
  constructor
  · intro h
    rcases mem_union.mp h with h | h
    · exact ⟨_, Or.inl rfl, h⟩
    · exact ⟨_, Or.inr rfl, h⟩
  · rintro ⟨i, hi, hc⟩
    rcases hi with h | h
    · exact mem_union_left _ (h ▸ hc)
    · exact mem_union_right _ (h ▸ hc)

theorem covered {f : Trial t} (h : f ∈ event t T) :
    f ∈ copies t (allowed T (observed T f)) := by
  let F := observed T f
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
    let A := (free T F).filter fun c => onLeft f p c
    refine mem_biUnion.mpr ⟨A, mem_powerset.mpr (filter_subset _ _), ?_⟩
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

lemma ext_card {A : Finset C} (hT : T.card = 6) (h : A ⊆ T) :
    (Tᶜ ∪ A).card = 1 + A.card := by
  have hd : Disjoint Tᶜ A := disjoint_left.mpr fun _ hc ha => mem_compl.mp hc (h ha)
  rw [card_union_of_disjoint hd, card_compl, hT, Fintype.card_fin]

lemma paired_card (p : EdgeIndex) (hT : T.card = 6) (h : Valid T B) :
    (paired T B p).card ≤
      pairBound (unused (occupancy B)) ((B p.1.1).card + (B p.1.2).card) := by
  have he : endpoints B p ⊆ used B := by
    intro c hc
    obtain ⟨i,_,hi⟩ := (endpoint_facts p c).mp hc
    exact mem_biUnion.mpr ⟨i,mem_univ _,hi⟩
  have hc : (free T B).card = unused (occupancy B) := by
    rw [free, card_sdiff_of_subset h.used_sub, h.used_card, hT, unused]
  have hd : (endpoints B p).card = (B p.1.1).card + (B p.1.2).card :=
    card_union_of_disjoint (h.disj _ _ (ne_of_lt p.2))
  let g := fun r => block ((B p.1.1).card + (B p.1.2).card + r)
  have hs : ∑ A ∈ (free T B).powerset, g A.card =
      pairBound (unused (occupancy B)) ((B p.1.1).card + (B p.1.2).card) := by
    rw [sum_subsets, hc]
    rfl
  rw [← hs]
  unfold paired
  refine card_biUnion_le.trans (Finset.sum_le_sum ?_)
  intro A hA
  have ha := mem_powerset.mp hA
  have hdis : Disjoint (endpoints B p) A :=
    disjoint_left.mpr fun _ he' ha' => (mem_sdiff.mp (ha ha')).2 (he he')
  have hsub : endpoints B p ∪ A ⊆ T :=
    union_subset (he.trans h.used_sub) (fun _ h' => (mem_sdiff.mp (ha h')).1)
  rw [card_product, card_words, card_words, ext_card hT hsub, card_compl,
    card_union_of_disjoint hdis, hd, Fintype.card_fin]
  exact le_rfl

lemma allowed_card (hT : T.card = 6) (h : Valid T B) :
    (allowed T B).card ≤ assignmentBound (occupancy B) := by
  rw [allowed, card_product, Fintype.card_piFinset, Fintype.card_piFinset]
  unfold assignmentBound selectors occupancy
  rw [prod_eq, List.map_ofFn, List.prod_ofFn, pair_product]
  apply Nat.mul_le_mul
  · refine Finset.prod_le_prod' fun i _ => ?_
    rw [card_words, ext_card hT (h.sub i)]
    exact le_rfl
  · exact Finset.prod_le_prod' fun p _ => paired_card p hT h

set_option maxRecDepth 8000 in
/-- Simultaneous bound in every positive integer blow-up. All copies
share the observed sets. Keeping a common assignment is essential. -/
theorem six_count (s : ℕ) (hT : T.card = 6) :
    (event (s+1) T).card ≤ U * W^s := by
  have hs : event (s+1) T ⊆
      (family T 7).biUnion (fun B => copies (s+1) (allowed T B)) := by
    intro f hf
    exact mem_biUnion.mpr ⟨observed T f, (mem_family (B := observed T f) (T := T)).mpr (observed_valid hf), covered hf⟩
  refine (card_le_card hs).trans (card_biUnion_le.trans ?_)
  refine le_trans ?_ (Nat.mul_le_mul_right (W^s) (assigned_sum_le_U hT))
  rw [Finset.sum_mul]
  apply Finset.sum_le_sum
  intro B hB
  have hv := (mem_family (B := B) (T := T)).mp hB
  have hc := allowed_card hT hv
  rw [card_copies, Nat.pow_succ, Nat.mul_comm]
  exact Nat.mul_le_mul hc (Nat.pow_le_pow_left (hc.trans (assigned_le_W hT hv)) s)

end
end Kernel7


