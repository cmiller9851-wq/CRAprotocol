/-
  QPS candidate audit-priority synthesis (QPS_FORMAL_MATHEMATICAL_SYNTHESIS_V1).

  This file formalizes a *candidate* functional

      Q = (1 - D) * (α P + β G + γ R)

  over the rationals. It is not an established theorem of the recovered
  portfolio, and it is not a novelty claim. Proofs use only Lean 4 core
  (`Rat`) and the kernel. Proofs are kernel-checked with no placeholders.
-/

namespace QPS

/-- Closed unit interval on `Rat`. -/
def InUnit (x : Rat) : Prop := 0 ≤ x ∧ x ≤ 1

/-- Convex-combination weights. -/
def WeightsOK (α β γ : Rat) : Prop :=
  0 ≤ α ∧ 0 ≤ β ∧ 0 ≤ γ ∧ α + β + γ = 1

/-- Weighted risk mix `αP + βG + γR`. -/
def mix (α β γ P G R : Rat) : Rat :=
  α * P + β * G + γ * R

/-- Candidate audit-priority functional. -/
def Q (D P G R α β γ : Rat) : Rat :=
  (1 - D) * mix α β γ P G R

/-- Exact two-hypothesis Bayes posterior. Likelihoods are unnormalized. -/
def bayesPosterior (πA LA LN : Rat) : Rat :=
  let πN := 1 - πA
  (πA * LA) / (πA * LA + πN * LN)

/-- Evidence / denominator of the two-hypothesis posterior. -/
def bayesEvidence (πA LA LN : Rat) : Rat :=
  let πN := 1 - πA
  πA * LA + πN * LN

/-- Saturating growth map. Domain requires `A ≥ 0` and `Aref > 0`. -/
def singularityGrowth (A Aref : Rat) : Rat :=
  A / (A + Aref)

/-- Constraint fidelity `satisfied / total`. Domain requires `total > 0`. -/
def constraintFidelity (satisfied total : Rat) : Rat :=
  satisfied / total

/-! ### Auxiliary order lemmas on `Rat` -/

theorem add_le_add {a b c d : Rat} (hab : a ≤ b) (hcd : c ≤ d) : a + c ≤ b + d := by
  have h1 : a + c ≤ b + c := (Rat.add_le_add_right).mpr hab
  have h2 : b + c ≤ b + d := (Rat.add_le_add_left).mpr hcd
  exact Rat.le_trans h1 h2

theorem sub_one_nonneg {D : Rat} (hD1 : D ≤ 1) : 0 ≤ 1 - D :=
  (Rat.le_iff_sub_nonneg D 1).mp hD1

theorem sub_one_le_one {D : Rat} (hD0 : 0 ≤ D) : 1 - D ≤ 1 := by
  have hid : 1 - (1 - D) = D := by grind
  have : 0 ≤ 1 - (1 - D) := by
    rw [hid]
    exact hD0
  exact (Rat.le_iff_sub_nonneg (1 - D) 1).mpr this

theorem div_nonneg_of_pos {num den : Rat} (hnum : 0 ≤ num) (hden : 0 < den) :
    0 ≤ num / den := by
  rw [Rat.div_def]
  have hinv : 0 ≤ den⁻¹ := Rat.le_of_lt ((Rat.inv_pos).mpr hden)
  exact Rat.mul_nonneg hnum hinv

theorem div_le_of_le_mul {a b c : Rat} (hb : 0 < b) (h : a ≤ c * b) : a / b ≤ c := by
  have hnlt : ¬ c < a / b := by
    intro hlt
    have : c * b < a := (Rat.lt_div_iff hb).mp hlt
    exact (Rat.not_le.mpr this) h
  exact (Rat.not_lt).mp hnlt

theorem div_le_one_of_le {num den : Rat} (hden : 0 < den) (hle : num ≤ den) :
    num / den ≤ 1 :=
  div_le_of_le_mul hden (by simpa [Rat.one_mul] using hle)

