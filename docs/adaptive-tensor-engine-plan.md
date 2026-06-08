# Adaptive Tensor Engine — Implementation Plan

> Working codename: **ATE** (Adaptive Tensor Engine). Placeholder — rename later.

This is a clean-sheet plan, **not grounded in Goya**. Goya is referenced in this
repo only as a cautionary tale: good silicon that died on software and on the
workload moving underneath it. ATE is designed FPGA-first and ASIC-bound.

---

## 0. Thesis (the one sentence everything serves)

> **Spend compute in proportion to the information content of the data — but bank
> the savings as throughput density at a fixed, fast clock, never as time.**

Two outputs fall out of that:

1. **The answer** — bit-identical to a conventional engine. Correctness is never traded.
2. **A free, live measurement of the model's effective complexity** — per token,
   per layer, per head. The chip measures the model *while running it*.

### The invariant that defines the machine (non-negotiable)

> Fixed clock. **Zero data-dependent stalls.** Latency deterministic and short.
> Adaptivity appears **only** as throughput density — never as a cycle you wait.
> **Floor = as fast as the best static design. Ceiling = multiples faster when the
> data allows.** Adaptivity is strictly dominant: it can never make the machine
> slower than a fixed-precision equivalent.

Any design decision that violates the invariant is rejected, full stop.

---

## 1. Core architectural claims (what we are betting on)

| # | Claim | Why it's the bet |
|---|-------|------------------|
| C1 | Real weight/activation bit-fields are low-entropy (heavy-tailed, many ineffectual bits). | The entire energy/throughput win depends on this being large on the *target* model. Phase 0 proves or kills it. |
| C2 | Saved precision can be repacked into more MACs per fixed cycle (packed-precision lanes). | Converts the saving into throughput at constant latency. |
| C3 | Dead/ineffectual work can be compacted *out of the stream ahead of the array*, keeping the array ~100% full. | Keeps utilization pinned — the thing every dead accelerator failed at. |
| C4 | The adaptation decision can live off the critical path (compile-time + shallow cycle-ahead detect). | The array stays dumb, fast, never reacts, never stalls. |
| C5 | The byproduct "effort map" is a usable distillation / difficulty / routing signal. | Turns the odd variable-rate behavior into the product moat. |

**If C1 is false on the target workload, the project stops at Phase 0.** Everything
else is engineering; C1 is physics we don't control.

---

## 2. Guiding principles

- **Kill-gates before spend.** Every phase ends in a quantitative go/no-go. Cheap
  experiments falsify expensive ones. We try to kill the idea early, on purpose.
- **FPGA proves the *curve*, not the speed.** The FPGA will be 10–100× slower than a
  GPU in absolute terms. Its only job is to produce one curve: **energy and
  utilization vs. operand entropy.** If that curve bends as predicted, tape out.
- **The compiler is the moat, not the PE.** The bit-serial / packed PE is published
  prior art (Toronto: Stripes, Bit-Pragmatic, Laconic; Bit-Fusion). The unbuilt,
  defensible part is the scheduler + compiler that hit high utilization under
  data-reactive compute. Staff and schedule accordingly.
- **Measurement is a first-class deliverable**, not telemetry. The effort-map path
  is specified, verified, and exposed from day one.

---

## 3. Phase 0 — Premise falsification (software only)

**Goal:** prove or kill C1 and C5 with zero hardware, for the cost of ~1 engineer-month.

**Work:**
1. Pick the target workload precisely (see open question Q1 below). Default
   assumption: **batch-1 transformer decode.**
2. Take a real quantized model (e.g. a 7–8B). Instrument a PyTorch/Triton reference to
   measure, per layer / head / token:
   - distribution of **effectual (nonzero, essential) bits** per operand,
   - achievable per-block precision under a fixed end-to-end accuracy budget,
   - correlation of the resulting "effort map" with token difficulty (entropy of
     output distribution, agreement with a larger model, etc.).
3. Build the **information-proportional cost model**: predicted MACs-equivalent and
   energy if cost tracked essential bits instead of declared width.

