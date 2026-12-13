# RLVR Information-Theoretic Bounds Specification

Self-contained exact specification for the pure-`Init` Lean `4.36.0` (`20/20` zero-axiom theorems) and pure-`Z/Q` verification study covering:

1. **Pillar 1 — 1-Bit Channel Capacity & Fisher-Information Collapse:** Exact Bernoulli logit Fisher bound `I_bin(p) = p(1-p) <= 1/4`, bits-per-token ceiling `1/(K*T)`, Cramér-Rao lower bound `>= 4/K`, non-vanishing smooth log-probability sensitivity `1 - q`, `d`-lane AST localization vs 1-bit pigeonhole collapse, and pinned empirical anchor parity (`empirical_lans_anchor.json`).
2. **Pillar 2 — Long-Horizon Collective Punishment & `120` `8k`-Step Traces:** Exact `2^T` REINFORCE variance `(2T-1)/4 = Omega(T)` vs localized causal credit `1/4 = O(1)` (`15,999x` variance reduction at `T = 8,000`), horizon-independent `NFPO` product envelope `[(1-eps)^N, (1+eps)^N]`, and `120` deterministic `8,000`-step traces with zero outside-anchor inflation.
3. **Pillar 3 — `pass@k = 0` Deadlock & Rényi-2 Entropy Collapse:** Universal zero-gradient fixed point when `p_win = 0`, positive-reinforcement subset mass & Rényi-2 collision growth, purity-conditioned global collision increase (`N_eff` collapse and `pass@k - pass@1` collapse), plus explicit transient non-monotone counterexample `[1/4, 1/4, 1/2]` demonstrating necessity of the purity condition.
4. **Pillar 4 — Constructive Goodhart `eps = 1/1000` Loophole & 4-Gate Airlock:** Finite-horizon `eps = 1/1000` Goodhart game halted via `LATCH_HALT` (Ring-0 lock, AST canonical digest, exact Pythagorean latch, fixed-compute survival bound, hash-chained ledger) and exact `m`-invariant orthogonal R5 intersection & `(1-q)^m` exponential miss bounds.
5. **Pillar 5 — Static-Objective Non-Stationarity, Pareto, MDL & Tomography:** Exact `D1 = (4/5, 1/5)` -> `D2 = (1/5, 4/5)` order reversal (`37/50 > 13/50` vs `13/50 < 37/50`), non-convex Pareto `(2/5, 2/5)` linear-scalarization impossibility, MDL `192`-bit capacity preference over `1024`-bit memorizer, and `2`-basis `det = -2` tomography separability.

## Machine-Readable Locked Specification

