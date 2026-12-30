import Synthesis

/- Kernel dependency audit. Each `#print axioms` command lists the axioms
   used by a named theorem. Extra axioms, `sorryAx`, or `Lean.ofReduceBool`
   from `native_decide` would fail the audit script. -/

#print axioms QPS.q_mem_unit
#print axioms QPS.q_mono_P
#print axioms QPS.q_mono_G
#print axioms QPS.q_mono_R
#print axioms QPS.q_antitone_D
#print axioms QPS.q_zero_of_full_fidelity
#print axioms QPS.bayesEvidence_pos
#print axioms QPS.growthDenom_pos
#print axioms QPS.fidelityDenom_pos
#print axioms QPS.bayesPosterior_mem_unit
#print axioms QPS.singularityGrowth_mem_unit
#print axioms QPS.constraintFidelity_mem_unit
#print axioms QPS.bayesPosterior_scale_invariant
