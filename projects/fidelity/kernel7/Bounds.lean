/-!
Exact natural-number certificate for the positive bounds in the seven-colour
construction. All finite calculations use kernel reduction. The combinatorial
interpretation of the formulas is a separate question.
-/
namespace Kernel7
set_option maxRecDepth 10000
set_option maxHeartbeats 4000000

def w : Nat := 45
def x : Nat := 17
def y : Nat := 86

def fact : Nat → Nat
  | 0 => 1
  | n+1 => (n+1) * fact n

def choose (n k : Nat) : Nat := fact n / (fact k * fact (n-k))

def prod : List Nat → Nat
  | [] => 1
  | a :: l => a * prod l

def peak : List Nat → Nat
  | [] => 0
  | a :: l => max a (peak l)

/-- Non-increasing lists of length n, entries at most bound, sum at most budget. -/
def profiles : Nat → Nat → Nat → List (List Nat)
  | 0, _, _ => [[]]
  | n+1, budget, bound =>
    (List.range (min budget bound + 1)).flatMap fun i =>
      (profiles n (budget-i) i).map (List.cons i)

def rows := profiles 7 6 6

def unused (d : List Nat) := 6 - d.sum

def denominator (d : List Nat) :=
  fact (unused d) * prod (d.map fact) *
    prod ((List.range 7).map fun j => fact (d.count j))

def multiplicity (d : List Nat) := fact 7 * fact 6 / denominator d

def block (h : Nat) := (1+h)^x * (7-h)^y

def pairBound (u h : Nat) :=
  ((List.range (u+1)).map fun r => choose u r * block (h+r)).sum

def pairPeak (u h : Nat) :=
  peak ((List.range (u+1)).map fun r => block (h+r))

def pairProduct (g : Nat → Nat) : List Nat → Nat
  | [] => 1
  | i :: ds => prod (ds.map fun j => g (i+j)) * pairProduct g ds

def selectors (d : List Nat) := prod (d.map fun i => (1+i)^w)

def upperTerm (d : List Nat) :=
  multiplicity d * selectors d * pairProduct (pairBound (unused d)) d

def peakTerm (d : List Nat) :=
  selectors d * pairProduct (pairPeak (unused d)) d

def U := (rows.map upperTerm).sum
def V := peak (rows.map peakTerm)
def L := 2^(7*w) * (2^x * 7^y + 5*(3^x - 2^x)*6^y)^21
def D := 2^(7*w+21*x) * 7^(21*y)
def E := (2^x * 5^y)^21

theorem size : 7*w + 21*(x+y) = 2478 := by decide +kernel

theorem row_count : rows.length = 30 := by decide +kernel

theorem multiplicities_exact :
    rows.all (fun d => multiplicity d * denominator d == fact 7 * fact 6) = true := by
  decide +kernel

theorem assignment_mass : (rows.map multiplicity).sum = 8^6 := by decide +kernel

theorem base_bound : 1000 * L * fact 7 * E > 1141 * U^2 := by decide +kernel

theorem coarse_bound : 20 * D * fact 7 * E > 19 * U^2 := by decide +kernel

theorem growth_bound : D * E > 2000000 * V^2 := by decide +kernel

end Kernel7

#print axioms Kernel7.size
#print axioms Kernel7.row_count
#print axioms Kernel7.multiplicities_exact
#print axioms Kernel7.assignment_mass
#check Kernel7.base_bound
#check Kernel7.coarse_bound
#check Kernel7.growth_bound
#print axioms Kernel7.base_bound
#print axioms Kernel7.coarse_bound
#print axioms Kernel7.growth_bound
