"""Export the CAD meshes of the camera gantry for the Vision bench twin (2026-11-27).

Source: the station STEP export of the sorting cell (SortingStation/assets/station_equipment,
STL in mm, robot base frame, written by robotarm-6-axis/src/cad/tram_step_3_xuat_tram.py).
Kept: camera/lamp/sensor gantry, E18-D80NK pick sensor with nuts, ring lamp, webcam.
Dropped: vacuum pump and valve group (robot side).

Every mesh is decimated (E18 and webcam are 6-10 MB each) and moved into the conveyor frame
used by ``machine_vision.bench``:
    origin on the table, under the belt centre; X across the belt, Y along the belt
    (parcels flow towards +Y), Z up; millimetres.
The robot base -> conveyor offset is ``layout.conveyor.center`` / ``base_z`` of the station
config. Output: assets/station_twin/*.ply + manifest.json (binary PLY, not ignored by git).

    python scripts/build_station_twin.py E:/UDMT/SortingStation
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pyvista as pv
import yaml

PROJECT = Path(__file__).resolve().parents[1]
KEEP = {"Gia_camera_den_cam_bien", "Cam_bien", "Den_ring", "Webcam"}
TARGET_CELLS = {"Gia_camera_den_cam_bien": 6000, "Cam_bien": 4000, "Den_ring": 4000, "Webcam": 8000}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("station", type=Path, help="SortingStation folder")
    parser.add_argument("--out", type=Path, default=PROJECT / "assets" / "station_twin")
    args = parser.parse_args()
    source = args.station / "assets" / "station_equipment"
    layout = yaml.safe_load((args.station / "config" / "station.yaml").read_text(encoding="utf-8"))["layout"]
    cx, cy = (1000.0 * v for v in layout["conveyor"]["center"])
    cz = 1000.0 * float(layout["conveyor"]["base_z"])
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    parts = []
    for part in manifest["parts"]:
        group = part.get("group", "")
        path = source / part["file"]
        if group not in KEEP or not path.is_file():
            continue
        mesh = pv.read(str(path)).triangulate().clean()
        target = TARGET_CELLS[group]
        if mesh.n_cells > target:
            mesh = mesh.decimate_pro(1.0 - target / mesh.n_cells, preserve_topology=True)
        mesh = mesh.translate((-cx, -cy, -cz), inplace=False)
        name = Path(part["file"]).stem.replace(" ", "_") + ".ply"
        mesh.save(str(args.out / name), binary=True)
        parts.append({"file": name, "group": group, "source": part["file"]})
        print(f"{name:45s} {mesh.n_cells:6d} cells  bounds {[round(b) for b in mesh.bounds]}")
    (args.out / "manifest.json").write_text(json.dumps({
        "frame": "conveyor: origin on the table under the belt centre, X across, Y along (flow +Y), Z up, mm",
        "source": "SortingStation/assets/station_equipment (station STEP), robot base frame shifted by "
                  f"conveyor centre ({cx:.1f}, {cy:.1f}, {cz:.1f}) mm",
        "parts": parts,
    }, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
