# Experiment Guide

1. Write a falsifiable hypothesis before creating the experiment.
2. Select one baseline, one or more variants, and immutable task revisions.
3. Change one coherent harness factor or declare a multifactor design.
4. Choose repeats and a recorded random seed. HarnessForge randomizes run order while preserving paired task snapshots.
5. Execute development experiments during tuning. Do not inspect or tune against holdout outcomes.
6. Download both JSON raw evidence and the Markdown summary. Review every failed run and infrastructure exclusion.
7. Record `keep`, `revert`, `refine`, or `inconclusive`; do not accept improvements that degrade required regression or policy gates.

Success rates are descriptive for tiny samples. Add uncertainty intervals only when sample sizes justify them. A mechanical test failure cannot be overridden by an optional qualitative judge.
