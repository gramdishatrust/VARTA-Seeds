#!/usr/bin/env bash
# Download the raster stack straight onto the box.
#
# Every source here is public and needs no login. Checked 2026-10-28: all
# three hosts answered a range request with 206 and no credentials.
#
# This is the same data as the local stack, fetched from the same places it
# was fetched from originally -- not a copy of your laptop. The one file it
# cannot fetch is the gazetteer, which is derived rather than downloaded; that
# ships in varta-app.zip and step 4b puts it in place.
#
#   sudo -u varta bash /opt/varta/app/deploy/fetch_data.sh /opt/varta/data
#
# Takes roughly 10-20 minutes on an EC2 box. Re-running it skips what is
# already there, so a dropped connection costs you nothing.

set -euo pipefail

DEST="${1:-/opt/varta/data}"
mkdir -p "$DEST"/{dem,lulc,climate_chelsa,soil,boundaries}

get() {   # get <url> <path>
  local url="$1" out="$2"
  if [ -s "$out" ]; then
    echo "  have  $(basename "$out")"
    return
  fi
  echo "  get   $(basename "$out")"
  curl -fsSL --retry 5 --retry-delay 3 -C - -o "$out.part" "$url"
  mv "$out.part" "$out"
}

# --- Copernicus DEM GLO-30, the 13 tiles covering J&K --------------------
# AWS Open Data mirror of the ESA product. Free licence, attribution required.
echo "DEM (13 tiles, ~540 MB)"
for t in N32_00_E074_00 N32_00_E075_00 N32_00_E076_00 \
         N33_00_E073_00 N33_00_E074_00 N33_00_E075_00 N33_00_E076_00 \
         N34_00_E073_00 N34_00_E074_00 N34_00_E075_00 N34_00_E076_00 \
         N35_00_E074_00 N35_00_E075_00 ; do
  n="Copernicus_DSM_COG_10_${t}_DEM"
  get "https://copernicus-dem-30m.s3.amazonaws.com/${n}/${n}.tif" \
      "$DEST/dem/${n}.tif"
done

# --- ESA WorldCover 10 m, 2021 v200 --------------------------------------
# CC-BY 4.0, cite Zanaga et al. (2022).
echo "WorldCover (4 tiles, ~480 MB)"
for t in N30E072 N30E075 N33E072 N33E075 ; do
  n="ESA_WorldCover_10m_2021_v200_${t}_Map"
  get "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/${n}.tif" \
      "$DEST/lulc/${n}.tif"
done

# --- CHELSA V2.1, only the two bands the scorer reads --------------------
# bio1 is mean annual temperature, bio12 is annual precipitation. These are
# global rasters, which is why they are the big ones. Karger et al. (2017).
echo "CHELSA (2 bands, ~770 MB)"
for b in bio1 bio12 ; do
  n="CHELSA_${b}_1981-2010_V.2.1.tif"
  get "https://os.zhdk.cloud.switch.ch/chelsav2/GLOBAL/climatologies/1981-2010/bio/${n}" \
      "$DEST/climate_chelsa/${n}"
done

# --- SoilGrids 250 m via WCS ---------------------------------------------
# Same bounding box and grid as the original fetch, so these line up with
# everything else without resampling. CC-BY 4.0, Poggio et al. (2021).
# Values are scaled integers; site.py divides them.
echo "SoilGrids (27 rasters, ~42 MB)"
BB_W=73.5 ; BB_S=32.0 ; BB_E=76.5 ; BB_N=35.5
for prop in bdod cec cfvo clay nitrogen phh2o sand silt soc ; do
  for depth in 0-5cm 5-15cm 15-30cm ; do
    url="https://maps.isric.org/mapserv?map=/map/${prop}.map"
    url="${url}&SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage"
    url="${url}&COVERAGEID=${prop}_${depth}_mean&FORMAT=GEOTIFF_INT16"
    url="${url}&SUBSET=long(${BB_W},${BB_E})&SUBSET=lat(${BB_S},${BB_N})"
    url="${url}&SUBSETTINGCRS=http://www.opengis.net/def/crs/EPSG/0/4326"
    url="${url}&OUTPUTCRS=http://www.opengis.net/def/crs/EPSG/0/4326"
    get "$url" "$DEST/soil/${prop}_${depth}_mean.tif"
    sleep 1          # the ISRIC server is shared; do not hammer it
  done
done

echo
echo "done. counts below should read 13 / 4 / 2 / 27:"
printf "  dem            %s\n" "$(ls "$DEST"/dem/*.tif 2>/dev/null | wc -l)"
printf "  lulc           %s\n" "$(ls "$DEST"/lulc/*.tif 2>/dev/null | wc -l)"
printf "  climate_chelsa %s\n" "$(ls "$DEST"/climate_chelsa/*.tif 2>/dev/null | wc -l)"
printf "  soil           %s\n" "$(ls "$DEST"/soil/*.tif 2>/dev/null | wc -l)"
du -sh "$DEST"
echo
echo "the gazetteer is NOT downloadable -- it is built from GADM and GeoNames"
echo "by scripts/17_build_gazetteer.py. Copy it from the zip:"
echo "  sudo cp /opt/varta/app/deploy/gazetteer.json $DEST/boundaries/"
