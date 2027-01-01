import Bounds

/-!
Alternative grouping by all ordered occupancy lists. The first choice r
selects the subset of the remaining b colours assigned to the next selector.
-/
namespace Kernel7
set_option maxRecDepth 10000
set_option maxHeartbeats 12000000

def weighted : (List Nat → Nat) → Nat → Nat → Nat
  | g, 0, _ => g []
  | g, n+1, b =>
    ((List.range (b+1)).map fun r =>
      choose b r * weighted (fun ds => g (r :: ds)) n (b-r)).sum

def biggest : (List Nat → Nat) → Nat → Nat → Nat
  | g, 0, _ => g []
  | g, n+1, b =>
    peak ((List.range (b+1)).map fun r =>
      biggest (fun ds => g (r :: ds)) n (b-r))

def assignmentBound (d : List Nat) :=
  selectors d * pairProduct (pairBound (unused d)) d

def W := assignmentBound [1,1,1,0,0,0,0]

theorem ordered_mass : weighted (fun _ => 1) 7 6 = 8^6 := by decide +kernel

theorem ordered_U : weighted assignmentBound 7 6 = U := by decide +kernel

theorem ordered_W : biggest assignmentBound 7 6 = W := by decide +kernel

theorem W_step : 8000 * W^2 < D * E := by decide +kernel

end Kernel7
#print axioms Kernel7.ordered_mass
#print axioms Kernel7.ordered_U
#print axioms Kernel7.ordered_W
#print axioms Kernel7.W_step
