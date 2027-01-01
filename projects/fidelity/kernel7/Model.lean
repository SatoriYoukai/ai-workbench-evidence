import Assignments
import Mathlib.Combinatorics.SimpleGraph.Basic

/-!
The explicit seven-colour graph. A trial records the colours in each of
t copies of every vertex. Adjacency ignores the copy indices, including
when the two copies differ. This is a blow-up with complete joins.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section

abbrev EdgeIndex := Pair 7
abbrev Word (n : ℕ) := Fin n → C
abbrev TwoWords := Word x × Word y
abbrev Paint := (C → Word w) × (EdgeIndex → TwoWords)
abbrev Trial (t : ℕ) := Fin t → Paint
abbrev Node := (C × Fin w) ⊕ (EdgeIndex × (Fin x ⊕ Fin y))
abbrev Vertex (t : ℕ) := Fin t × Node

def hits (p : EdgeIndex) (i : C) : Prop := i = p.1.1 ∨ i = p.1.2

def adjacent : Node → Node → Prop
  | .inl (i,_), .inl (j,_) => i ≠ j
  | .inl (i,_), .inr (p,.inl _) => ¬ hits p i
  | .inr (p,.inl _), .inl (i,_) => ¬ hits p i
  | .inl (i,_), .inr (p,.inr _) => hits p i
  | .inr (p,.inr _), .inl (i,_) => hits p i
  | .inr (p,.inl _), .inr (q,.inr _) => p = q
  | .inr (p,.inr _), .inr (q,.inl _) => p = q
  | _, _ => False

def graph (t : ℕ) : SimpleGraph (Vertex t) where
  Adj a b := adjacent a.2 b.2
  symm := ⟨by
    rintro ⟨_, ⟨i,a⟩ | ⟨p,b | c⟩⟩ ⟨_, ⟨j,d⟩ | ⟨q,e | f⟩⟩ h
    all_goals simp only [adjacent] at h ⊢
    all_goals first | exact h | exact h.symm⟩
  loopless := ⟨by
    rintro ⟨_, ⟨i,a⟩ | ⟨p,b | c⟩⟩
    all_goals simp [adjacent]⟩

theorem vertex_card (t : ℕ) : Fintype.card (Vertex t) = t * 2478 := by
  norm_num [Vertex, Node, EdgeIndex, C, w, x, y, Fintype.card_prod, Fintype.card_sum, card_pair]

def readColour (f : Paint) : Node → C
  | .inl (i,a) => f.1 i a
  | .inr (p,.inl a) => (f.2 p).1 a
  | .inr (p,.inr b) => (f.2 p).2 b

def encoding (t : ℕ) : Trial t ≃ (Vertex t → C) where
  toFun f v := readColour (f v.1) v.2
  invFun σ k := (fun i a => σ (k,.inl (i,a)),
    fun p => (fun a => σ (k,.inr (p,.inl a)), fun b => σ (k,.inr (p,.inr b))))
  left_inv f := rfl
  right_inv σ := by
    funext v
    rcases v with ⟨_, ⟨_,_⟩ | ⟨_,_ | _⟩⟩ <;> rfl

variable {t : ℕ}

def onSeat (f : Trial t) (i c : C) := ∃ k a, (f k).1 i a = c
def onLeft (f : Trial t) (p : EdgeIndex) (c : C) := ∃ k a, ((f k).2 p).1 a = c
def onRight (f : Trial t) (p : EdgeIndex) (c : C) := ∃ k b, ((f k).2 p).2 b = c

structure Rule (f : Trial t) (c : C) : Prop where
  unique : ∀ i j, onSeat f i c → onSeat f j c → i = j
  left : ∀ i p, onSeat f i c → onLeft f p c → hits p i
  right : ∀ i p, onSeat f i c → onRight f p c → ¬ hits p i
  separate : ∀ p, onLeft f p c → ¬ onRight f p c

