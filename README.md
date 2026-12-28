# Surron Seat Adapter

## [🧊 Open the interactive 3D preview](https://theosherman.github.io/SurronSeatAdapter/)

An editable Build123d adapter for fitting a Luna Surron seat to a Sherman P.
The project builds an unsplit master, a two-piece printing variant with
butterfly keys, and a separate latch.

## Download

Get `SurronSeatAdapter.zip` from the [latest CAD release](https://github.com/theosherman/SurronSeatAdapter/releases/latest).
The ZIP contains six printable STLs at its root, matching STEP solids under
`step/`, and three PNG views per part under `previews/`. Previous builds are
available in the [release history](https://github.com/theosherman/SurronSeatAdapter/releases).

## 3MFs with painted supports

Choose one of the two adapter projects under `3mf/` in the release ZIP.
The latch is also available separately for full-body prints.

### Split adapter in Bambu Studio

Open `adapter-body-split.3mf` as a project to keep all four plates. It targets
a P3C with a 0.4 mm nozzle, 0.20 mm layers and a 256 mm square bed. Select
your printer and map the two material slots to your own PLA and TPU profiles
before slicing. Check both slots, especially the TPU slot after a printer
change. The project leaves filament presets and temperatures to you.

| Plate | Parts | Material | Walls | Gyroid infill |
| --- | --- | --- | ---: | ---: |
| 1 | Front half | PLA | 4 | 20% |
| 2 | Rear half | PLA | 3 | 10% |
| 3 | One top key at 99% and two cavity keys at 99.5% each | PLA | 4 | 20% |
| 4 | Latch on its side with automatic supports | TPU | 4 | 20% |

Print plates 1–3 with PLA, then load TPU for plate 4. Each plate uses
one material, including supports. For 95A TPU on a P3C, see the
[TPU bypass feed guide](https://wiki.bambulab.com/en/p3c/manual/tpu-printing-guide).
The connector scales are already applied in this project. The standalone
STLs and STEP files retain nominal dimensions.

### Full adapter in OrcaSlicer

Open `adapter-body.3mf` with your Neptune 4 Max or equivalent 420 mm bed
and local process and filament profiles. It contains only the full body.
Print `latch.3mf` separately in TPU. It uses the same 20% gyroid infill,
side orientation and painted dovetail entrance as plate 4 of the split project.

### Check the sliced preview

The adapter parts request automatic Tree Hybrid supports, a 10 mm outer
brim and a 6 mm tree brim. Check bed clearance, especially on the split
front. Support paint covers the high screen wall, shoulder, screw-hole
crowns, cavity key lips, rear side and notch lips, and AirTag opening
where present. On the rear half
and full body, keep supports allowed to start on the model. Check the
underside of the dovetail from root to tip, including the screw opening.

GitHub Actions publishes the ZIP on updates to main. For MakerWorld,
test-print all four plates, photograph the results, then save the tested
project in Bambu Studio and upload the print profile manually.

## Two-piece printing variant

Use the split front and rear STLs with one top butterfly key, two copies of the
cavity key, and the separate latch. Dry-fit the two long rear shoulder teeth
into the front grooves before gluing. The grooves allow 0.10 mm clearance
at each tooth face. Push the halves together until the flat faces touch.
The keys have 1 mm fillets on every edge and match the recess sidewalls
with zero nominal CAD clearance. The full
adapter STL is the one-piece alternative. In the release ZIP, the three
adapter STLs sit on the right-hand print face at Z=0, with each rotated to
minimize the square bed size it needs. The full adapter targets a 420 mm bed.
Each split half fits individually on a 256 mm bed. Check brim and support
clearance in your slicer. The
[historical slicer project](reference/slicer/adapter-body.3mf) preserves an
earlier model and its settings.

The current design lowers the seat 20 mm relative to the printed 8 mm revision.
Physical clip fit and printed strength still need verification.

## Run

Install the locked dependencies with Python 3.14:

```bash
python3.14 -m pip install --user -r requirements.lock.txt
./build.sh --preview
```

Open `exports/preview.html` in a WebGL 2 browser. Use `./build.sh` to include
both adapter variants in the viewer. GitHub Actions builds and publishes the
printable ZIP.
See the [build guide](BUILD-SEQUENCE.md) for all build and validation commands
and the [viewer guide](docs/CAD-VIEWERS.md) for controls and VS Code setup.

## CAD sources

- [CAD rebuild and source map](docs/CAD-REBUILD.md) for editable geometry, coordinate frames, and the portable Fusion baseline.
- [Wheel and seat preparation](docs/WHEEL-REFERENCE-PREPARATION.md) for rebuilding checked-in scan assets.
- [Accessory recipes](docs/ACCESSORY-PARTS.md) for the separate latch and reference-only saddlebag mount.
- [Design history](docs/DESIGN-HISTORY.md) for approved revisions, illustrations, and historical validation.
