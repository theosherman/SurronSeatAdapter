# Long shoulder teeth implementation plan

> Use superpowers:executing-plans for this single change. Check off each step after verification.

**Goal** — Align the printed halves during glue-up with one long, slim tooth per shoulder.

**Architecture** — Split the child with a mirrored tooth profile derived from the shoulder edge. Reuse that profile with clearance for the front grooves. Keep the butterfly cuts independent.

**Tech stack** — Python 3.14, Build123d, unittest.

**Spec** — [Long shoulder teeth](../specs/2026-12-26-shoulder-teeth-design.md)

## Global constraints

Keep the master, wheel fit, keys and three recesses unchanged. Mirror at X = 0. Seat the flats at Y = 37 mm. Keep each half within the 256 mm bed.

## Review focus

Check mirrored placement, normal clearance on the tapered ends, flush contact,
interference after a 0.25 mm shift, and printable STEP/STL geometry.

### Task 1: Split child and groove clearance

**Files** — `split_adapter.py`, `tests/test_split_adapter.py`, `README.md`, `docs/CAD-REBUILD.md` and `AGENTS.md`.

**Interfaces** — Retain `build_split(master)` and `connector_tools(plane, rim_radius=0)`. Use `shoulder_tooth(edge, clearance)` to produce one solid for the tooth or its groove.

- [x] Test the finished halves against the spec in `tests/test_split_adapter.py`. Check two 2.50 mm teeth, 2.60 mm grooves, eight 0.10 mm gaps, seated contact, ±0.25 mm X/Z interference and the three original pockets.
- [x] Run `python3.14 -m unittest discover -s tests -p test_split_adapter.py` and confirm the flat split fails.
- [x] Form the tooth with two parallel sections using the approved dimensions. Offset each groove plane along its normal. Check partition volume before cutting clearance and connector recesses.
- [x] Document the split geometry and fit in the project guides.
- [x] Run `./build.sh --stl`, the split tests and `python3.14 -m unittest discover -s tests`. Expect valid solids and passing tests.
- [x] Run `node scripts/validate-mounting-ceilings.mjs` and `PYTHONPATH=. python3.14 .github/scripts/package_release.py`. Check both bed sizes and all six meshes. Run `./build.sh` for the full preview.
- [x] Commit the verified changes locally.
