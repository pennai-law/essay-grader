"""Rubric-locked, dual-grader essay grading pipeline. AI output is a suggestion; humans finalize."""

__version__ = "0.2.0"
# The engine's API for callers. 1: the original grade/estimate_cost/run_pipeline. 2: graded examples ("anchors",
# essay_grader.anchors): an optional `anchors=` keyword on Grader.grade, estimate_cost and run_pipeline; nothing else changed, and a
# call without anchors is byte for byte what API 1 sent.
API_VERSION = 2
