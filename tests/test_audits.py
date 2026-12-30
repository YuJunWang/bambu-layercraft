"""Zero-dependency unit tests for LayerCraft manifests, audit scripts, coupons, and fuzzy painter."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "layercraft" / "scripts"
PROFILES_DIR = PLUGIN_ROOT / "skills" / "layercraft" / "profiles"
SRC_DIR = PLUGIN_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import generate_test_coupon as gen_coupon  # noqa: E402
from layercraft_mcp.fuzzy_painter import paint_3mf_fuzzy_zone  # noqa: E402


def write_box_stl(path: Path, dx: float, dy: float, dz: float) -> None:
    """Write a closed outward-wound binary STL box [0..dx, 0..dy, 0..dz]."""
    verts = [
        (0.0, 0.0, 0.0),
        (dx, 0.0, 0.0),
        (dx, dy, 0.0),
        (0.0, dy, 0.0),
        (0.0, 0.0, dz),
        (dx, 0.0, dz),
        (dx, dy, dz),
        (0.0, dy, dz),
    ]
    tris = [
        (0, 3, 2), (0, 2, 1),  # bottom (-z)
        (4, 5, 6), (4, 6, 7),  # top (+z)
        (0, 1, 5), (0, 5, 4),  # front (-y)
        (2, 3, 7), (2, 7, 6),  # back (+y)
        (0, 4, 7), (0, 7, 3),  # left (-x)
        (1, 2, 6), (1, 6, 5),  # right (+x)
    ]
    header = b"layercraft test box".ljust(80, b"\x00")
    chunks = [header, struct.pack("<I", len(tris))]
    for a, b, c in tris:
        chunks.append(struct.pack("<3f", 0.0, 0.0, 0.0))
        for idx in (a, b, c):
            chunks.append(struct.pack("<3f", *verts[idx]))
        chunks.append(struct.pack("<H", 0))
    path.write_bytes(b"".join(chunks))


class TestLayerCraft(unittest.TestCase):
    def test_manifests_valid(self) -> None:
        plugin_json = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin_json["name"], "layercraft")
        self.assertEqual(plugin_json["version"], "0.3.0")
        self.assertNotIn("disabled", plugin_json)
        self.assertTrue((PLUGIN_ROOT / plugin_json["logo"]).is_file())

        mcp_json = json.loads((PLUGIN_ROOT / "mcp_config.json").read_text(encoding="utf-8"))
        servers = mcp_json["mcpServers"]
        self.assertIn("layercraft-core", servers)
        self.assertIn("layercraft-studio", servers)
        raw_mcp = (PLUGIN_ROOT / "mcp_config.json").read_text(encoding="utf-8")
        self.assertNotIn("C:\\Users\\", raw_mcp)
        self.assertNotIn("BAMBU_TOKEN", raw_mcp)

        printers = json.loads((PROFILES_DIR / "printers.json").read_text(encoding="utf-8"))
        self.assertEqual(printers["default_printer"], "h2d")
        self.assertEqual(printers["printers"]["h2d"]["bed_center_xy_mm"], [175, 160])

    def test_audit_stl_pass_and_fail(self) -> None:
        script = SCRIPTS_DIR / "audit_stl.py"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            good_stl = tmp_dir / "good_box.stl"
            big_stl = tmp_dir / "oversized_box.stl"
            write_box_stl(good_stl, 20.0, 20.0, 20.0)
            write_box_stl(big_stl, 400.0, 20.0, 20.0)

            res_ok = subprocess.run(
                [sys.executable, str(script), "--printer", "h2d", "--json", str(good_stl)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, msg=res_ok.stderr or res_ok.stdout)
            payload_ok = json.loads(res_ok.stdout)[0]
            self.assertIn(payload_ok["status"], ("PASS", "WARN"))
            self.assertEqual(payload_ok["dimensions_mm"], [20.0, 20.0, 20.0])
            self.assertEqual(payload_ok["z_min_mm"], 0.0)
            self.assertEqual(payload_ok["bed_contact_area_mm2"], 400.0)
            if payload_ok["backend"] == "trimesh":
                self.assertEqual(payload_ok["status"], "PASS")
                self.assertTrue(payload_ok["watertight"])
                self.assertTrue(payload_ok["is_volume"])
                self.assertEqual(payload_ok["components"], 1)

            res_fail = subprocess.run(
                [sys.executable, str(script), "--printer", "h2d", "--json", str(big_stl)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_fail.returncode, 1)
            payload_fail = json.loads(res_fail.stdout)[0]
            self.assertEqual(payload_fail["status"], "FAIL")

    def test_generate_test_coupons_watertight(self) -> None:
        audit_script = SCRIPTS_DIR / "audit_stl.py"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for mode in ("clearance", "texture", "wall-overhang"):
                stl_p = tmp_dir / f"{mode}.stl"
                man_p = tmp_dir / f"{mode}.json"
                gen_res = gen_coupon.generate_coupon(mode=mode, out_path=stl_p, manifest_path=man_p)
                self.assertTrue(stl_p.is_file())
                self.assertTrue(man_p.is_file())
                self.assertEqual(gen_res["z_min_mm"], 0.0)
                manifest_loaded = json.loads(man_p.read_text(encoding="utf-8"))
                self.assertEqual(manifest_loaded["mode"], mode)

                res = subprocess.run(
                    [sys.executable, str(audit_script), "--printer", "h2d", "--json", str(stl_p)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, msg=f"{mode}: {res.stderr or res.stdout}")
                payload = json.loads(res.stdout)[0]
                self.assertEqual(payload["z_min_mm"], 0.0)
                self.assertGreater(payload["bed_contact_area_mm2"], 100.0)
                if payload["backend"] == "trimesh":
                    self.assertTrue(payload["watertight"], msg=f"{mode} not watertight")
                    self.assertTrue(payload["is_volume"], msg=f"{mode} failed is_volume")

    def test_audit_3mf_metadata_and_warnings(self) -> None:
        script = SCRIPTS_DIR / "audit_3mf.py"
        model_xml = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
  <resources>
    <object id="1" name="TestBox" type="model">
      <mesh>
        <vertices>
          <vertex x="0" y="0" z="0"/>
          <vertex x="20" y="0" z="0"/>
          <vertex x="20" y="20" z="0"/>
          <vertex x="0" y="20" z="0"/>
          <vertex x="0" y="0" z="20"/>
          <vertex x="20" y="0" z="20"/>
          <vertex x="20" y="20" z="20"/>
          <vertex x="0" y="20" z="20"/>
        </vertices>
        <triangles>
          <triangle v1="0" v2="3" v3="2"/>
          <triangle v1="0" v2="2" v3="1"/>
          <triangle v1="4" v2="5" v3="6"/>
          <triangle v1="4" v2="6" v3="7"/>
        </triangles>
      </mesh>
    </object>
  </resources>
  <build>
    <item objectid="1"/>
  </build>
</model>
"""
        project_settings = json.dumps(
            {
                "printer_model": "Bambu Lab H2D",
                "fuzzy_skin": "contour",
                "filament_type": ["PLA", "PETG"],
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            sample_3mf = Path(tmp) / "sample.3mf"
            with zipfile.ZipFile(sample_3mf, "w") as zf:
                zf.writestr("3D/3dmodel.model", model_xml)
                zf.writestr("Metadata/project_settings.config", project_settings)

            res = subprocess.run(
                [sys.executable, str(script), "--printer", "h2d", "--json", str(sample_3mf)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
            payload = json.loads(res.stdout)[0]
            self.assertEqual(payload["status"], "WARN")
            self.assertEqual(payload["objects"][0]["dimensions_mm"], [20.0, 20.0, 20.0])
            joined_warns = "\n".join(payload["warnings"])
            self.assertIn("Metadata/plate_*.gcode", joined_warns)
            self.assertIn("fuzzy_skin", joined_warns)
            self.assertIn("Mixed PLA and PETG", joined_warns)

    def test_audit_3mf_excludes_modifier_and_counts_fuzzy(self) -> None:
        script = SCRIPTS_DIR / "audit_3mf.py"
        root_xml = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter"
  xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
  xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06">
  <resources>
    <object id="2" type="model">
      <components>
        <component p:path="/3D/Objects/object_1.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>
        <component p:path="/3D/Objects/object_1.model" objectid="7" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>
      </components>
    </object>
  </resources>
  <build>
    <item objectid="2"/>
  </build>
</model>
"""
        obj_xml = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
  <resources>
    <object id="1" type="model">
      <mesh>
        <vertices>
          <vertex x="0" y="0" z="0"/>
          <vertex x="20" y="0" z="0"/>
          <vertex x="20" y="20" z="0"/>
          <vertex x="0" y="20" z="0"/>
          <vertex x="0" y="0" z="10"/>
          <vertex x="20" y="0" z="10"/>
        </vertices>
        <triangles>
          <triangle v1="0" v2="1" v3="2" paint_fuzzy_skin="4"/>
          <triangle v1="0" v2="2" v3="3" paint_fuzzy_skin="4"/>
          <triangle v1="0" v2="4" v3="5"/>
        </triangles>
      </mesh>
    </object>
    <object id="7" type="model">
      <mesh>
        <vertices>
          <vertex x="-2.5" y="-2.5" z="-1"/>
          <vertex x="22.5" y="22.5" z="11"/>
        </vertices>
        <triangles/>
      </mesh>
    </object>
  </resources>
  <build/>
</model>
"""
        model_settings = """<?xml version="1.0" encoding="UTF-8"?>
<config>
  <object id="2">
    <metadata key="name" value="PartWithModifier"/>
    <metadata key="fuzzy_skin_point_distance" value="0.3"/>
    <metadata key="fuzzy_skin_thickness" value="0.12"/>
    <part id="1" subtype="normal_part">
      <metadata key="name" value="Main"/>
    </part>
    <part id="7" subtype="modifier_part">
      <metadata key="name" value="TopSlab"/>
    </part>
  </object>
  <plate>
    <metadata key="plater_id" value="1"/>
  </plate>
</config>
"""
        with tempfile.TemporaryDirectory() as tmp:
            sample_3mf = Path(tmp) / "mod_fuzzy.3mf"
            with zipfile.ZipFile(sample_3mf, "w") as zf:
                zf.writestr("3D/3dmodel.model", root_xml)
                zf.writestr("3D/Objects/object_1.model", obj_xml)
                zf.writestr("Metadata/model_settings.config", model_settings)

            res = subprocess.run(
                [sys.executable, str(script), "--printer", "h2d", "--json", str(sample_3mf)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
            payload = json.loads(res.stdout)[0]
            obj = payload["objects"][0]
            self.assertEqual(obj["name"], "PartWithModifier")
            self.assertEqual(obj["dimensions_mm"], [20.0, 20.0, 10.0])
            self.assertEqual(obj["modifier_parts"], 1)
            self.assertEqual(obj["painted_fuzzy_triangles"], 2)
            self.assertEqual(obj["fuzzy_skin_overrides"]["fuzzy_skin_thickness"], "0.12")

    def test_paint_3mf_fuzzy_zone(self) -> None:
        audit_script = SCRIPTS_DIR / "audit_3mf.py"
        root_xml = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter"
  xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
  xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06">
  <resources>
    <object id="2" type="model">
      <components>
        <component p:path="/3D/Objects/object_1.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>
      </components>
    </object>
  </resources>
  <build><item objectid="2"/></build>
</model>
"""
        # 20x20x10 outward box (8 vertical side tris, 4 horizontal top/bot tris)
        obj_xml = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
  <resources>
    <object id="1" type="model">
      <mesh>
        <vertices>
          <vertex x="0" y="0" z="0"/>
          <vertex x="20" y="0" z="0"/>
          <vertex x="20" y="20" z="0"/>
          <vertex x="0" y="20" z="0"/>
          <vertex x="0" y="0" z="10"/>
          <vertex x="20" y="0" z="10"/>
          <vertex x="20" y="20" z="10"/>
          <vertex x="0" y="20" z="10"/>
        </vertices>
        <triangles>
          <triangle v1="0" v2="3" v3="2"/>
          <triangle v1="0" v2="2" v3="1"/>
          <triangle v1="4" v2="5" v3="6"/>
          <triangle v1="4" v2="6" v3="7"/>
          <triangle v1="0" v2="1" v3="5"/>
          <triangle v1="0" v2="5" v3="4"/>
          <triangle v1="2" v2="3" v3="7"/>
          <triangle v1="2" v2="7" v3="6"/>
          <triangle v1="0" v2="4" v3="7"/>
          <triangle v1="0" v2="7" v3="3"/>
          <triangle v1="1" v2="2" v3="6"/>
          <triangle v1="1" v2="6" v3="5"/>
        </triangles>
      </mesh>
    </object>
  </resources>
  <build/>
</model>
"""
        model_settings = """<?xml version="1.0" encoding="UTF-8"?>
<config>
  <object id="2">
    <metadata key="name" value="Box"/>
    <part id="1" subtype="normal_part"><metadata key="name" value="Box"/></part>
  </object>
</config>
"""
        project_settings = json.dumps({"printer_model": "Bambu Lab H2D", "fuzzy_skin": "contour"})
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.3mf"
            dst = Path(tmp) / "out.3mf"
            with zipfile.ZipFile(src, "w") as zf:
                zf.writestr("3D/3dmodel.model", root_xml)
                zf.writestr("3D/Objects/object_1.model", obj_xml)
                zf.writestr("Metadata/model_settings.config", model_settings)
                zf.writestr("Metadata/project_settings.config", project_settings)

            res_paint = paint_3mf_fuzzy_zone(
                input_path=src,
                output_path=dst,
                z_min_mm=0.0,
                z_max_mm=10.0,
                point_distance_mm=0.35,
                thickness_mm=0.14,
            )
            self.assertEqual(res_paint["global_fuzzy_skin"], "none")
            self.assertEqual(res_paint["total_painted_triangles"], 8)

            res_audit = subprocess.run(
                [sys.executable, str(audit_script), "--printer", "h2d", "--json", str(dst)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_audit.returncode, 0, msg=res_audit.stderr or res_audit.stdout)
            payload = json.loads(res_audit.stdout)[0]
            self.assertEqual(payload["metadata"]["project_settings"]["fuzzy_skin"], "none")
            self.assertEqual(payload["objects"][0]["painted_fuzzy_triangles"], 8)
            self.assertEqual(payload["objects"][0]["fuzzy_skin_overrides"]["fuzzy_skin_point_distance"], "0.35")

    def test_audit_gcode_on_sliced_3mf(self) -> None:
        script = SCRIPTS_DIR / "audit_gcode.py"
        gcode_lines = [
            "M104 S245",
            "M140 S80",
            "; layer num/total_layer_count: 1/2",
            "; Z_HEIGHT: 0.20",
            "; FEATURE: Outer wall",
            "G1 X10.0 Y10.0 E0",
            "G1 X20.0 Y10.0 E0.5",
            "; layer num/total_layer_count: 2/2",
            "; Z_HEIGHT: 0.36",
            "; FEATURE: Bridge",
            "G1 X10.0 Y10.0 E0",
            "G1 X13.420 Y19.397 E0.4",
            "; FEATURE: Ironing",
            "G1 X11.0 Y10.0 E0.05",
            "; FEATURE: Outer wall",
            "G1 X12.0 Y10.0 E0.05",
        ]
        gcode_text = "\n".join(gcode_lines) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            sliced_3mf = Path(tmp) / "test_sliced.3mf"
            with zipfile.ZipFile(sliced_3mf, "w") as zf:
                zf.writestr("Metadata/plate_1.gcode", gcode_text)

            res_ok = subprocess.run(
                [sys.executable, str(script), "--check-z", "0.36", "--json", str(sliced_3mf)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, msg=res_ok.stderr or res_ok.stdout)
            payload = json.loads(res_ok.stdout)[0]
            self.assertEqual(payload["status"], "PASS")
            plate = payload["plates"][0]
            self.assertEqual(plate["temp_peaks_c"], {"nozzle_max": 245.0, "bed_max": 80.0})
            self.assertIn("70", plate["bridge_angles_deg"])
            self.assertIn("Ironing", plate["features"])
            self.assertGreater(plate["checked_z"][0]["extrusion_segments"], 0)

            res_fail = subprocess.run(
                [sys.executable, str(script), "--check-z", "99.0", "--json", str(sliced_3mf)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_fail.returncode, 1)
            payload_fail = json.loads(res_fail.stdout)[0]
            self.assertEqual(payload_fail["status"], "FAIL")

    def test_audit_gcode_fuzzy_arc_vs_zigzag_and_support_z_range(self) -> None:
        import math

        script = SCRIPTS_DIR / "audit_gcode.py"
        # Layer 1: smooth circular outer wall (turning monotonically CCW -> MUST NOT trigger fuzzy skin)
        lines = [
            "; layer num/total_layer_count: 1/3",
            "; Z_HEIGHT: 0.20",
            "; FEATURE: Outer wall",
            "G1 X10.0 Y0.0 E0",
        ]
        # 24 chords turning +15 deg each -> monotonic curve
        x, y = 10.0, 0.0
        for i in range(1, 25):
            ang = math.radians(i * 22.0)
            x += 0.5 * math.cos(ang)
            y += 0.5 * math.sin(ang)
            lines.append(f"G1 X{x:.3f} Y{y:.3f} E0.02")

        # Layer 2: alternating zig-zag outer wall + Support
        lines.extend([
            "; layer num/total_layer_count: 2/3",
            "; Z_HEIGHT: 0.36",
            "; FEATURE: Outer wall",
            "G1 X0.0 Y0.0 E0",
        ])
        x, y = 0.0, 0.0
        for i in range(1, 22):
            ang = math.radians(25.0 if i % 2 == 1 else -25.0)
            x += 0.4 * math.cos(ang)
            y += 0.4 * math.sin(ang)
            lines.append(f"G1 X{x:.3f} Y{y:.3f} E0.02")
        lines.extend([
            "; FEATURE: Support",
            "G1 X5.0 Y5.0 E0.1",
            "; layer num/total_layer_count: 3/3",
            "; Z_HEIGHT: 0.52",
            "; FEATURE: Support interface",
            "G1 X6.0 Y5.0 E0.1",
        ])

        with tempfile.TemporaryDirectory() as tmp:
            gc_file = Path(tmp) / "test.gcode"
            gc_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(script), "--json", str(gc_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
            plate = json.loads(res.stdout)[0]["plates"][0]
            self.assertEqual(plate["fuzzy_skin_layers"], [2])
            self.assertEqual(plate["fuzzy_skin_z_range_mm"], [0.36, 0.36])
            self.assertEqual(plate["support_layer_count"], 1)
            self.assertEqual(plate["support_z_range_mm"], [0.36, 0.36])
            self.assertEqual(plate["support_interface_z_range_mm"], [0.52, 0.52])

    def test_inspect_3mf_geometry_overhangs_and_bounds(self) -> None:
        script = SCRIPTS_DIR / "inspect_3mf.py"
        # Closed 20x20x10 box raised to Z=[5, 15] -> bottom face at Z=5 (shifted to Z=0 after grounding)
        # Add a floating overhang roof slab at Z=[25, 30] in same object to verify >45° overhang detection
        root_xml = """<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter"
  xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
  <resources>
    <object id="1" type="model">
      <mesh>
        <vertices>
          <vertex x="0" y="0" z="0"/><vertex x="20" y="0" z="0"/><vertex x="20" y="20" z="0"/><vertex x="0" y="20" z="0"/>
          <vertex x="0" y="0" z="10"/><vertex x="20" y="0" z="10"/><vertex x="20" y="20" z="10"/><vertex x="0" y="20" z="10"/>
          <vertex x="0" y="0" z="25"/><vertex x="10" y="0" z="25"/><vertex x="10" y="10" z="25"/><vertex x="0" y="10" z="25"/>
          <vertex x="0" y="0" z="30"/><vertex x="10" y="0" z="30"/><vertex x="10" y="10" z="30"/><vertex x="0" y="10" z="30"/>
        </vertices>
        <triangles>
          <triangle v1="0" v2="3" v3="2"/><triangle v1="0" v2="2" v3="1"/>
          <triangle v1="4" v2="5" v3="6"/><triangle v1="4" v2="6" v3="7"/>
          <triangle v1="0" v2="1" v3="5"/><triangle v1="0" v2="5" v3="4"/>
          <triangle v1="2" v2="3" v3="7"/><triangle v1="2" v2="7" v3="6"/>
          <triangle v1="0" v2="4" v3="7"/><triangle v1="0" v2="7" v3="3"/>
          <triangle v1="1" v2="2" v3="6"/><triangle v1="1" v2="6" v3="5"/>
          <triangle v1="8" v2="11" v3="10"/><triangle v1="8" v2="10" v3="9"/>
          <triangle v1="12" v2="13" v3="14"/><triangle v1="12" v2="14" v3="15"/>
          <triangle v1="8" v2="9" v3="13"/><triangle v1="8" v2="13" v3="12"/>
          <triangle v1="10" v2="11" v3="15"/><triangle v1="10" v2="15" v3="14"/>
          <triangle v1="8" v2="12" v3="15"/><triangle v1="8" v2="15" v3="11"/>
          <triangle v1="9" v2="10" v3="14"/><triangle v1="9" v2="14" v3="13"/>
        </triangles>
      </mesh>
    </object>
  </resources>
  <build><item objectid="1"/></build>
</model>
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "overhang.3mf"
            with zipfile.ZipFile(p, "w") as zf:
                zf.writestr("3D/3dmodel.model", root_xml)
            res = subprocess.run(
                [sys.executable, str(script), "--z-band", "10", "--json", str(p)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr or res.stdout)
            obj = json.loads(res.stdout)["objects"][0]
            self.assertEqual(obj["dimensions_mm"], [20.0, 20.0, 30.0])
            self.assertEqual(obj["bed_contact_area_mm2"], 400.0)
            self.assertEqual(obj["overhang_gt45_area_mm2"], 100.0)
            self.assertEqual(obj["overhang_gt60_area_mm2"], 100.0)
            self.assertEqual(obj["overhang_z_bands"][0]["z_range_mm"], [20.0, 30.0])
            if obj["backend"] == "trimesh":
                self.assertTrue(obj["watertight"])
                self.assertEqual(obj["components"], 2)


if __name__ == "__main__":
    unittest.main()
