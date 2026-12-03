# Inundation

`python -m tsunami.inundation` floods Chorrillos with GeoClaw for one rupture of
each magnitude and compares the result with Davila et al. (2025). The hazard's
sea-surface heights stop at a 1′ cell offshore ([Hazard](hazard.md)). This page
carries the wave onto land.

## Run

```sh
python -m tsunami.inundation setup --etopo60 ETOPO_2022_v1_60s_N90W180_bed.nc \
  --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
  --dem Copernicus_DSM_COG_10_S13_00_W077_00_DEM.tif \
        Copernicus_DSM_COG_10_S13_00_W078_00_DEM.tif \
  --greens zone-60s.greens --mw 8.8 --out runs/mw88
cd runs/mw88 && python setrun.py && xgeoclaw && cd -
python -m tsunami.inundation report runs/mw88
python -m tsunami.inundation report runs/mw88 --box -77.07 -76.95 -12.25 -12.18
```

`setup` picks the uniform-slip scenario of the magnitude that the zone's Green's
functions give the highest peak at Chorrillos. It writes GeoClaw's input files
for that scenario into the run directory. `setrun.py` runs under clawpack's
Python and imports nothing from tsunami. `report` reads GeoClaw's fgmax output
and prints the flooded area, the deepest water on land and how far inland the
water reached, as JSON. `--box W E S N` measures only that part of the run.

A run of 2.5 hours takes about 2 hours on a four-core desk.

## Grids

The run covers the hazard domain, 83-72.5 W and 17.5-7 S, at four levels:

| Level | Cell | Where it may refine                      |
| ----: | ---: | ---------------------------------------- |
|     1 |   1′ | the whole domain                         |
|     2 |  15″ | 1.25° around the Chorrillos box          |
|     3 |   3″ | 0.3° around the Chorrillos box           |
|     4 |   1″ | the box, 77.07-76.95 W and 12.25-12.13 S |

ETOPO 2022 gives the topography, at 60″ for the domain and 15″ for levels 2
and 3. Over the box and a margin of a tenth of its width, land comes from
Copernicus GLO-30 and sea from ETOPO 15″. GLO-30 sets the sea to 0 m, and ETOPO
smears the shore over its 15″ cells.

Level 4 is forced over the box from minute 10. The water on land peaks at a
median of 37 to 39 minutes. The fgmax grid records the maximum depth there at
1″, about 30 m. Refining the whole domain overflows GeoClaw's limit of 10000
grids, because a near-field wave is tens of kilometres long.

Land that the earthquake lowers below the sea counts as flooded: `report`
subtracts the uplift from the bed GeoClaw records before it decides what was
land.

## Limits

- Each magnitude is run once, for the uniform-slip scenario highest at
  Chorrillos. Stochastic slip raises the rare offshore peaks
  ([Hazard](hazard.md#stochastic-slip)); its flooding was not run.
- GLO-30 is a surface model. Buildings and trees raise it, so the modelled
  ground in the city is higher than the street.
- Friction is one Manning coefficient, 0.025, on land and sea.
- The rupture is instantaneous.
- About 40 flooded cells lie on the edge of the box, so the flood continues a
  little past it.