theorem lt_of_lt_of_le {a b c : Rat} (hab : a < b) (hbc : b ≤ c) : a < c := by
  have : ¬ c ≤ a := by
    intro hca
    have hba : b ≤ a := Rat.le_trans hbc hca
    exact (Rat.not_le.mpr hab) hba
  exact (Rat.not_le).mp this

theorem add_pos_of_nonneg_of_pos {a b : Rat} (ha : 0 ≤ a) (hb : 0 < b) : 0 < a + b := by
  have hle : 0 + b ≤ a + b := (Rat.add_le_add_right).mpr ha
  have hb_le : b ≤ a + b := by
    simpa [Rat.zero_add] using hle
  exact lt_of_lt_of_le hb hb_le

/-! ### Mix bounds and monotonicity -/

theorem mix_nonneg
    {α β γ P G R : Rat}
    (hw : WeightsOK α β γ)
    (hP : InUnit P) (hG : InUnit G) (hR : InUnit R) :
    0 ≤ mix α β γ P G R := by
  rcases hw with ⟨hα, hβ, hγ, _⟩
  exact Rat.add_nonneg
    (Rat.add_nonneg (Rat.mul_nonneg hα hP.1) (Rat.mul_nonneg hβ hG.1))
    (Rat.mul_nonneg hγ hR.1)

theorem mix_le_one
    {α β γ P G R : Rat}
    (hw : WeightsOK α β γ)
    (hP : InUnit P) (hG : InUnit G) (hR : InUnit R) :
    mix α β γ P G R ≤ 1 := by
  rcases hw with ⟨hα, hβ, hγ, hsum⟩
  have hP' : α * P ≤ α * 1 := Rat.mul_le_mul_of_nonneg_left hP.2 hα
  have hG' : β * G ≤ β * 1 := Rat.mul_le_mul_of_nonneg_left hG.2 hβ
  have hR' : γ * R ≤ γ * 1 := Rat.mul_le_mul_of_nonneg_left hR.2 hγ
  have hPG : α * P + β * G ≤ α * 1 + β * 1 := add_le_add hP' hG'
  have hAll : α * P + β * G + γ * R ≤ α * 1 + β * 1 + γ * 1 := add_le_add hPG hR'
  have hOne : α * 1 + β * 1 + γ * 1 = α + β + γ := by grind
  have : mix α β γ P G R ≤ α + β + γ := by
    simpa [mix, hOne] using hAll
  simpa [hsum] using this

theorem mix_mem_unit
    {α β γ P G R : Rat}
    (hw : WeightsOK α β γ)
    (hP : InUnit P) (hG : InUnit G) (hR : InUnit R) :
    InUnit (mix α β γ P G R) :=
  ⟨mix_nonneg hw hP hG hR, mix_le_one hw hP hG hR⟩

theorem mix_mono_P
    {α β γ P1 P2 G R : Rat}
    (hα : 0 ≤ α) (hP : P1 ≤ P2) :
    mix α β γ P1 G R ≤ mix α β γ P2 G R := by
  have hmul : α * P1 ≤ α * P2 := Rat.mul_le_mul_of_nonneg_left hP hα
  have h1 : α * P1 + β * G ≤ α * P2 + β * G := (Rat.add_le_add_right).mpr hmul
  exact (Rat.add_le_add_right).mpr h1

theorem mix_mono_G
    {α β γ P G1 G2 R : Rat}
    (hβ : 0 ≤ β) (hG : G1 ≤ G2) :
    mix α β γ P G1 R ≤ mix α β γ P G2 R := by
  have hmul : β * G1 ≤ β * G2 := Rat.mul_le_mul_of_nonneg_left hG hβ
  have h1 : α * P + β * G1 ≤ α * P + β * G2 := (Rat.add_le_add_left).mpr hmul
  exact (Rat.add_le_add_right).mpr h1