theorem rule_iff (f : Trial t) (c : C) : Rule f c ↔
    ∀ a b : Vertex t, encoding t f a = c → encoding t f b = c → ¬ (graph t).Adj a b := by
  constructor
  · intro h
    rintro ⟨k, ⟨i,a⟩ | ⟨p,b | d⟩⟩ ⟨l, ⟨j,e⟩ | ⟨q,g | m⟩⟩ ha hb
    · exact fun hne => hne (h.unique i j ⟨k,a,ha⟩ ⟨l,e,hb⟩)
    · exact fun hn => hn (h.left i q ⟨k,a,ha⟩ ⟨l,g,hb⟩)
    · exact h.right i q ⟨k,a,ha⟩ ⟨l,m,hb⟩
    · exact fun hn => hn (h.left j p ⟨l,e,hb⟩ ⟨k,b,ha⟩)
    · exact fun he => he
    · change p ≠ q
      rintro rfl
      exact h.separate p ⟨k,b,ha⟩ ⟨l,m,hb⟩
    · exact h.right j p ⟨l,e,hb⟩ ⟨k,d,ha⟩
    · change p ≠ q
      rintro rfl
      exact h.separate p ⟨l,g,hb⟩ ⟨k,d,ha⟩
    · exact fun he => he
  · intro h
    constructor
    · rintro i j ⟨k,a,ha⟩ ⟨l,b,hb⟩
      by_contra hn
      exact h (k,.inl (i,a)) (l,.inl (j,b)) ha hb hn
    · rintro i p ⟨k,a,ha⟩ ⟨l,b,hb⟩
      by_contra hn
      exact h (k,.inl (i,a)) (l,.inr (p,.inl b)) ha hb hn
    · rintro i p ⟨k,a,ha⟩ ⟨l,b,hb⟩ hn
      exact h (k,.inl (i,a)) (l,.inr (p,.inr b)) ha hb hn
    · rintro p ⟨k,a,ha⟩ ⟨l,b,hb⟩
      exact h (k,.inr (p,.inl a)) (l,.inr (p,.inr b)) ha hb (show p = p from rfl)

def event (t : ℕ) (T : Finset C) : Finset (Trial t) :=
  univ.filter fun f => ∀ c ∈ T, Rule f c

lemma mem_event {f : Trial t} {T : Finset C} :
    f ∈ event t T ↔ ∀ c ∈ T, Rule f c := by simp [event]

theorem event_graph (t : ℕ) (T : Finset C) (f : Trial t) :
    f ∈ event t T ↔ ∀ c ∈ T, ∀ a b : Vertex t,
      encoding t f a = c → encoding t f b = c → ¬ (graph t).Adj a b := by
  simp only [mem_event, rule_iff]

theorem event_union (t : ℕ) (A B : Finset C) :
    event t (A ∪ B) = event t A ∩ event t B := by
  ext f
  simp only [mem_event, mem_inter, mem_union]
  exact ⟨fun h => ⟨fun c hc => h c (.inl hc), fun c hc => h c (.inr hc)⟩,
    fun h c hc => hc.elim (h.1 c) (h.2 c)⟩

def words (n : ℕ) (A : Finset C) : Finset (Word n) :=
  Fintype.piFinset (fun _ => A)

lemma mem_words {n : ℕ} {a : Word n} {A : Finset C} :
    a ∈ words n A ↔ ∀ i, a i ∈ A := Fintype.mem_piFinset

lemma card_words (n : ℕ) (A : Finset C) : (words n A).card = A.card^n := by
  rw [words, Fintype.card_piFinset, prod_const, card_univ, Fintype.card_fin]

def copies {α : Type} (t : ℕ) (S : Finset α) : Finset (Fin t → α) :=
  Fintype.piFinset (fun _ => S)

lemma mem_copies {α : Type} {S : Finset α} {f : Fin t → α} :
    f ∈ copies t S ↔ ∀ i, f i ∈ S := Fintype.mem_piFinset

lemma card_copies {α : Type} (t : ℕ) (S : Finset α) :
    (copies t S).card = S.card^t := by
  rw [copies, Fintype.card_piFinset, prod_const, card_univ, Fintype.card_fin]

/-- Number of trials satisfying arbitrary simultaneous restrictions at all vertices. -/
theorem independent_count (t : ℕ) (B : Vertex t → Finset C) :
    (univ.filter fun f : Trial t => ∀ v, encoding t f v ∈ B v).card =
      ∏ v, (B v).card := by
  let F := univ.filter fun f : Trial t => ∀ v, encoding t f v ∈ B v
  have he : F.image (encoding t) = Fintype.piFinset B := by
    ext σ
    constructor
    · intro h
      obtain ⟨f,hf,rfl⟩ := mem_image.mp h
      exact Fintype.mem_piFinset.mpr (mem_filter.mp hf).2
    · intro h
      refine mem_image.mpr ⟨(encoding t).symm σ, mem_filter.mpr ⟨mem_univ _, ?_⟩,
        (encoding t).apply_symm_apply σ⟩
      rw [Equiv.apply_symm_apply]
      exact Fintype.mem_piFinset.mp h
  rw [← Fintype.card_piFinset B, ← he, Finset.card_image_of_injective _ (encoding t).injective]

end
end Kernel7
