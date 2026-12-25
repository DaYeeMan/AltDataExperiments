# Corn weather forecast revisions

**Phase:** Forecast and futures timing pilot. The hypothesis is that hotter, drier forecast revisions over the Corn Belt sometimes predict a further rise in December corn futures after the forecast becomes usable. This first pass replays the timing and prices. No statistical model was fitted.

[Executed notebook and timing chart](timing-pilot.ipynb) · [Source retrieval](scripts/fetch_data.py)

## What the replay showed

| July 2026 trade date | Weather-only case | Average daily maximum revision | Four-day rainfall revision | Futures move from 30-minute entry proxy to daytime close |
| --- | --- | ---: | ---: | ---: |
| Jul 10 | Near-zero | −0.39°C | +0.9 mm | +7.50¢/bu |
| Jul 13 | Near-zero | +0.32°C | +0.5 mm | −4.50¢/bu |
| Jul 22 | Largest hot/dry revision | +2.25°C | −6.2 mm | +7.00¢/bu |
| Jul 30 | Largest cool/wet revision | −2.09°C | +14.0 mm | −0.50¢/bu |

On July 22, the timing proxy was **04:26:36 UTC** and the first traded minute at least 30 minutes later was **04:58 UTC** at **477.25¢/bu**. The last minute before the daytime close finished at **484.25¢/bu**. From the last completed bar before the archive marker to the entry proxy, the contract moved only **+0.25¢/bu**. The chart shows that the larger move occurred later, under this timing assumption. Other information could have contributed to that move. The nearly unchanged forecasts on July 10 and 13 also preceded large price moves.

Among all 20 weekday revisions, the four hot/dry cases had a median **+0.25¢/bu** from the 30-minute entry through the close, **0.00¢** at 90 minutes, and **−0.38¢** at 180 minutes. The eight cool/wet cases had a **+3.38¢/bu** median at 30 minutes. The clearest hot/dry example shows that a move can remain after the timing marker. The month as a whole provides mixed directional evidence. Adjacent runs share forecast days, and trade-bar prices omit the spread, slippage and fees.

## How the clocks were aligned

- **Weather.** Use the exact operational NOAA GFS 00 UTC runs from July 5–31 as processed by Open-Meteo, at five equally weighted locations in Iowa, Illinois, Nebraska, Minnesota and Indiana. Compare the newer and prior runs for the same four UTC dates, days +3 to +6 of the newer run. Average daily maximum temperatures across dates and locations. Sum rainfall across dates and average across locations. Equal weights are a pilot simplification. Select the warmest revision among jointly hot/dry dates, the coolest among jointly cool/wet dates, and the two weather-quietest dates by absolute temperature change plus absolute rainfall change scaled by 10 mm. Case selection uses weather alone. [NOAA GFS](https://www.ncei.noaa.gov/products/weather-climate-models/global-forecast) · [Open-Meteo Single Runs API](https://open-meteo.com/en/docs/single-runs-api)
- **Availability.** The model cycle is an initialization timestamp. Use the latest S3 Last-Modified time across same-cycle NOAA 0.25° GFS files spanning forecast hours 72–168 as a reference. The exact processed point values use Open-Meteo's surface GFS archive. We could verify the NOAA object timestamps, while historical first-public and point-feed processing times remain unknown. The plot labels the NOAA marker as a proxy and the replay varies the entry delay. [NOAA GFS public archive](https://registry.opendata.aws/noaa-gfs-bdp-pds/)
- **Prices.** The public FirstRate Data sample includes the individual CBOT December 2026 corn contract, ZCZ26. Convert bar starts from Eastern to UTC. Mark the first traded bar open at least 30 minutes after the archive timestamp and the last completed traded bar before the 14:20 Eastern daytime session end for that trade date. The notebook also checks 90- and 180-minute entries. It uses a ten-minute tolerance for sparse overnight trades near the archive and entry cutoffs. Entry and exit are trade prints, with no assumption that those prints could be filled. [FirstRate Data sample](https://firstratedata.com/i/futures/ZC) · [CME corn contract](https://www.cmegroup.com/markets/agriculture/grains/corn/specs.html)

To reproduce, run the source retrieval script with Python and network access. Then run the notebook with a Python kernel that has Matplotlib and an IANA timezone database. Source files are cached under the ignored data directory. The notebook saves the chart and the timing tables.

**Open question.** Does weather improve a post-entry return forecast beyond the price move already visible at entry? A larger replay would need more growing seasons, a crop-area-weighted signal, a verified live availability delay, and a comparison against price and seasonality on untouched periods.