**Tools:** PyTorch, Triton/CUDA for reference, the HF Hub for models/datasets.

**Go/no-go gate G0:**
- Mean essential-bit count is materially below declared width (target: **≥2× headroom**
  averaged over the real workload), AND
- the effort map is **predictive** of token difficulty (non-trivial correlation).

If G0 fails → **stop**. We saved a tape-out. Document why and pivot.

**Duration:** ~4–6 weeks. **Cost:** ~1 FTE + GPU time.

---

## 4. Phase 1 — Numerics & algorithm co-design

**Goal:** lock the number system, the calibration flow, and the formal definition of
the effort map before any RTL exists.

**Work:**
1. Define the **packed format**: a fixed physical lane width (e.g. 16b) that decomposes
   into N sub-ops {16/8/4/2/1-bit}; block scaling (microscaling-style) for outliers.
2. **Calibration / PTQ + optional QAT** flow that emits, per tensor/block, the precision
   budget the hardware will honor. This is the static half of adaptivity.
3. The **outlier path**: how rare large-magnitude values fall back to full width without
   breaking the invariant (lane runs one wide op = baseline speed, never slower).
4. Formal spec of the **effort map**: what is measured, at what granularity, how it's
   encoded, what accuracy guarantee it carries.
5. Accuracy ledger: end-to-end task accuracy vs. the static baseline must be within an
   agreed epsilon across a benchmark suite.

**Gate G1:** accuracy within epsilon of baseline on the benchmark suite, with the
predicted entropy headroom from G0 preserved after real calibration.

**Duration:** ~8–12 weeks, overlaps Phase 2 start. **Owner:** numerics/ML lead.

---

## 5. Phase 2 — Microarchitecture specification

**Goal:** a written, reviewed spec sufficient to build a cycle-accurate model. No RTL yet.

**Blocks to specify:**
1. **PE (packed-precision MAC).** MSB-first or packed sub-word — chosen by Phase 0/1
   data. Must support the format from Phase 1 and emit per-op essential-bit count.
2. **Compaction front-end.** Cycle-ahead detector that squeezes ineffectual operands
   out and slides real work forward; feeds a dense stream to the array. This is where
   data-reactivity lives — *ahead* of the array, pipelined, never stalling it.
3. **Scheduler — macro-static / micro-predetermined.** Tile starts are compile-time
   deterministic (Groq-style, no global stalls). The data-dependent micro-decisions are
   resolved by the cycle-ahead front-end, not by the array reacting. **Spec the
   slack-budget pool** that keeps lanes filled. *This is the moat — give it the most
   review.*
4. **Memory hierarchy.** SRAM-resident operands; banking/NoC that sustains the dense
   stream with no stalls. For decode: **compute-near-KV** option — attention dot-products
   executed in/near the KV banks so the KV cache never travels to a PE.
5. **Measurement path.** How essential-bit counts aggregate into the effort map and
   exit the chip cheaply, without perturbing the datapath timing.