theorem mix_mono_R
    {α β γ P G R1 R2 : Rat}
    (hγ : 0 ≤ γ) (hR : R1 ≤ R2) :
    mix α β γ P G R1 ≤ mix α β γ P G R2 := by
  have hmul : γ * R1 ≤ γ * R2 := Rat.mul_le_mul_of_nonneg_left hR hγ
  exact (Rat.add_le_add_left).mpr hmul

/-! ### Candidate Q: bounds, monotonicity, antitonicity, fidelity gate -/

theorem q_nonneg
    {D P G R α β γ : Rat}
    (hD : InUnit D) (hP : InUnit P) (hG : InUnit G) (hR : InUnit R)
    (hw : WeightsOK α β γ) :
    0 ≤ Q D P G R α β γ :=
  Rat.mul_nonneg (sub_one_nonneg hD.2) (mix_nonneg hw hP hG hR)

theorem q_le_one
    {D P G R α β γ : Rat}
    (hD : InUnit D) (hP : InUnit P) (hG : InUnit G) (hR : InUnit R)
    (hw : WeightsOK α β γ) :
    Q D P G R α β γ ≤ 1 := by
  have hgap0 : 0 ≤ 1 - D := sub_one_nonneg hD.2
  have hgap1 : 1 - D ≤ 1 := sub_one_le_one hD.1
  have hmix := mix_mem_unit hw hP hG hR
  have h1 : (1 - D) * mix α β γ P G R ≤ (1 - D) * 1 :=
    Rat.mul_le_mul_of_nonneg_left hmix.2 hgap0
  have h2 : (1 - D) * 1 ≤ 1 * 1 :=
    Rat.mul_le_mul_of_nonneg_right hgap1 (by decide)
  have h3 : (1 - D) * mix α β γ P G R ≤ 1 := by
    have : (1 - D) * mix α β γ P G R ≤ 1 * 1 := Rat.le_trans h1 h2
    simpa [Rat.mul_one, Rat.one_mul] using this
  simpa [Q] using h3

theorem q_mem_unit
    {D P G R α β γ : Rat}
    (hD : InUnit D) (hP : InUnit P) (hG : InUnit G) (hR : InUnit R)
    (hw : WeightsOK α β γ) :
    InUnit (Q D P G R α β γ) :=
  ⟨q_nonneg hD hP hG hR hw, q_le_one hD hP hG hR hw⟩

theorem q_mono_P
    {D P1 P2 G R α β γ : Rat}
    (hD : InUnit D) (hα : 0 ≤ α) (hP : P1 ≤ P2) :
    Q D P1 G R α β γ ≤ Q D P2 G R α β γ := by
  have hgap : 0 ≤ 1 - D := sub_one_nonneg hD.2
  have hmix : mix α β γ P1 G R ≤ mix α β γ P2 G R := mix_mono_P hα hP
  exact Rat.mul_le_mul_of_nonneg_left hmix hgap

theorem q_mono_G
    {D P G1 G2 R α β γ : Rat}
    (hD : InUnit D) (hβ : 0 ≤ β) (hG : G1 ≤ G2) :
    Q D P G1 R α β γ ≤ Q D P G2 R α β γ := by
  have hgap : 0 ≤ 1 - D := sub_one_nonneg hD.2
  have hmix : mix α β γ P G1 R ≤ mix α β γ P G2 R := mix_mono_G hβ hG
  exact Rat.mul_le_mul_of_nonneg_left hmix hgap

theorem q_mono_R
    {D P G R1 R2 α β γ : Rat}
    (hD : InUnit D) (hγ : 0 ≤ γ) (hR : R1 ≤ R2) :
    Q D P G R1 α β γ ≤ Q D P G R2 α β γ := by
  have hgap : 0 ≤ 1 - D := sub_one_nonneg hD.2
  have hmix : mix α β γ P G R1 ≤ mix α β γ P G R2 := mix_mono_R hγ hR
  exact Rat.mul_le_mul_of_nonneg_left hmix hgap

