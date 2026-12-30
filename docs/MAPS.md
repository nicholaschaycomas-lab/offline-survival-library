# Offline maps of your area

You choose the area. You get:

- **A street map** for anywhere in the world, from OpenStreetMap. It opens in your web browser with no internet, and you can search it for streets, towns, hospitals, springs and so on.
- **Topographic sheets** (United States only) from the US Geological Survey. They show hills, creeks, springs and buildings, and print well on large paper. About 40 MB each.

## 1. Find your box

You need four numbers: the west, south, east and north edges of your area, in degrees.

In [Google Maps](https://maps.google.com), right-click a spot just below and left of your area. The first line of the menu is its position, such as `39.7, -105.7`: north-south first, then east-west. Do the same just above and right of your area. Then write them in this order:

`west,south,east,north`, for example `-105.7,39.7,-104.8,40.3`

In the Americas the west and east numbers are negative.

## 2. See the sizes

```powershell
.\_ai\.venv\Scripts\python.exe -X utf8 _library\get_maps.py --name "Boulder" --bbox=-105.7,39.7,-104.8,40.3 --topo-bbox=-105.4,39.9,-105.1,40.1 --list
```

`--topo-bbox` is a smaller area for the topographic sheets. In this example the street map is about 60 MB and there are 8 sheets, about 320 MB. Add `--no-topo` for the street map only.

## 3. Download

Run the same line without `--list`. Then run **Update Library Index**, so that the sheets show up in searches.

Open the map with **Open the Street Map** in the `10 Maps` folder.

## Later

- **A newer map, or a different area:** run it again. The new street map replaces the old one, and topographic sheets are added to those you have.
- Roads change. A new street map every year or so is worth the download.
