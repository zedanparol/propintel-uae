"""Estimated heights for buildings whose source gives none, from the GHSL building-height grid.

GHS-BUILT-H R2023A ANBH is the average net building height of a grid cell: built volume
divided by built surface (JRC, GHSL Data Package 2023, section 2.2.1), modelled for 2018
from satellite elevation data at about 90 m (3 arc-seconds). It is a neighbourhood
average, not a measurement of the building, so it is used only for buildings with no
published height and no floor count, and they are labelled "estimated from the 100 m grid".
Cells with an average under MIN_GRID_HEIGHT_M carry too little signal and are left unknown.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

MIN_GRID_HEIGHT_M = 3.0
GRID_BASIS = "estimated_from_grid"


def estimate_unknown_heights(df: pd.DataFrame, raster: Path) -> tuple[pd.DataFrame, dict]:
    import rasterio

    unknown = df["height_basis"].eq("unknown")
    with rasterio.open(raster) as src:
        rows, cols = rasterio.transform.rowcol(
            src.transform, df.loc[unknown, "centroid_lon"].to_numpy(), df.loc[unknown, "centroid_lat"].to_numpy()
        )
        rows, cols = np.asarray(rows), np.asarray(cols)
        r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
        window = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        grid = src.read(1, window=window)
    values = grid[rows - r0, cols - c0].astype("float64")
    usable = np.isfinite(values) & (values >= MIN_GRID_HEIGHT_M)
    out = df.copy()
    idx = out.index[unknown][usable]
    out.loc[idx, "render_height_m"] = np.round(values[usable], 1)
    out.loc[idx, "height_basis"] = GRID_BASIS
    stats = {
        "buildings_without_height": int(unknown.sum()),
        "filled_from_grid": int(usable.sum()),
        "left_unknown": int((~usable).sum()),
        "min_grid_height_m": MIN_GRID_HEIGHT_M,
    }
    return out, stats
