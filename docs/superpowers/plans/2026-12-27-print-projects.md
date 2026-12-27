# Four-plate release implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a four-plate Bambu project and a full-body Orca project with complete dovetail support paint.

**Architecture:** Share the mesh and paint writer. Use a small Bambu template to define the split plates and material types. Check the projects during release packaging.

**Tech Stack:** Python 3.14, NumPy, Build123d, XML, JSON, ZIP.

**Spec:** [Print projects](../specs/2026-12-26-print-projects-design.md)

## Global Constraints

Preserve CAD, STL, STEP and existing adapter orientation and brim settings.
Use PLA and TPU types only. Keep slicer software out of CI.
Keep MakerWorld upload manual.

## Review Focus

- A missing end or gap on the rail must fail despite ample painted area.
- A second small key must keep its own position and exact scale.
- A plate offset must not put a half outside the bed.
- A TPU slot must survive without a named filament preset.
- The latch must rest on its bed after moving from assembly coordinates.

### Task 1: Cover the rail

**Files:** scripts/support_3mf.py and tests/test_support_3mf.py.
**Interfaces:** support_regions(triangles, part) returns Boolean masks. validate_dovetail(triangles, painted) rejects missing coverage.

- [ ] Add test_dovetail_coverage for changed normals and missing spans with `self.assertRaises(ValueError)`.
- [ ] Run `python3.14 -m unittest discover -s tests -p test_support_3mf.py` and observe failure.
- [ ] Select the exposed underside in placed coordinates and verify coverage before rotation.
- [ ] Repeat tests expecting OK and check both real meshes.
- [ ] Commit the support change.

### Task 2: Generate and verify the projects

**Files:** reference/slicer/split.json, scripts/support_3mf.py, scripts/validate_3mf.py, .github/scripts/package_release.py, tests/test_support_3mf.py, README.md.
**Interfaces:** write_split_3mf(meshes, paints) takes dictionaries keyed by part and returns bytes. validate_3mf(data, ...) reads the resulting ZIP and raises ValueError on mismatch.

- [ ] Add test_split_project with `self.assertEqual(counts, [1, 1, 3, 1])`, material types PLA and TPU, no preset dependency, 4/25%, 3/15%, 4/25%, 4/25% gyroid, and scales 0.99, 0.995, 0.995.
- [ ] Add placement checks for bed contact, bounds, independent instances and overlap. Run Task 1's test command expecting failure.
- [ ] Implement the template, shared serialization and validation. Transform the latch onto its side and keep keys flat. Package both projects after reading all six STLs.
- [ ] Run `python3.14 -m unittest discover -s tests` expecting OK and `./build.sh --stl` then `PYTHONPATH=. python3.14 .github/scripts/package_release.py` expecting the release ZIP.
- [ ] Check the projects in the available slicers, document usage and remaining physical checks. Commit the release changes.