**Gate G2:** spec review passes; a back-of-envelope PPA model shows the throughput
density and energy advantage survives realistic control overhead (the academics' wall).

**Duration:** ~10–14 weeks. **Owners:** microarch + compiler leads jointly.

---

## 6. Phase 3 — Cycle-accurate simulator + compiler skeleton

**Goal:** validate the *systems* claim (C3/C4) in software, where iteration is cheap,
before committing to RTL.

**Work:**
1. Cycle-accurate model (Verilator-on-RTL later; first a fast architectural sim in
   C++/Python) of PE → tile → array → memory.
2. **Compiler skeleton:** lower a real network → tiles → static macro-schedule + the
   per-block precision budgets from Phase 1.
3. Run the Phase-0 model through it. Measure the make-or-break number:
   **sustained utilization under variable-length / variable-density compute.**
4. Reproduce the effort map in sim and confirm it matches the Phase-0 software oracle.

**Gate G3 (the critical gate):** sustained array utilization stays high (target: **≥80%**)
under real data, AND simulated energy/throughput vs. entropy bends as predicted, AND the
effort map is faithful. If utilization collapses here, we have found the academics' wall;
fix the scheduler or stop — **do not proceed to FPGA on hope.**

**Duration:** ~12–16 weeks. **Owners:** compiler + microarch.

---

## 7. Phase 4 — FPGA prototype (the proof)

**Goal:** demonstrate, in real silicon-adjacent hardware, the energy/utilization-vs-entropy
curve and the live effort map. Not to be fast — to be *true*.

**Incremental build:**
1. **Single PE** on a small board (e.g. Arty / ZCU102). Measure cycles + toggle-energy
   vs. operand entropy. Confirm cost tracks information and outlier path = baseline speed.
2. **One tile (e.g. 16×16 PEs) + compaction front-end + scheduler.** Measure sustained
   utilization under real activation streams. *This reproduces the G3 result in hardware.*
3. **Small array + memory subsystem** on a larger part (e.g. Alveo U55C, or Versal
   VCK5000 if we want hardened AI engines / NoC for the memory story). Run a real decode
   layer end-to-end. Emit the effort map to the host and show it predicts token difficulty.

**Tools:** SystemVerilog or Chisel for RTL; Verilator + cocotb for verification; Vivado/Vitis
(Xilinx) or Quartus (Intel) for synthesis/P&R; on-board power telemetry for energy.

**Gate G4:** measured curve matches sim within tolerance; utilization target met on real
data; effort map demonstrated end-to-end. **This is the gate that justifies ASIC spend.**

**Duration:** ~6–9 months. **Owners:** FPGA/RTL + verification.

---

## 8. Phase 5 — Software stack (runs in parallel from Phase 3)

The stack is the moat and the reason accelerators die. It is not an afterthought.

- **Compiler:** model → quantized/calibrated → tiled → static macro-schedule + precision
  budgets. Target an existing IR (MLIR/StableHLO) so we inherit front-ends instead of
  fighting PyTorch.
- **Runtime:** host driver, model load, effort-map readback API.
- **Effort-map consumers:** reference integrations for early-exit / speculative decode /
  routing / offline distillation — the things that turn the measurement into product value.
- **Conformance suite:** numerical equivalence vs. reference; accuracy ledger from Phase 1
  enforced in CI.

**Gate G5:** a real model compiles and runs through the stack on the FPGA with one
push-button flow, accuracy within epsilon, effort map consumable by at least one
downstream use (e.g. early-exit).

---

## 9. Phase 6 — ASIC realization

Only entered after G4. The array is ~20% of this effort; SRAM, NoC, PHY, DFT, and physical
design are the other 80%.

**Decisions:**
- **Node & strategy:** learning/risk-reduction shuttle (mature node, MPW, ~$100–300k) to
  de-risk the PE + measurement path first, *or* go straight for a performance part on an
  advanced node (masks alone $5–15M+). Recommend a **shuttle test-chip of the PE + scheduler
  + measurement path first**, then a full performance part.
- **Memory:** SRAM compiler selection; capacity sizing for the SRAM-resident / near-KV story.
- **Off-chip:** LPDDR/HBM PHY (buy IP, don't build), or all-SRAM if the latency-king,
  no-DRAM thesis holds for the target model size.
- **Physical design / DFT / packaging / bring-up** plan (this repo's existing bring-up
  discipline applies: boot, status, diagnostics, flash — reuse the playbook).

**Tools:** commercial EDA (Synopsys/Cadence) for a real part; OpenROAD + open PDK
(e.g. SkyWater) acceptable for the learning shuttle. Foundry PDK (TSMC/etc.) under NDA for
the performance part.

**Gate G6:** test-chip silicon reproduces the FPGA curve; PPA meets the target on the
chosen win-axis (latency / perf-per-watt / perf-per-$).

---

## 10. Cross-cutting

### Team (minimum credible)
- Numerics / ML quantization lead (Phase 0/1, owns C1/C5)
- Microarchitect (Phase 2/3/4)
- Compiler lead (Phase 3/5 — the moat)
- RTL + verification engineer(s) (Phase 4)
- FPGA engineer (Phase 4)
- Later: physical design, DFT, analog/PHY (Phase 6)

### Rough timeline (aggressive, serial-ish)
| Phase | Duration | Cumulative |
|-------|----------|-----------|
| 0 Falsification | 1–1.5 mo | ~1.5 mo |
| 1 Numerics | 2–3 mo | overlaps |
| 2 Microarch spec | 2.5–3.5 mo | ~5 mo |
| 3 Sim + compiler | 3–4 mo | ~8 mo |
| 4 FPGA | 6–9 mo | ~15–18 mo |
| 5 Software | parallel from P3 | ~15–18 mo |
| 6 ASIC test-chip | 9–15 mo after G4 | ~2.5–3 yr |

### Budget shape
- Phases 0–3: small team + compute, low capital.
- Phase 4: FPGA boards + tools + headcount.
- Phase 6: the cliff — shuttle ($100–300k) then performance masks ($5–15M+) plus EDA/IP.

---

## 11. Risk register & go/no-go gates

| Gate | Phase | Pass criterion | If fail |
|------|-------|----------------|---------|
| G0 | 0 | ≥2× essential-bit headroom on real model; effort map predictive | **Stop** |
| G1 | 1 | Accuracy within epsilon; headroom survives calibration | Revisit format |
| G2 | 2 | PPA model survives control overhead | Re-spec scheduler |
| G3 | 3 | ≥80% utilization under real data in sim | Fix scheduler or stop |
| G4 | 4 | FPGA curve matches sim; effort map demonstrated | Do **not** tape out |
| G5 | 5 | Push-button compile+run, accuracy held, map consumed | Block GA |
| G6 | 6 | Test-chip reproduces curve; PPA meets win-axis | Re-spin |

**Top risks:**
1. **C1 too weak on the real workload** → killed at G0 (cheap). Mitigation: pick the
   workload where headroom is largest.
2. **Utilization collapse under data-reactive compute** (the academics' wall) → caught at
   G3 in sim before hardware. Mitigation: the macro-static/micro-predetermined scheduler is
   the most-reviewed component.
3. **The workload moves under us** (transformer → something else over the ~3 yr ASIC lead).
   Mitigation: keep the datapath general enough for GEMM-class ops; bet the *specialization*
   on the format/scheduler, not on hardwiring one network topology.
4. **Software stack underinvestment** — the classic accelerator killer. Mitigation: compiler
   staffed from Phase 3, built on MLIR to inherit front-ends.

---

## 12. Moat / IP strategy

- The PE is prior art — **do not** anchor IP there.
- File around: the **macro-static/micro-predetermined scheduler + slack-budget pool**, the
  **compaction front-end**, and the **effort-map measurement-and-feedback loop** (serving
  the model produces the signal that compresses the next model).
- The deepest moat is the **measurement→distillation feedback loop**, which incumbents
  structurally can't close because they discard the measurement to keep throughput constant.

---

## 13. What we are explicitly NOT building

- Not a GPU. We concede big-batch training throughput.
- Not a general CUDA competitor. We win one axis (latency / perf-per-watt / perf-per-$ on
  batch-1 decode) and let the rest slide.
- Not hardwiring a single network topology (that's a different bet — see Risk 3).

---

## Open questions to resolve before Phase 0 kicks (let's discuss)

- **Q1.** Win-axis + workload lock: latency vs perf/watt vs perf/$, and decode-only vs
  general GEMM. Everything downstream depends on this.
- **Q2.** PE style: MSB-first bit-serial (anytime, finest granularity) vs packed sub-word /
  Bit-Fusion (coarser, simpler, easier utilization). Phase 0 data should decide.
- **Q3.** All-SRAM (latency king, capacity-limited) vs LPDDR/HBM-backed (bigger models).
- **Q4.** ASIC strategy: learning shuttle first vs straight to performance part.
