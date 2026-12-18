"""Zero-dependency unit tests for bambu-print-craft manifests and audit scripts."""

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
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "bambu-print-craft" / "scripts"
PROFILES_DIR = PLUGIN_ROOT / "skills" / "bambu-print-craft" / "profiles"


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
    header = b"bambu-print-craft test box".ljust(80, b"\x00")
    chunks = [header, struct.pack("<I", len(tris))]
    for a, b, c in tris:
        chunks.append(struct.pack("<3f", 0.0, 0.0, 0.0))
        for idx in (a, b, c):
            chunks.append(struct.pack("<3f", *verts[idx]))
        chunks.append(struct.pack("<H", 0))
    path.write_bytes(b"".join(chunks))


class TestBambuPrintCraft(unittest.TestCase):
    def test_manifests_valid(self) -> None:
        plugin_json = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin_json["name"], "bambu-print-craft")
        self.assertNotIn("disabled", plugin_json)
        self.assertTrue((PLUGIN_ROOT / plugin_json["logo"]).is_file())

        mcp_json = json.loads((PLUGIN_ROOT / "mcp_config.json").read_text(encoding="utf-8"))
        servers = mcp_json["mcpServers"]
        self.assertIn("bambu-print-craft-studio", servers)
        raw_mcp = (PLUGIN_ROOT / "mcp_config.json").read_text(encoding="utf-8")
        self.assertNotIn("C:\\Users\\", raw_mcp)
        self.assertNotIn("BAMBU_TOKEN", raw_mcp)

        printers = json.loads((PROFILES_DIR / "printers.json").read_text(encoding="utf-8"))
        self.assertEqual(printers["default_printer"], "h2d")
        self.assertIn("h2d", printers["printers"])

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
            if payload_ok["backend"] == "trimesh":
                self.assertEqual(payload_ok["status"], "PASS")
                self.assertTrue(payload_ok["watertight"])
                self.assertTrue(payload_ok["is_volume"])

            res_fail = subprocess.run(
                [sys.executable, str(script), "--printer", "h2d", "--json", str(big_stl)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_fail.returncode, 1)
            payload_fail = json.loads(res_fail.stdout)[0]
            self.assertEqual(payload_fail["status"], "FAIL")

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


if __name__ == "__main__":
    unittest.main()
