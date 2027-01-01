import Upper
import Five
import Seven
import Mathlib.Data.Real.Basic
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.Convert
import Mathlib.Tactic.Ring

/-!
A seven-colour family of explicit counterexamples. All counts here are
cardinalities of finite sets of paintings, not floating-point estimates.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section
set_option maxRecDepth 8000
set_option exponentiation.threshold 4096

/-- Use the largest single assignment bound. It suffices for every blow-up. -/
theorem numerical (s : ℕ) :
    1141 * (U * W^s)^2 < 1000 * (lower5 s * lower7 s) := by
  exact lift_numeric W (by decide +kernel)
    (Nat.lt_of_le_of_lt (Nat.le_mul_of_pos_left _ (by decide)) W_step) s

theorem counts (s : ℕ) {T A B : Finset C} (R : Finset C)
    (ht : T.card = 5) (ha : A.card = 6) (hb : B.card = 6) (_hr : R.card = 7) :
    1141 * ((event (s+1) A).card * (event (s+1) B).card) <
      1000 * ((event (s+1) T).card * (event (s+1) R).card) := by
  have h := numerical s
  rw [Nat.pow_two] at h
  exact Nat.lt_of_le_of_lt
    (Nat.mul_le_mul_left _ (Nat.mul_le_mul (six_count s ha) (six_count s hb)))
    (Nat.lt_of_lt_of_le h
      (Nat.mul_le_mul_left _ (Nat.mul_le_mul (five_count s ht) (seven_count s R))))

/-- Uniform probability on all vertex paintings, encoded as structured trials. -/
def prob {t : ℕ} (A : Finset (Trial t)) : ℝ :=
  (A.card : ℝ) / (Fintype.card (Trial t) : ℝ)

def given {t : ℕ} (A B : Finset (Trial t)) : ℝ := prob (A ∩ B) / prob B

lemma trial_count (t : ℕ) : Fintype.card (Trial t) = 7 ^ Fintype.card (Vertex t) := by
  rw [Fintype.card_congr (encoding t), Fintype.card_fun, Fintype.card_fin]

lemma trial_pos (t : ℕ) : 0 < (Fintype.card (Trial t) : ℝ) := by
  rw [trial_count]
  positivity

/-- All vertex choices really are independent and uniform on seven colours. -/
theorem prob_product (t : ℕ) (B : Vertex t → Finset C) :
    prob (univ.filter fun f : Trial t => ∀ v, encoding t f v ∈ B v) =
      ∏ v, (((B v).card : ℝ) / 7) := by
  rw [prob, independent_count, trial_count, Finset.prod_div_distrib,
    Finset.prod_const, Finset.card_univ, Nat.cast_prod, Nat.cast_pow, Nat.cast_ofNat]

theorem given_card {t : ℕ} (A B : Finset (Trial t)) :
    given A B = ((A ∩ B).card : ℝ) / (B.card : ℝ) := by
  rw [given, prob, prob, div_div_div_cancel_right₀ (trial_pos t).ne']

theorem normalized_gap {a b c d : ℕ}
    (h : 1141 * (b*c) < 1000 * (d*a)) :
    0 < (d : ℝ) ∧
    1141 * ((b : ℝ)/d * ((c : ℝ)/d)) < 1000 * ((a : ℝ)/d) ∧
    (b : ℝ)/d * ((c : ℝ)/d) < (a : ℝ)/d := by
  have hd : 0 < (d : ℝ) := by
    have hd' : 0 < d := by
      by_contra hn
      have hz : d = 0 := Nat.eq_zero_of_not_pos hn
      rw [hz, zero_mul, mul_zero] at h
      exact Nat.not_lt_zero _ h
    exact_mod_cast hd'
  have hreal : 1141 * ((b : ℝ)*c) < 1000 * ((d : ℝ)*a) := by exact_mod_cast h
  have hs : 1141 * ((b : ℝ)/d * ((c : ℝ)/d)) < 1000 * ((a : ℝ)/d) := by
    rw [div_mul_div_comm, ← mul_div_assoc, ← mul_div_assoc,
      div_lt_div_iff₀ (mul_pos hd hd) hd]
    convert mul_lt_mul_of_pos_right hreal hd using 1
    ring
  have hn : 0 ≤ (b : ℝ)/d * ((c : ℝ)/d) := by positivity
  exact ⟨hd, hs, by linarith only [hs,hn]⟩

/-- Three pairwise disjoint colour sets, with two singletons and five
conditioned colours. The stated quantitative inequality is cross-multiplied,
so it makes no implicit division by a marginal probability. -/
theorem conditional_for_sets (s : ℕ) {A B T : Finset C}
    (ha : A.card = 1) (hb : B.card = 1) (ht : T.card = 5)
    (hab : Disjoint A B) (hat : Disjoint A T) (hbt : Disjoint B T) :
    0 < prob (event (s+1) T) ∧
    1141 * (given (event (s+1) A) (event (s+1) T) *
      given (event (s+1) B) (event (s+1) T)) <
      1000 * given (event (s+1) A ∩ event (s+1) B) (event (s+1) T) ∧
    given (event (s+1) A) (event (s+1) T) * given (event (s+1) B) (event (s+1) T) <
      given (event (s+1) A ∩ event (s+1) B) (event (s+1) T) := by
  have ha' : (A ∪ T).card = 6 := by rw [card_union_of_disjoint hat, ha, ht]
  have hb' : (B ∪ T).card = 6 := by rw [card_union_of_disjoint hbt, hb, ht]
  have hr : (A ∪ B ∪ T).card = 7 := by
    rw [card_union_of_disjoint (disjoint_union_left.mpr ⟨hat,hbt⟩),
      card_union_of_disjoint hab, ha, hb, ht]
  have h := counts s (A ∪ B ∪ T) ht ha' hb' hr
  simp only [event_union] at h
  obtain ⟨hd, hratio, hstrict⟩ := normalized_gap h
  simp only [given_card]
  exact ⟨div_pos hd (trial_pos _), hratio, hstrict⟩

def I : Finset C := {5}
def J : Finset C := {6}
def K : Finset C := {0,1,2,3,4}

/-- An explicit graph with exactly 2478 t vertices for every positive integer t. -/
theorem counterexample (t : ℕ) (ht : 0 < t) :
    Fintype.card (Vertex t) = t * 2478 ∧
    Disjoint I J ∧ Disjoint I K ∧ Disjoint J K ∧
    0 < prob (event t K) ∧
    1141 * (given (event t I) (event t K) * given (event t J) (event t K)) <
      1000 * given (event t I ∩ event t J) (event t K) ∧
    given (event t I) (event t K) * given (event t J) (event t K) <
      given (event t I ∩ event t J) (event t K) := by
  obtain ⟨s,rfl⟩ := Nat.exists_eq_succ_of_ne_zero (Nat.ne_of_gt ht)
  refine ⟨vertex_card _, by decide, by decide, by decide, ?_⟩
  exact conditional_for_sets s (A := I) (B := J) (T := K)
    (by decide) (by decide) (by decide) (by decide) (by decide) (by decide)

end
end Kernel7

