import Farr7

/-!
Statements on ordinary vertex colourings. The structured representation used
by the counting proof is eliminated with an explicit equivalence.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section
set_option maxRecDepth 8000
set_option exponentiation.threshold 4096

abbrev Painting (t : ℕ) := Vertex t → C

variable {t : ℕ}

def good (G : SimpleGraph (Vertex t)) (T : Finset C) : Finset (Painting t) :=
  univ.filter fun σ => ∀ c ∈ T, ∀ a b, σ a = c → σ b = c → ¬ G.Adj a b

def probability (A : Finset (Painting t)) : ℝ :=
  (A.card : ℝ) / (Fintype.card (Painting t) : ℝ)

def conditional (A B : Finset (Painting t)) : ℝ :=
  probability (A ∩ B) / probability B

theorem independent_uniform (t : ℕ) (B : Vertex t → Finset C) :
    probability (univ.filter fun σ : Painting t => ∀ v, σ v ∈ B v) =
      ∏ v, (((B v).card : ℝ) / 7) := by
  have he : (univ.filter fun σ : Painting t => ∀ v, σ v ∈ B v) = Fintype.piFinset B := by
    ext σ
    simp only [mem_filter, mem_univ, true_and, Fintype.mem_piFinset]
  rw [he, probability, Fintype.card_piFinset, Fintype.card_fun, Fintype.card_fin,
    Finset.prod_div_distrib, Finset.prod_const, Finset.card_univ, Nat.cast_prod,
    Nat.cast_pow, Nat.cast_ofNat]

theorem image_event (t : ℕ) (T : Finset C) :
    (event t T).image (encoding t) = good (graph t) T := by
  ext σ
  constructor
  · intro h
    obtain ⟨f,hf,rfl⟩ := mem_image.mp h
    exact mem_filter.mpr ⟨mem_univ _, (event_graph t T f).mp hf⟩
  · intro h
    refine mem_image.mpr ⟨(encoding t).symm σ, ?_, (encoding t).apply_symm_apply σ⟩
    rw [event_graph, Equiv.apply_symm_apply]
    exact (mem_filter.mp h).2

lemma image_prob (A : Finset (Trial t)) :
    probability (A.image (encoding t)) = prob A := by
  rw [probability, card_image_of_injective _ (encoding t).injective, prob,
    Fintype.card_congr (encoding t)]

lemma image_given (A B : Finset (Trial t)) :
    conditional (A.image (encoding t)) (B.image (encoding t)) = given A B := by
  rw [conditional, ← Finset.image_inter _ _ (encoding t).injective,
    image_prob, image_prob, given]

lemma event_pos (s : ℕ) (T : Finset C) : 0 < prob (event (s+1) T) := by
  have h7 : 0 < lower7 s :=
    Nat.mul_pos (by decide : 0 < fact 7) (Nat.pow_pos (by decide : 0 < E))
  have hp := h7.trans_le (seven_count s T)
  exact div_pos (Nat.cast_pos.mpr hp) (trial_pos _)

lemma given_pos (s : ℕ) (A T : Finset C) :
    0 < given (event (s+1) A) (event (s+1) T) := by
  rw [given, ← event_union]
  exact div_pos (event_pos _ _) (event_pos _ _)

/-- The conditional correlation ratio exceeds 1.141 on every positive
integer blow-up, for any two designated singletons and five other colours. -/
theorem graph_gap (t : ℕ) (ht : 0 < t) {A B T : Finset C}
    (ha : A.card = 1) (hb : B.card = 1) (hc : T.card = 5)
    (hab : Disjoint A B) (hat : Disjoint A T) (hbt : Disjoint B T) :
    0 < probability (good (graph t) T) ∧
    0 < conditional (good (graph t) A) (good (graph t) T) ∧
    0 < conditional (good (graph t) B) (good (graph t) T) ∧
    1141 / 1000 <
      conditional (good (graph t) A ∩ good (graph t) B) (good (graph t) T) /
        (conditional (good (graph t) A) (good (graph t) T) *
          conditional (good (graph t) B) (good (graph t) T)) ∧
    conditional (good (graph t) A) (good (graph t) T) *
      conditional (good (graph t) B) (good (graph t) T) <
      conditional (good (graph t) A ∩ good (graph t) B) (good (graph t) T) := by
  obtain ⟨s,rfl⟩ := Nat.exists_eq_succ_of_ne_zero (Nat.ne_of_gt ht)
  obtain ⟨hpos,hgap,hstrict⟩ := conditional_for_sets s ha hb hc hab hat hbt
  have h1 := given_pos s A T
  have h2 := given_pos s B T
  rw [← image_event, ← image_event, ← image_event, image_prob,
    ← Finset.image_inter _ _ (encoding _).injective, image_given, image_given, image_given]
  refine ⟨hpos,h1,h2,?_,hstrict⟩
  rw [div_lt_div_iff₀ (by norm_num : (0 : ℝ) < 1000) (mul_pos h1 h2)]
  exact hgap.trans_eq (mul_comm _ _)

/-- An explicit simple graph and explicit designated sets violating Farr's
conditional inequality. The experiment is uniform on all vertex functions. -/
theorem graph_counterexample (t : ℕ) (ht : 0 < t) :
    Fintype.card (Vertex t) = 2478 * t ∧ Fintype.card C = 7 ∧
    I.card = 1 ∧ J.card = 1 ∧ K.card = 5 ∧
    Disjoint I J ∧ Disjoint I K ∧ Disjoint J K ∧
    0 < probability (good (graph t) K) ∧
    0 < conditional (good (graph t) I) (good (graph t) K) ∧
    0 < conditional (good (graph t) J) (good (graph t) K) ∧
    1141 / 1000 <
      conditional (good (graph t) I ∩ good (graph t) J) (good (graph t) K) /
        (conditional (good (graph t) I) (good (graph t) K) *
          conditional (good (graph t) J) (good (graph t) K)) ∧
    conditional (good (graph t) I) (good (graph t) K) *
      conditional (good (graph t) J) (good (graph t) K) <
      conditional (good (graph t) I ∩ good (graph t) J) (good (graph t) K) := by
  refine ⟨(vertex_card _).trans (Nat.mul_comm _ _), Fintype.card_fin _,
    by decide, by decide, by decide, by decide, by decide, by decide, ?_⟩
  exact graph_gap t ht (A := I) (B := J) (T := K)
    (by decide) (by decide) (by decide) (by decide) (by decide) (by decide)

end
end Kernel7