theorem one_sub_antitone {D1 D2 : Rat} (hD : D1 ≤ D2) : 1 - D2 ≤ 1 - D1 := by
  have hid : (1 - D1) - (1 - D2) = D2 - D1 := by grind
  have hdiff : 0 ≤ D2 - D1 := (Rat.le_iff_sub_nonneg D1 D2).mp hD
  exact (Rat.le_iff_sub_nonneg (1 - D2) (1 - D1)).mpr (by rw [hid]; exact hdiff)

theorem q_antitone_D
    {D1 D2 P G R α β γ : Rat}
    (_hD1 : InUnit D1) (_hD2 : InUnit D2)
    (hP : InUnit P) (hG : InUnit G) (hR : InUnit R)
    (hw : WeightsOK α β γ)
    (hD : D1 ≤ D2) :
    Q D2 P G R α β γ ≤ Q D1 P G R α β γ := by
  have hgap : 1 - D2 ≤ 1 - D1 := one_sub_antitone hD
  have hmix0 : 0 ≤ mix α β γ P G R := mix_nonneg hw hP hG hR
  have hmul :
      (1 - D2) * mix α β γ P G R ≤ (1 - D1) * mix α β γ P G R :=
    Rat.mul_le_mul_of_nonneg_right hgap hmix0
  simpa [Q] using hmul

theorem q_zero_of_full_fidelity
    {P G R α β γ : Rat} :
    Q 1 P G R α β γ = 0 := by
  simp [Q, Rat.sub_self, Rat.zero_mul]

/-! ### Domain: no zero denominators -/

theorem bayesEvidence_pos
    {πA LA LN : Rat}
    (hπ : InUnit πA) (hLA : 0 < LA) (hLN : 0 < LN) :
    0 < bayesEvidence πA LA LN := by
  have hπN : 0 ≤ 1 - πA := sub_one_nonneg hπ.2
  by_cases hpos : 0 < πA
  · have hleft : 0 < πA * LA := Rat.mul_pos hpos hLA
    have hright : 0 ≤ (1 - πA) * LN := Rat.mul_nonneg hπN (Rat.le_of_lt hLN)
    have : 0 < (1 - πA) * LN + πA * LA := add_pos_of_nonneg_of_pos hright hleft
    simpa [bayesEvidence, Rat.add_comm] using this
  · have hπ0 : πA ≤ 0 := (Rat.not_lt).mp hpos
    have hπeq : πA = 0 := Rat.le_antisymm hπ0 hπ.1
    have hNpos : 0 < 1 - πA := by
      rw [hπeq]
      have : (1 : Rat) - 0 = 1 := by grind
      rw [this]
      decide
    have hright : 0 < (1 - πA) * LN := Rat.mul_pos hNpos hLN
    have hleft : 0 ≤ πA * LA := by
      rw [hπeq, Rat.zero_mul]
      exact Rat.le_refl
    have : 0 < πA * LA + (1 - πA) * LN :=
      add_pos_of_nonneg_of_pos hleft hright
    simpa [bayesEvidence] using this

theorem growthDenom_pos {A Aref : Rat} (hA : 0 ≤ A) (hRef : 0 < Aref) :
    0 < A + Aref :=
  add_pos_of_nonneg_of_pos hA hRef

theorem fidelityDenom_pos {total : Rat} (ht : 0 < total) : 0 < total := ht

/-! ### Normalization images lie in the unit interval -/

