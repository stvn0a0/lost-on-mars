import json

import numpy as np
import pytest
from PIL import Image

from lostmars.fetch import DATA
from lostmars.track import LAT_ORIGIN, LON_ORIGIN, METERS_PER_DEGREE

needs_data = pytest.mark.skipif(not (DATA / "27" / "map.npz").exists(), reason="flights not downloaded")

LABEL = """<?xml version="1.0"?><Product xmlns:geom="http://g">
<geom:Coordinate_Space_Definition><geom:Coordinate_Space_Present>
<geom:coordinate_space_frame_type>HELI_G_FRAME</geom:coordinate_space_frame_type></geom:Coordinate_Space_Present>
<geom:Vector_Origin_Offset><geom:x_position>0</geom:x_position><geom:y_position>0</geom:y_position><geom:z_position>0</geom:z_position></geom:Vector_Origin_Offset>
<geom:Quaternion_Plus_Direction><geom:qcos>{gc}</geom:qcos><geom:qsin1>0</geom:qsin1><geom:qsin2>0</geom:qsin2><geom:qsin3>{gs}</geom:qsin3></geom:Quaternion_Plus_Direction>
</geom:Coordinate_Space_Definition>
<geom:Coordinate_Space_Definition><geom:Coordinate_Space_Present>
<geom:coordinate_space_frame_type>HELI_M_FRAME</geom:coordinate_space_frame_type></geom:Coordinate_Space_Present>
<geom:Vector_Origin_Offset><geom:x_position>{x}</geom:x_position><geom:y_position>{y}</geom:y_position><geom:z_position>{z}</geom:z_position></geom:Vector_Origin_Offset>
<geom:Quaternion_Plus_Direction><geom:qcos>1</geom:qcos><geom:qsin1>0</geom:qsin1><geom:qsin2>0</geom:qsin2><geom:qsin3>0</geom:qsin3></geom:Quaternion_Plus_Direction>
</geom:Coordinate_Space_Definition></Product>"""


@pytest.fixture
def small_flight_folder(tmp_path):
    """A made-up flight 9: 10 m of straight flight per photo along the log's x axis, whose heading is east."""

    def make(photos, labels, log_step=10.0):
        home = tmp_path / "9"
        (home / "photos").mkdir(parents=True)
        (home / "labels").mkdir()
        start = 678747600
        for i in range(photos):
            key = f"HNM_0133_{start + i:010d}_000ECM_N0090001HELI{i:05d}_0000LUJ"
            Image.fromarray(np.full((480, 640), 100, np.uint8)).save(home / "photos" / f"{key}.png")
            if i < labels:
                s = np.sqrt(0.5)
                (home / "labels" / f"{key}01.xml").write_text(LABEL.format(gc=s, gs=s, x=log_step * i, y=0, z=-10))
        lat, lon = 18.44, 77.44
        m = np.linspace(0, 10.0 * (labels - 1), 50)
        line = [[lon + d / METERS_PER_DEGREE / np.cos(np.radians(lat)), lat] for d in m]
        props = {"Flight": 9, "Sol": 133, "SCLK_START": start, "SCLK_END": start + labels - 1}
        (tmp_path / "path.json").write_text(json.dumps({"features": [{"properties": props, "geometry": {"coordinates": line}}]}))
        x = (np.radians(lon) * 3396190.0 - LON_ORIGIN) / 0.25
        y = (LAT_ORIGIN - np.radians(lat) * 3396190.0) / 0.25
        np.savez(home / "map.npz", image=np.zeros((600, 600), np.uint8), corner=np.array([int(x) - 200, int(y) - 300]))
        return tmp_path

    return make
