import Model

/-!
Five restricted colours. Selectors have only the two unrestricted colours.
At scale one we allow a single restricted colour on each left part, provided
it actually occurs and is then forbidden on the matching right part.
-/
namespace Kernel7
open Finset
open scoped Classical
noncomputable section
set_option maxRecDepth 8000
set_option exponentiation.threshold 4096
variable {t : ℕ} {T : Finset C} {f : Trial t}

def plain (T : Finset C) : Finset TwoWords :=
  words x Tᶜ ×ˢ words y univ

def special (T : Finset C) (c : C) : Finset TwoWords :=
  (words x (insert c Tᶜ) \ words x Tᶜ) ×ˢ words y ({c} : Finset C)ᶜ

def choices (T : Finset C) : Finset TwoWords :=
  plain T ∪ T.biUnion (special T)

def fiveBox (T : Finset C) (S : Finset TwoWords) : Finset Paint :=
  Fintype.piFinset (fun _ => words w Tᶜ) ×ˢ
    Fintype.piFinset (fun _ => S)

lemma words_mono {n : ℕ} {A B : Finset C} (h : A ⊆ B) : words n A ⊆ words n B :=
  fun _ hv => mem_words.mpr fun i => h (mem_words.mp hv i)

lemma special_occurs {z : TwoWords} {c : C} (hz : z ∈ special T c) :
    ∃ a, z.1 a = c := by
  obtain ⟨hi,ho⟩ := mem_sdiff.mp (mem_product.mp hz).1
  by_contra hn
  apply ho
  refine mem_words.mpr fun a => ?_
  exact (mem_insert.mp (mem_words.mp hi a)).resolve_left (fun h => hn ⟨a,h⟩)

lemma special_left {z : TwoWords} {c d : C} {a : Fin x}
    (hz : z ∈ special T c) (hd : d ∈ T) (he : z.1 a = d) : d = c := by
  have hi := (mem_sdiff.mp (mem_product.mp hz).1).1
  have ha := mem_words.mp hi a
  rw [he] at ha
  exact (mem_insert.mp ha).resolve_right (fun h => mem_compl.mp h hd)

lemma plain_card (hT : T.card = 5) :
    (plain T).card = 2^x * 7^y := by
  rw [plain, card_product, card_words, card_words, card_compl, card_univ, hT, Fintype.card_fin]

lemma choices_card (hT : T.card = 5) :
    (choices T).card = 2^x * 7^y + 5*(3^x - 2^x)*6^y := by
  have hd : Disjoint (plain T) (T.biUnion (special T)) := by
    apply disjoint_left.mpr
    intro z hz he
    obtain ⟨c,_,hc⟩ := mem_biUnion.mp he
    exact (mem_sdiff.mp (mem_product.mp hc).1).2 (mem_product.mp hz).1
  have hs : (↑T : Set C).PairwiseDisjoint (special T) := by
    intro c hc d _ hne
    apply disjoint_left.mpr
    intro z hzc hzd
    obtain ⟨a,ha⟩ := special_occurs hzc
    exact hne (special_left hzd hc ha)
  have hc (c : C) (h : c ∈ T) : (special T c).card = (3^x - 2^x)*6^y := by
    have hsub : words x Tᶜ ⊆ words x (insert c Tᶜ) := words_mono (subset_insert _ _)
    have hn : c ∉ Tᶜ := fun hh => mem_compl.mp hh h
    rw [special, card_product, card_sdiff_of_subset hsub, card_words, card_words,
      card_words, card_compl ({c} : Finset C), card_insert_of_notMem hn, card_compl T, card_singleton,
      hT, Fintype.card_fin]
  rw [choices, card_union_of_disjoint hd, plain_card hT, card_biUnion hs]
  rw [Finset.sum_congr rfl hc, sum_const, hT, smul_eq_mul, Nat.mul_assoc]

lemma fiveBox_card (hT : T.card = 5) (S : Finset TwoWords) :
    (fiveBox T S).card = 2^(7*w) * S.card^21 := by
  rw [fiveBox, card_product, Fintype.card_piFinset, Fintype.card_piFinset,
    prod_const, prod_const, card_words, card_compl, card_univ, card_univ,
    card_pair, hT, Fintype.card_fin, Nat.mul_comm 7 w, Nat.pow_mul]

lemma five_no_seat {S : Finset TwoWords} (hf : f ∈ copies t (fiveBox T S))
    (c : C) (hc : c ∈ T) (i : C) : ¬ onSeat f i c := by
  rintro ⟨k,a,ha⟩
  have hs := (mem_product.mp (mem_copies.mp hf k)).1
  have he := mem_words.mp (Fintype.mem_piFinset.mp hs i) a
  rw [ha] at he
  exact mem_compl.mp he hc

lemma five_safe {S : Finset TwoWords} (hf : f ∈ copies t (fiveBox T S))
    (hs : ∀ c ∈ T, ∀ p, onLeft f p c → ¬ onRight f p c) : f ∈ event t T := by
  refine mem_event.mpr fun c hc => ?_
  have hn := five_no_seat hf c hc
  exact ⟨fun i _ h => (hn i h).elim, fun i _ h => (hn i h).elim,
    fun i _ h => (hn i h).elim, hs c hc⟩

lemma plain_safe (t : ℕ) (T : Finset C) :
    copies t (fiveBox T (plain T)) ⊆ event t T := by
  intro f hf
  apply five_safe hf
  rintro c hc p ⟨k,a,ha⟩
  have hp := Fintype.mem_piFinset.mp (mem_product.mp (mem_copies.mp hf k)).2 p
  have he := mem_words.mp (mem_product.mp hp).1 a
  rw [ha] at he
  exact (mem_compl.mp he hc).elim

lemma choices_safe (t : ℕ) [Subsingleton (Fin t)] (T : Finset C) :
    copies t (fiveBox T (choices T)) ⊆ event t T := by
  intro f hf
  refine five_safe (t := t) (T := T) (f := f) (S := choices T) hf ?_
  rintro c hc p ⟨k,a,ha⟩ ⟨l,b,hb⟩
  have hkl : k = l := Subsingleton.elim _ _
  subst l
  have hp := Fintype.mem_piFinset.mp (mem_product.mp (mem_copies.mp hf k)).2 p
  rcases mem_union.mp hp with hplain | hu
  · have he := mem_words.mp (mem_product.mp hplain).1 a
    rw [ha] at he
    exact mem_compl.mp he hc
  · obtain ⟨d,_,hd⟩ := mem_biUnion.mp hu
    have hcd := special_left hd hc ha
    have hr := mem_words.mp (mem_product.mp hd).2 b
    rw [hb,hcd] at hr
    exact mem_compl.mp hr (mem_singleton_self d)

theorem five_count (s : ℕ) (hT : T.card = 5) :
    lower5 s ≤ (event (s+1) T).card := by
  cases s with
  | zero =>
    have h := card_le_card (choices_safe 1 T)
    rw [card_copies, fiveBox_card hT, choices_card hT, Nat.pow_one] at h
    exact h
  | succ s =>
    have h := card_le_card (plain_safe (s+2) T)
    rw [card_copies, fiveBox_card hT, plain_card hT] at h
    have he : 2^(7*w) * (2^x * 7^y)^21 = D := by
      rw [D, Nat.pow_add, Nat.mul_pow, Nat.mul_comm 21 x, Nat.mul_comm 21 y,
        Nat.pow_mul 2 x, Nat.pow_mul 7 y, Nat.mul_assoc]
    rw [he] at h
    exact h

end
end Kernel7

