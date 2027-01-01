import Public
import PeakUpper

/-!
The same seven-colour family has a conditional correlation ratio growing
at least geometrically. All probabilities below are on vertex functions.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section
set_option maxRecDepth 8000
set_option exponentiation.threshold 4096

lemma growth_counts (s : ℕ) {T A B : Finset C} (R : Finset C)
    (ht : T.card = 5) (ha : A.card = 6) (hb : B.card = 6) :
    (19 * 2000000^s) * ((event (s+1) A).card * (event (s+1) B).card) <
      20 * ((event (s+1) T).card * (event (s+1) R).card) := by
  have h := geometric_gap s
  rw [Nat.pow_two] at h
  exact Nat.lt_of_le_of_lt
    (Nat.mul_le_mul_left _ (Nat.mul_le_mul (six_count_peak s ha) (six_count_peak s hb)))
    (Nat.lt_of_lt_of_le h
      (Nat.mul_le_mul_left _ (Nat.mul_le_mul (five_count s ht) (seven_count s R))))

lemma growth_normalized {s a b c d : ℕ}
    (h : (19 * 2000000^s) * (b*c) < 20 * (d*a)) :
    (19 * 2000000^s) * ((b : ℝ)/d * ((c : ℝ)/d)) < 20 * ((a : ℝ)/d) := by
  have hd : 0 < (d : ℝ) := by
    have hd' : 0 < d := by
      by_contra hn
      have hz : d = 0 := Nat.eq_zero_of_not_pos hn
      rw [hz, zero_mul, mul_zero] at h
      exact Nat.not_lt_zero _ h
    exact_mod_cast hd'
  have hreal : (19 * 2000000^s) * ((b : ℝ)*c) < 20 * ((d : ℝ)*a) := by
    exact_mod_cast h
  rw [div_mul_div_comm, ← mul_div_assoc, ← mul_div_assoc,
    div_lt_div_iff₀ (mul_pos hd hd) hd]
  convert mul_lt_mul_of_pos_right hreal hd using 1
  ring

/-- At factor s+1 the quantitative lower bound is (19/20) · 2000000^s.
The independent theorem graph_gap also gives a strict bound of 1141/1000,
which is useful at s=0. -/
theorem graph_growth (s : ℕ) {A B T : Finset C}
    (ha : A.card = 1) (hb : B.card = 1) (ht : T.card = 5)
    (hat : Disjoint A T) (hbt : Disjoint B T) :
    (19 * 2000000^s) / 20 <
      conditional (good (graph (s+1)) A ∩ good (graph (s+1)) B) (good (graph (s+1)) T) /
        (conditional (good (graph (s+1)) A) (good (graph (s+1)) T) *
          conditional (good (graph (s+1)) B) (good (graph (s+1)) T)) := by
  have ha' : (A ∪ T).card = 6 := by rw [card_union_of_disjoint hat, ha, ht]
  have hb' : (B ∪ T).card = 6 := by rw [card_union_of_disjoint hbt, hb, ht]
  have h := growth_counts s (A ∪ B ∪ T) ht ha' hb'
  simp only [event_union] at h
  rw [← image_event, ← image_event, ← image_event,
    ← Finset.image_inter _ _ (encoding _).injective, image_given, image_given, image_given]
  rw [div_lt_div_iff₀ (by norm_num : (0 : ℝ) < 20)
    (mul_pos (given_pos s A T) (given_pos s B T))]
  simp only [given_card]
  exact (growth_normalized h).trans_eq (mul_comm _ _)

def ratio (t : ℕ) : ℝ :=
  conditional (good (graph t) I ∩ good (graph t) J) (good (graph t) K) /
    (conditional (good (graph t) I) (good (graph t) K) *
      conditional (good (graph t) J) (good (graph t) K))

theorem ratio_lower (t : ℕ) (ht : 0 < t) :
    max (1141 / 1000) ((19 * 2000000^(t-1)) / 20) < ratio t := by
  obtain ⟨s,rfl⟩ := Nat.exists_eq_succ_of_ne_zero (Nat.ne_of_gt ht)
  have h₁ := graph_gap (s+1) (Nat.succ_pos s) (A := I) (B := J) (T := K)
    (by decide) (by decide) (by decide) (by decide) (by decide) (by decide)
  have h₂ := graph_growth s (A := I) (B := J) (T := K)
    (by decide) (by decide) (by decide) (by decide) (by decide)
  exact max_lt h₁.2.2.2.1 h₂

end
end Kernel7

#check Kernel7.six_count_peak
#check Kernel7.graph_growth
#print Kernel7.ratio
#check Kernel7.ratio_lower
#print axioms Kernel7.six_count_peak
#print axioms Kernel7.graph_growth
#print axioms Kernel7.ratio_lower
