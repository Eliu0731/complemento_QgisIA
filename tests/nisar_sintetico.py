"""Archivos HDF5 sinteticos con la disposicion de GCOV y SME2 (para probar NISAR sin cuenta de Earthdata)."""
import h5py
import numpy as np


def gcov(ruta, epsg=32619, x0=300000.0, y0=2140000.0, dx=20.0, n=1500):
    xs = x0 + dx * (np.arange(n) + 0.5)
    ys = y0 - dx * (np.arange(n) + 0.5)
    rng = np.random.default_rng(1)
    hh = (0.1 * rng.gamma(4, 0.25, (n, n))).astype("float32")
    hv = (0.02 * rng.gamma(4, 0.25, (n, n))).astype("float32")
    hh[:, :5] = np.nan
    mask = np.ones((n, n), "uint8")
    mask[:10] = 255
    mask[10:20] = 0
    with h5py.File(ruta, "w", libver="latest", fs_strategy="page", fs_page_size=4 * 1024 * 1024) as f:
        g = f.create_group("/science/LSAR/GCOV/grids/frequencyA")
        for nombre, a in (("HHHH", hh), ("HVHV", hv), ("mask", mask)):
            g.create_dataset(nombre, data=a, chunks=(512, 512), compression="gzip", compression_opts=1)
        g.create_dataset("xCoordinates", data=xs)
        g.create_dataset("yCoordinates", data=ys)
        p = g.create_dataset("projection", data=np.uint32(epsg))
        p.attrs["epsg_code"] = np.int32(epsg)
    return xs, ys, hh, hv, mask


def sme2(ruta, n=400, x0=-6850000.0, y0=2360000.0):
    dx = 200.179
    x0, y0 = x0 // dx * dx, y0 // dx * dx
    xs = x0 + dx * (np.arange(n) + 0.5)
    ys = y0 - dx * (np.arange(n) + 0.5)
    sm = np.tile(np.linspace(0.05, 0.45, n, dtype="float32"), (n, 1))
    sm[:8] = -9999.0
    unc = np.full((n, n), 0.04, "float32")
    q = np.zeros((n, n), "int16")
    q[:, ::2] = 1
    q[:, ::4] |= 2
    with h5py.File(ruta, "w", libver="latest", fs_strategy="page", fs_page_size=2 * 1024 * 1024) as f:
        g = f.create_group("/science/LSAR/SME2/grids")
        for nombre, a in (("soilMoisture", sm), ("soilMoistureUncertainty", unc), ("retrievalQualityFlag", q)):
            d = g.create_dataset(nombre, data=a, chunks=(min(512, n), min(512, n)), compression="gzip", compression_opts=1)
            if nombre != "retrievalQualityFlag":
                d.attrs["_FillValue"] = np.float32(-9999)
        g.create_dataset("xCoordinates", data=xs)
        g.create_dataset("yCoordinates", data=ys)
        p = g.create_dataset("projection", data=np.uint32(6933))
        p.attrs["epsg_code"] = np.int32(6933)
    return xs, ys, sm, q


def centro_wgs84(osr, xs, ys, epsg, medio_grado=0.05):
    a, b = osr.SpatialReference(), osr.SpatialReference()
    a.ImportFromEPSG(epsg)
    b.ImportFromEPSG(4326)
    for s in (a, b):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    lon, lat, _ = osr.CoordinateTransformation(a, b).TransformPoint(float(xs[len(xs) // 2]), float(ys[len(ys) // 2]))
    return [lon - medio_grado, lat - medio_grado, lon + medio_grado, lat + medio_grado]
