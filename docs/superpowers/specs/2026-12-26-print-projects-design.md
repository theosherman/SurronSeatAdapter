# Four-plate split adapter and full-body print projects

The GitHub release ZIP should contain two editable projects. A Bambu Studio
user can print the split assembly with one material per plate. An OrcaSlicer
user can print the full body on an Elegoo Neptune 4 Max. Both need support
along the entire underside of the dovetail at the current print angle.

## Approaches

The selected approach uses a reusable Bambu Studio template. The existing
Python release packager fills it with the current meshes, placements and
support paint. Keeping the settings in a template makes them reviewable
without installing a slicer in GitHub Actions. Running Bambu Studio in CI
would also test slicing on each build, at the cost of maintaining that
installation. Extending the existing preset-free writer alone would leave
the user to set up the split project's printer and materials.

## Split project

Replace both half projects with `3mf/adapter-body-split.3mf`. Target the
Bambu Lab P3C, 0.4 mm nozzle and 256 mm square bed. The proposed baseline
is 0.20 mm Standard. Use object settings for material, walls and infill.

| Plate | Objects | Filament | Walls | Gyroid | Uniform scale |
| --- | --- | --- | ---: | ---: | ---: |
| 1 · Front | Front half | PLA | 4 | 20% | 100% |
| 2 · Rear | Rear half | PLA | 3 | 10% | 100% |
| 3 · Butterflies | One top key | PLA | 4 | 25% | 99% |
| 3 · Butterflies | Two instances of the same cavity key | PLA | 4 | 25% | 99.5% each |
| 4 · Latch | Latch alone | TPU | 4 | 25% | 100% |

Keep the halves in their existing print orientations. Lay all three keys
flat with space between them. Apply scale once through editable instance
transforms. Place the latch on a stable planar face at Z = 0. Its STL is
in assembly coordinates, so the builder should choose the orientation
that minimizes TPU supports and keeps the mating slot clear.

Use a clean, versioned template under `reference/slicer/` with Bambu Studio
project settings and plate assignments. Derive it from the published P3C
presets or a clean project saved in Bambu Studio. Keep one source of
settings and exclude stale geometry, slice data and personal printer IDs.
Leave the historical Neptune project untouched.

Specify only the filament types PLA and TPU. Use two logical material slots
and assign the objects on each plate to the corresponding slot. Use the
part material for any supports and interfaces. There should be no in-print
filament or hotend change. Leave spool mapping to the operator.

Neither project should require a vendor, product, named filament preset
(including Generic), TPU hardness, AMS slot or custom filament profile.
Leave temperatures, flow and filament-specific speeds to the local
profiles. A slicer may display its own defaults or ask users to map
materials. Never substitute PLA for TPU if a profile is unavailable.

## Full body and support

Keep `3mf/adapter-body.3mf` as one plate for the 420 mm bed. Preserve the
existing OrcaSlicer workflow with the user's Neptune 4 Max printer, filament
and process settings. The split settings apply only to the split project.

Use the same support selection for the rear half and full body. Cover all
exposed bed-facing dovetail surfaces from the root through the rear tip,
including transitions between stretches. Select from the current mesh in
CAD coordinates using the print direction. Allow supports to start on the
body. Retain automatic Tree Hybrid, the 10 mm outer brim, 6 mm tree brim
and existing non-rail paint on the adapter parts. Keep these settings off
the keys and latch. Leave CAD, joint clearances, STLs and STEP files unchanged.

## Verification and publication

On each release build, reopen the two packaged projects and check plate
membership, material types and assignments, absence of filament preset
dependencies and tuning overrides, wall counts, infill, scales, bed contact,
bed bounds, part brim allowance and object separation. Check paint against
the exposed rail along its length on both meshes. A missing middle section
or end must fail even if the total painted area is large.

Before calling the profiles print-ready, open and slice all four plates in
Bambu Studio and the full body in OrcaSlicer. Check the material used on
each plate with locally selected profiles, support and brim fit, latch
orientation and actual support contact along the dovetail. Record any
checks still pending. Paint alone cannot establish sliced coverage.
Confirm connector and latch fit by printing.

Keep publishing the ZIP through the existing workflow on main. Document
the two projects and the material change before plate 4 in the README.
Include the [P3C TPU feed guidance](https://wiki.bambulab.com/en/p3c/manual/tpu-printing-guide)
as a printer-specific tip. MakerWorld publication remains manual.
No supported public upload API was identified. Use a
Bambu Studio saved profile with [photos of the printed parts](https://wiki.bambulab.com/en/makerworld/tutorials/print-profile-upload).
Rely on [MakerWorld cloud slicing](https://wiki.bambulab.com/en/makerworld/tutorials/how-to-upload-models)
to establish additional printer compatibility.
