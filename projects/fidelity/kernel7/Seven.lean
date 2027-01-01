import Model

/-!
For all seven colours use one permutation of the selector colours.
Reusing that permutation in every copy preserves the complete joins.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section
set_option maxRecDepth 8000

abbrev Perm := Equiv.Perm C

def lit (σ : Perm) (p : EdgeIndex) : Finset C := {σ p.1.1, σ p.1.2}

lemma lit_iff (σ : Perm) (i : C) (p : EdgeIndex) :
    σ i ∈ lit σ p ↔ hits p i := by
  simp [lit, hits]

lemma lit_card (σ : Perm) (p : EdgeIndex) : (lit σ p).card = 2 := by
  have hne : σ p.1.1 ≠ σ p.1.2 := σ.injective.ne (ne_of_lt p.2)
  simp [lit, hne]

def permBox (σ : Perm) : Finset Paint :=
  Fintype.piFinset (fun i => words w {σ i}) ×ˢ
    Fintype.piFinset (fun p => words x (lit σ p) ×ˢ words y (lit σ p)ᶜ)

lemma permBox_card (σ : Perm) : (permBox σ).card = E := by
  rw [permBox, card_product, Fintype.card_piFinset, Fintype.card_piFinset]
  simp only [card_product, card_words, card_compl, lit_card, card_singleton,
    one_pow, Finset.prod_const, card_univ, card_pair, Fintype.card_fin, one_mul]
  exact rfl

variable {t : ℕ} {f : Trial t} {σ : Perm}

lemma perm_conditions (hf : f ∈ copies t (permBox σ)) (k : Fin t) :
    (∀ i a, (f k).1 i a = σ i) ∧
    ∀ p, (∀ a, ((f k).2 p).1 a ∈ lit σ p) ∧
      (∀ b, ((f k).2 p).2 b ∉ lit σ p) := by
  simp only [mem_copies, permBox, mem_product, Fintype.mem_piFinset, mem_words,
    mem_singleton, mem_compl] at hf
  exact hf k

lemma perm_safe (t : ℕ) (σ : Perm) (T : Finset C) :
    copies t (permBox σ) ⊆ event t T := by
  intro f hf
  refine mem_event.mpr fun c _ => ?_
  have hperm := perm_conditions (σ := σ) (f := f) hf
  have hs (i : C) (hi : onSeat f i c) : c = σ i := by
    obtain ⟨k,a,h⟩ := hi
    exact h.symm.trans ((hperm k).1 i a)
  have hl (p : EdgeIndex) (hp : onLeft f p c) : c ∈ lit σ p := by
    obtain ⟨k,a,h⟩ := hp
    rw [← h]
    exact ((hperm k).2 p).1 a
  have hr (p : EdgeIndex) (hp : onRight f p c) : c ∉ lit σ p := by
    obtain ⟨k,b,h⟩ := hp
    rw [← h]
    exact ((hperm k).2 p).2 b
  constructor
  · intro i j hi hj
    exact σ.injective ((hs i hi).symm.trans (hs j hj))
  · intro i p hi hp
    apply (lit_iff σ i p).mp
    rw [← hs i hi]
    exact hl p hp
  · intro i p hi hp hit
    apply hr p hp
    rw [hs i hi]
    exact (lit_iff σ i p).mpr hit
  · exact fun p h₁ h₂ => hr p h₂ (hl p h₁)

theorem seven_count (s : ℕ) (T : Finset C) :
    lower7 s ≤ (event (s+1) T).card := by
  have hd : (↑(univ : Finset Perm) : Set Perm).PairwiseDisjoint
      (fun σ => copies (s+1) (permBox σ)) := by
    intro σ _ τ _ hne
    apply disjoint_left.mpr
    intro f hσ hτ
    apply hne
    apply Equiv.ext
    intro i
    let a : Fin w := ⟨0,by decide⟩
    exact ((perm_conditions (σ := σ) (f := f) hσ 0).1 i a).symm.trans
      ((perm_conditions (σ := τ) (f := f) hτ 0).1 i a)
  have hsub : (univ.biUnion fun σ => copies (s+1) (permBox σ)) ⊆ event (s+1) T :=
    biUnion_subset.mpr (fun σ _ => perm_safe (s+1) σ T)
  have h := card_le_card hsub
  rw [card_biUnion hd] at h
  simp only [card_copies, permBox_card, sum_const, card_univ, smul_eq_mul] at h
  rw [lower7, fact_eq]
  have hs : Fintype.card Perm = Nat.factorial 7 := by
    rw [Fintype.card_perm, Fintype.card_fin]
  rw [hs] at h
  exact h

end
end Kernel7