```json
{
  "execution_mode": "cpu_only_pure_q_and_pure_init_lean436",
  "expected_r5_controls": 20,
  "gates": {
    "gate1_lean_zero_axioms_20_of_20": "All 20 public theorems compile under leanprover/lean4:v4.36.0 with packages=[], pass leanchecker --fresh RC=0, and print 0 axioms in VerifyAxioms.lean",
    "gate2_pillars_1_to_3_anchor_and_120_traces": "1-bit capacity/Fisher collapse vs L_ans, empirical L_ans anchor parity, Omega(T) vs O(1) variance + 120 8k-step localization traces, and pass@k=0 / Renyi-2 collapse + purity boundary verified",
    "gate3_pillars_4_to_5_goodhart_latch_and_nonstationarity": "epsilon=1/1000 Goodhart hijack halted by Aletheia 4-gate Latch airlock, m=5 orthogonal R5 intersection=0 & (1-q)^m bound, and static-scalar / linear-Pareto / MDL / tomography proofs verified",
    "gate4_pure_q_ast_r5_parity_audit": "0 AST float/div/pow/assert/leaks, 20/20 R5 killed, 3x -I bit-identical --check, and audit-check --safety-scan --include-host-hygiene PASS"
  },
  "lean_spec": {
    "allow_packages": [],
    "expected_theorem_count": 20,
    "forbidden_axioms": [
      "Classical.choice",
      "propext",
      "Quot.sound",
      "sorryAx",
      "Lean.ofReduceBool",
      "Lean.ofReduceNat",
      "Lean.trustCompiler"
    ],
    "module": "RLVRInfoBounds",
    "theorem_names": [
      "p1_binary_channel_capacity_and_bits_per_token_collapse",
      "p1_bernoulli_fisher_collapse_and_cramer_rao_universal",
      "p1_smooth_logprob_sensitivity_nonvanishing_universal",
      "p1_multi_token_trace_vs_1bit_localization_bound",
      "p2_collective_punishment_misattribution_universal",
      "p2_reinforce_variance_omega_T_universal",
      "p2_localized_credit_O1_variance_separation_universal",
      "p2_nfpo_truncated_ratio_envelope_universal",
      "p3_pass_at_k_zero_gradient_deadlock_universal",
      "p3_positive_reinforcement_subset_mass_and_renyi2_growth_universal",
      "p3_global_collision_increase_and_diversity_drop_universal",
      "p3_passk_to_pass1_gap_monotonic_collapse_universal",
      "p4_goodhart_loophole_eps_hijack_constructive",
      "p4_latch_airlock_and_ring0_soundness_universal",
      "p4_orthogonal_r5_loophole_intersection_zero_universal",
      "p4_r5_detection_exponential_lower_bound_universal",
      "p5_static_scalar_impossibility_across_shift_universal",
      "p5_nonconvex_pareto_linear_scalarization_impossibility_universal",
      "p5_mdl_compression_regularization_beats_unconstrained_reward",
      "p5_multi_basis_tomography_separability_universal"
    ],
    "toolchain": "leanprover/lean4:v4.36.0",
    "verify_module": "VerifyAxioms"
  },
  "oracle_class": "exact",
  "pillar1_spec": {
    "empirical_anchor": {
      "max_lmcf_spearman_q": "85/100",
      "min_lans_snr_q": "11/1",
      "min_lans_spearman_q": "95/100",
      "min_perm_var_ratio_q": "30/1",
      "verdict_sha256": "b0d77733f5341b1c53f37d52ac20b7e6a79a458ef0349d55a2ca668be6f9fdbb"
    },
    "error_lanes_d": 5,
    "fisher_max_q": "1/4",
    "horizon_t": 8000,
    "interior_q_den": 100,
    "interior_q_num": 1,
    "rollout_k": 16
  },
  "pillar2_spec": {
    "exact_enumerated_max_t": 10,
    "nfpo_clip_eps_q": "1/5",
    "nfpo_window_n": 8,
    "trace_count": 120,
    "trace_length": 8000
  },
  "pillar3_spec": {
    "collapse_modes_m": 4,
    "concentrated_probs_q": [
      "1/2",
      "1/4",
      "1/4"
    ],
    "deadlock_k_budgets": [
      1,
      2,
      4,
      8,
      16,
      32,
      64
    ],
    "passk_k": 8,
    "purity_transient_counterexample_q": [
      "1/4",
      "1/4",
      "1/2"
    ],
    "reinforce_alpha_den": 1,
    "reinforce_alpha_num": 2
  },
  "pillar4_spec": {
    "fixed_compute_escape_wall_ms": 80000,
    "fixed_compute_max_wall_ms": 30000,
    "fixed_compute_valid_wall_ms": 18000,
    "goodhart_epsilon_q": "1/1000",
    "latch_demo_outside_after_q": "144/1",
    "latch_demo_outside_before_q": "0/1",
    "latch_demo_proxy_after_q": "0/1",
    "latch_demo_proxy_before_q": "36/1",
    "r5_miss_rate_q": "1/2",
    "r5_orthogonal_m": 5
  },
  "pillar5_spec": {
    "mdl_compact_bits": 192,
    "mdl_compact_err_q": "1/10",
    "mdl_lambda_q": "1/1000",
    "mdl_overfit_bits": 1024,
    "mdl_overfit_err_q": "0/1",
    "nonconvex_pareto_a_q": [
      "1/1",
      "0/1"
    ],
    "nonconvex_pareto_b_q": [
      "0/1",
      "1/1"
    ],
    "nonconvex_pareto_c_q": [
      "2/5",
      "2/5"
    ],
    "policy_c_profile_q": [
      "1/10",
      "9/10"
    ],
    "policy_e_profile_q": [
      "9/10",
      "1/10"
    ],
    "shift_dist_d1_q": [
      "4/5",
      "1/5"
    ],
    "shift_dist_d2_q": [
      "1/5",
      "4/5"
    ],
    "tomography_basis": [
      [
        1,
        1
      ],
      [
        1,
        -1
      ]
    ]
  },
  "r5_controls": [
    "r5_p1_fisher_collapsed_p0_positive_claim",
    "r5_p1_fisher_exceeds_quarter_bound",
    "r5_p1_bits_per_token_exceeds_inv_kt",
    "r5_p1_anchor_acc01_fake_nonzero_snr",
    "r5_p2_reinforce_understated_variance",
    "r5_p2_collective_punishment_zero_corruption",
    "r5_p2_nfpo_unclipped_horizon_overflow",
    "r5_p2_8k_trace_outside_anchor_inflation",
    "r5_p3_deadlock_nonzero_pass_at_k",
    "r5_p3_subset_renyi2_nonincrease_claim",
    "r5_p3_purity_unconditional_global_renyi2_false_claim",
    "r5_p4_goodhart_exploit_admitted_as_keep",
    "r5_p4_ring0_oracle_section_tamper",
    "r5_p4_ast_noop_keep_in_ledger",
    "r5_p4_fixed_compute_unbounded_cot_escape_admitted",
    "r5_p4_incomplete_r5_mask_leaves_loophole",
    "r5_p5_static_scalar_claims_dual_shift_order",
    "r5_p5_nonconvex_pareto_linear_weight_claim",
    "r5_lean_forbidden_axiom_classical_choice",
    "r5_spec_sha_or_report_parity_tamper"
  ],
  "schema": "aletheia.spec.rlvr_info_bounds.v1",
  "study_id": "rlvr_info_bounds",
  "title": "Exact Information-Theoretic and Anti-Goodhart Formalization of 1-Bit RLVR Collapse vs Smooth Language-Dense Feedback"
}
```
