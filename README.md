# NEM network limits, live

A phone-friendly map of the transmission limits AEMO's dispatch engine is running into in SA, Victoria, Tasmania and NSW, up to Sydney. It updates from AEMO's 5-minute dispatch files.

The main page is the live network map: every line of 110 kV and above on its real route, with the lines at or near a limit in red and amber. `limits.html` has the table of binding limits and a schematic map, and `generation.html` shows the generators along the lines.

Each update, a GitHub Actions job downloads the newest DispatchIS files from AEMO's NEMweb. It reads the regional prices, interconnector flows, binding constraints and local price adjustments, then republishes the page on GitHub Pages. Your phone just opens the page.

## Set it up

1. Create a **public** repository on GitHub, for example `nem-limits-map`, and add these files to it. Keep the folders, including `.github/workflows/update.yml`.
2. In the repository, open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Open the **Actions** tab and allow workflows if GitHub asks. Then choose **Update the map → Run workflow**.
4. When the run finishes (a minute or two), the page is at `https://<your-username>.github.io/<repository-name>/`. On your phone, open it and add it to your home screen.

After that it updates by itself.

## Settings

Open **Settings → Secrets and variables → Actions → Variables** and add any of these:

| Variable | What it does | Default |
|---|---|---|
| `UPDATE_MINUTES` | How often to fetch new data, in minutes. 5 is the shortest GitHub allows. | 5 |
| `HISTORY_HOURS` | How many hours back the page's slider reaches (1–24). | 3 |
| `SITE_URL` | Only needed if you put the page on your own domain. | your github.io address |

Changes apply from the next run. GitHub's timer still runs every 5 minutes. When `UPDATE_MINUTES` is larger, the runs in between stop after a few seconds without publishing anything.

To pause updates, go to **Actions → Update the map → ⋯ → Disable workflow**. To resume, choose **Enable workflow**.

## What it costs

Nothing while the repository is public. GitHub doesn't charge for standard Actions runners or for Pages on public repositories. AEMO's data is free.

## Good to know

- **Timing.** GitHub's timer can run late, or skip a run, when GitHub is busy, and new repositories can go hours between timed runs. The page shows the age of its newest data and checks for new data every minute while it's open.
- **Update now.** The button on the page starts the workflow straight away. Without a token it opens the workflow's page on GitHub, where you tap Run workflow. With a fine-grained token saved under One-tap updates (only this repository, Actions: Read and write), it's one tap, and the page can also start an update every 5 minutes while it's open. The token is kept in that browser's storage on that device and is only sent to GitHub.
- **Keeping the timer on.** GitHub pauses timers in repositories with no activity for 60 days. The job makes an empty commit about once a month to prevent that. If GitHub pauses it anyway, open the Actions tab and choose **Enable workflow**.
- **What's drawn.** On the limits page and the generation page, about 165 lines, transformers and links: SA's 275 kV and main 132 kV network (mid north, Eyre and Yorke peninsulas, Murraylands, South East), Victoria's 500, 330 and 220 kV network outside Melbourne, NSW from Broken Hill and the Riverina to Sydney and the ACT, and Tasmania's 220 kV and main 110 kV lines. North of Sydney isn't drawn. Substation positions are approximate and routes are schematic. A South Australia view sits beside SA to Sydney.
- **Between regions.** For Heywood and Murraylink (SA–Victoria), Basslink (Victoria–Tasmania), VIC–NSW and EnergyConnect (SA–NSW), the limits page shows the flow, the limit each way and the constraint setting it. These are the export and import limits AEMO's dispatch engine reports for each interconnector, worked out with everything else held as dispatched. The table of binding limits is grouped the same way, then southern NSW to Sydney, within SA, within Victoria and central-west NSW.
- **Colours.** Red means at a limit and amber means close. A link between regions is amber from 80% of its current limit, and its label shows the percentage. Any other line is amber when a constraint equation watching it is within 50 of binding, in that equation's own units, so the shading isn't a percentage of the line's rating. AEMO publishes measured flows and ratings for many lines only in its monthly archive, too late for a live map.
- **Descriptions.** 54 constraints have hand-written descriptions in `builder/tables.py`. Any other constraint is read from its name using AEMO's naming pattern. It's drawn only if its name contains a line number, transformer code or run of AEMO's two-letter station codes (BRTW = Brinkworth–Templers West, BABE = Ballarat–Bendigo) that's on the map, and its description says it was read from the name. Names don't always follow the pattern, so treat those descriptions as a guide.
- **Generation page.** `generation.html` shows the generators along the network: output now (AEMO's 5-minute unit SCADA files), how far binding network limits push their local prices below the regional price (the LOCAL_PRICE table), each region's wind and solar held back now (forecast less dispatched, from REGIONSUM), and yesterday's held-back energy by area (AEMO's next-day dispatch file, read once a day after about 4 am, split using the daily price file). Unit output arrives a few minutes after the dispatch files, so its newest interval can be one behind the other pages.
- **Live network map.** The main page (`index.html`, with `network.js`) draws every line of 110 kV and above on its real route over a zoomable map, coloured by voltage, with the lines a binding limit protects in red and those close to a limit in amber, link flows, a time slider and Update now. Routes come from Geoscience Australia's Electricity Infrastructure dataset (© Commonwealth of Australia (Geoscience Australia), CC BY 4.0), fetched from its public map service every two weeks and kept in `data/network.json`. Each line the site tracks is matched to its Geoscience Australia route by finding its end substations by name and the route between them along lines of the same voltage; the build log lists any it couldn't match, which are drawn as dotted sketches. Set `NETWORK_REFRESH=1` to fetch a fresh copy. The background is OpenStreetMap's standard map (© OpenStreetMap contributors), which needs no key and is shown in grey; OpenStreetMap's tile policy allows light use like this with the credit shown. `network.html` forwards to the main page.
- **Generator list.** `builder/units.csv` lists about 360 units in SA, Victoria, NSW and Tasmania with their fuel, size and approximate location, from Open Electricity's facility list plus a few recent units from AEMO's registration list. New units won't appear until they're added there.
- **Data.** Data comes from AEMO (NEMweb). Generator locations come from Open Electricity (openelectricity.org.au). Line routes come from Geoscience Australia. This project isn't affiliated with any of them.

## Files

- `.github/workflows/update.yml`: the timer and the publishing steps.
- `builder/update.py`: downloads and reads AEMO's files and builds the site. It uses only the Python standard library.
- `builder/tables.py`: substations, lines, constraint descriptions and the name decoder.
- `builder/generators_table.py`, `builder/geo_table.py`: generator areas and the map outline.
- `builder/gen.py`, `builder/units.csv`: the generation page's data and its generator list.
- `builder/network.py`: fetches Geoscience Australia's line routes and matches them to the lines in `tables.py`, for the live network map.
- `builder/keepalive.py`: the monthly empty commit.
- `site/`: the pages (`index.html`, the live network map, with `network.js`; `limits.html`; `generation.html`), the runtime they share (`dash-lite.js`, `update.js`), Leaflet 1.9.4 (`vendor/leaflet`, BSD-2-Clause, its source modules served as they are) and the home-screen icon.

To try it on your own computer: `python3 builder/update.py --out _site --force`, then `python3 -m http.server -d _site` and open http://localhost:8000.