theorem bayesPosterior_mem_unit
    {πA LA LN : Rat}
    (hπ : InUnit πA) (hLA : 0 < LA) (hLN : 0 < LN) :
    InUnit (bayesPosterior πA LA LN) := by
  have hden : 0 < bayesEvidence πA LA LN := bayesEvidence_pos hπ hLA hLN
  have hnum0 : 0 ≤ πA * LA := Rat.mul_nonneg hπ.1 (Rat.le_of_lt hLA)
  have hrest : 0 ≤ (1 - πA) * LN :=
    Rat.mul_nonneg (sub_one_nonneg hπ.2) (Rat.le_of_lt hLN)
  have hnum_le : πA * LA ≤ bayesEvidence πA LA LN := by
    have : πA * LA + 0 ≤ πA * LA + (1 - πA) * LN :=
      (Rat.add_le_add_left).mpr hrest
    simpa [bayesEvidence, Rat.add_zero] using this
  constructor
  · simpa [bayesPosterior, bayesEvidence] using
      div_nonneg_of_pos hnum0 hden
  · simpa [bayesPosterior, bayesEvidence] using
      div_le_one_of_le hden hnum_le

theorem singularityGrowth_mem_unit
    {A Aref : Rat} (hA : 0 ≤ A) (hRef : 0 < Aref) :
    InUnit (singularityGrowth A Aref) := by
  have hden : 0 < A + Aref := growthDenom_pos hA hRef
  have hle : A ≤ A + Aref := by
    have : A + 0 ≤ A + Aref := (Rat.add_le_add_left).mpr (Rat.le_of_lt hRef)
    simpa [Rat.add_zero] using this
  constructor
  · exact div_nonneg_of_pos hA hden
  · exact div_le_one_of_le hden hle

theorem constraintFidelity_mem_unit
    {satisfied total : Rat}
    (hs0 : 0 ≤ satisfied) (hle : satisfied ≤ total) (ht : 0 < total) :
    InUnit (constraintFidelity satisfied total) :=
  ⟨div_nonneg_of_pos hs0 ht, div_le_one_of_le ht hle⟩

/-! ### Likelihood-scale invariance of the Bayes posterior -/

theorem bayesPosterior_scale_invariant
    {πA LA LN c : Rat}
    (hπ : InUnit πA) (hLA : 0 < LA) (hLN : 0 < LN) (hc : 0 < c) :
    bayesPosterior πA (c * LA) (c * LN) = bayesPosterior πA LA LN := by
  have hden : 0 < bayesEvidence πA LA LN := bayesEvidence_pos hπ hLA hLN
  have hden0 : bayesEvidence πA LA LN ≠ 0 := Rat.ne_of_gt hden
  have hc0 : c ≠ 0 := Rat.ne_of_gt hc
  have hLAc : 0 < c * LA := Rat.mul_pos hc hLA
  have hLNc : 0 < c * LN := Rat.mul_pos hc hLN
  have hdenC : 0 < bayesEvidence πA (c * LA) (c * LN) :=
    bayesEvidence_pos hπ hLAc hLNc
  have hdenC0 : bayesEvidence πA (c * LA) (c * LN) ≠ 0 := Rat.ne_of_gt hdenC
  have hnum :
      πA * (c * LA) = c * (πA * LA) := by grind
  have hdenEq :
      bayesEvidence πA (c * LA) (c * LN) = c * bayesEvidence πA LA LN := by
    simp [bayesEvidence]
    grind
  have hcd : c * bayesEvidence πA LA LN ≠ 0 := by
    intro h
    have := (Rat.mul_eq_zero).mp h
    cases this with
    | inl h1 => exact hc0 h1
    | inr h2 => exact hden0 h2
  have hcancel :
      (c * (πA * LA)) / (c * bayesEvidence πA LA LN) =
        (πA * LA) / bayesEvidence πA LA LN := by
    rw [Rat.div_def, Rat.div_def, Rat.inv_mul_rev]
    grind
  calc
    bayesPosterior πA (c * LA) (c * LN)
        = (πA * (c * LA)) / bayesEvidence πA (c * LA) (c * LN) := by
          simp [bayesPosterior, bayesEvidence]
    _ = (c * (πA * LA)) / (c * bayesEvidence πA LA LN) := by
          rw [hnum, hdenEq]
    _ = (πA * LA) / bayesEvidence πA LA LN := hcancel
    _ = bayesPosterior πA LA LN := by
          simp [bayesPosterior, bayesEvidence]

end QPS
