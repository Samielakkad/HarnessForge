# Benchmark Catalog

The version 1 public catalog pins 10 development tasks and 3 disjoint holdout tasks from SWE-bench Lite revision `6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2`. Each entry records an exact upstream repository commit and executable required-test identifiers. Repository and issue text remains untrusted input.

The three harness configurations isolate planning and required verification as coherent factors. Provider and model labels are intentionally unresolved until an operator supplies one model for every paired run.

These public suites are prepared but have not been executed in this checkout. Docker is unavailable, no paid provider was authorized, and the current coordinator only executes the deterministic local fixture. No baseline/variant performance claim is made. The holdout file is sealed for the first execution and must not be used for tuning.
