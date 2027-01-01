import Bounds

/-!
Algebraic consequence for every positive integer blow-up factor.
The index s counts additional copies of each vertex, so the factor is s+1.
-/
namespace Kernel7
set_option exponentiation.threshold 4096
set_option maxRecDepth 10000
set_option maxHeartbeats 4000000

def lower5 : Nat → Nat
  | 0 => L
  | s+1 => D^(s+2)

def lower7 (s : Nat) := fact 7 * E^(s+1)
def upper6 (s : Nat) := U * V^s

/-- A useful general induction step. Any bound W satisfying the two
numeric premises can replace V in this purely algebraic argument. -/
theorem lift_numeric (W : Nat)
    (hfirst : 1141 * (U*W)^2 < 1000 * (D^2 * (fact 7 * E^2)))
    (hstep : W^2 < D*E) (s : Nat) :
    1141 * (U*W^s)^2 < 1000 * (lower5 s * lower7 s) := by
  cases s with
  | zero =>
    simpa only [lower5, lower7, Nat.zero_add, Nat.pow_zero, Nat.mul_one, Nat.pow_one,
      Nat.mul_assoc] using base_bound
  | succ n =>
    induction n with
    | zero =>
      simpa only [lower5, lower7, Nat.zero_add, Nat.pow_one] using hfirst
    | succ n ih =>
      have hpos : 0 < D * E := Nat.lt_of_le_of_lt (Nat.zero_le _) hstep
      calc
        _ = (1141 * (U*W^(n+1))^2) * W^2 := by
          rw [Nat.pow_succ W (n+1), ← Nat.mul_assoc U, Nat.mul_pow, Nat.mul_assoc]
        _ < (1000 * (lower5 (n+1) * lower7 (n+1))) * (D*E) :=
           Nat.mul_lt_mul_of_lt_of_le ih (Nat.le_of_lt hstep) hpos
        _ = _ := by
          simp only [lower5, lower7]
          rw [Nat.pow_succ D (n+2), Nat.pow_succ E (n+2)]
          ac_rfl

theorem all_factors (s : Nat) :
    1141 * (upper6 s)^2 < 1000 * (lower5 s * lower7 s) := by
  exact lift_numeric V (by decide +kernel)
    (Nat.lt_of_le_of_lt (Nat.le_mul_of_pos_left _ (by decide)) growth_bound) s

/-- This applies to two six-colour counts N6a and N6b independently,
without needing a separate assertion of colour symmetry. -/
theorem count_gap (s N5 N6a N6b N7 : Nat) (h5 : lower5 s ≤ N5)
    (h6a : N6a ≤ upper6 s) (h6b : N6b ≤ upper6 s) (h7 : lower7 s ≤ N7) :
    1141 * (N6a*N6b) < 1000 * (N5*N7) := by
  have h := all_factors s
  rw [Nat.pow_two] at h
  exact Nat.lt_of_le_of_lt (Nat.mul_le_mul_left _ (Nat.mul_le_mul h6a h6b))
    (Nat.lt_of_lt_of_le h (Nat.mul_le_mul_left _ (Nat.mul_le_mul h5 h7)))

end Kernel7
#check Kernel7.all_factors
#check Kernel7.count_gap
#print axioms Kernel7.all_factors
#print axioms Kernel7.count_gap
