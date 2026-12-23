"""Extract ERA5 hourly total_precipitation (ARCO zarr v3, anon GCS) over a small Kaohsiung window.
Usage: python -I era5_extract.py OUT.nc"""
import sys, xarray as xr
ds=xr.open_zarr('gs://gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3',chunks=None,storage_options=dict(token='anon'))
sub=ds['total_precipitation'].sel(time=slice('2024-07-21T00','2024-07-27T23'),latitude=slice(23.0,22.25),longitude=slice(120.0,120.75)).load()
sub.to_netcdf(sys.argv[1]); print(sub.shape, float(sub.max()))
