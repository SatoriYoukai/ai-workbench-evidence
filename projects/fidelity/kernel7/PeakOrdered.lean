import Lift
import Ordered

/-!
The peak of a single complete box includes a fixed choice of sides
for free colours at every pair. Its ordered recursion uses no quotient.
-/
namespace Kernel7
set_option maxRecDepth 10000
set_option maxHeartbeats 12000000
set_option exponentiation.threshold 4096

theorem ordered_V : biggest peakTerm 7 6 = V := by decide +kernel

theorem coarse_all (s : Nat) :
    (19 * 2000000^s) * (U*V^s)^2 <
      20 * (D^(s+1) * (fact 7 * E^(s+1))) := by
  induction s with
  | zero =>
    simpa only [Nat.zero_add, Nat.pow_zero, Nat.mul_one, Nat.pow_one,
      Nat.mul_assoc] using coarse_bound
  | succ s ih =>
    have hpos : 0 < D * E := Nat.lt_of_le_of_lt (Nat.zero_le _) growth_bound
    calc
      _ = ((19 * 2000000^s) * (U*V^s)^2) * (2000000 * V^2) := by
        rw [Nat.pow_succ 2000000 s, Nat.pow_succ V s, ← Nat.mul_assoc U,
          Nat.mul_pow (U * V^s) V]
        ac_rfl
      _ < (20 * (D^(s+1) * (fact 7 * E^(s+1)))) * (D*E) :=
        Nat.mul_lt_mul_of_lt_of_le ih (Nat.le_of_lt growth_bound) hpos
      _ = _ := by
        rw [Nat.pow_succ D (s+1), Nat.pow_succ E (s+1)]
        ac_rfl

theorem geometric_gap (s : Nat) :
    (19 * 2000000^s) * (upper6 s)^2 < 20 * (lower5 s * lower7 s) := by
  have h5 : D^(s+1) ≤ lower5 s := by
    cases s with
    | zero => decide +kernel
    | succ s => exact Nat.le_refl _
  exact Nat.lt_of_lt_of_le (coarse_all s)
    (Nat.mul_le_mul_left 20 (Nat.mul_le_mul_right (lower7 s) h5))

end Kernel7
#print axioms Kernel7.ordered_V
#print axioms Kernel7.coarse_all
#print axioms Kernel7.geometric_gap

