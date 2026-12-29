# Data tools

Read this list before you search the web for data. Each row gives the tool, the host that the
cloud network must allow, and what the source has or does not have.
Update this list when you add a tool or find that a source has no data.

| Data | Tool | Host (allowlist) | Notes |
|---|---|---|---|
| CWA weather stations, hourly (rain, temperature, wind) | `python tools/cwa.py hourly <id> <type> <day> <day> <out.csv>` | codis.cwa.gov.tw | Official CODIS JSON API, no key. Times are local (UTC+8). Station list: `python tools/cwa.py stations <out.json>`. |
| CWA weather stations, archive copy | raw files of github.com/Raingel/historical_weather | raw.githubusercontent.com | Third-party copy of CODIS. Archi approved it. No tide stations. |
| CWA tide stations, statistics per year and month | `python tools/cwa.py tide-stats <id> <out.json>` | opendata.cwa.gov.tw (redirects to an AWS S3 copy) | Dataset C-B0052-001. Highest and mean water levels, datum in the file (TWVD2001 for Kaohsiung 1486). |
| CWA tide stations, time series | none | - | CODIS: the API returns an empty body for tide stations (checked 2026-12-29). Open data O-B0075-002 has only the last 30 days. History: ask CWA, or harmonic constants from the IOT harbour report (www.motc.gov.tw, not allowlisted). |
| Civil IoT flood sensors and CWA 10 min rain, history | `colife_history.py` on branch `claude/project-thread-ftm5ex` (not merged) | history.colife.org.tw | Its TLS certificate expired. Archi approved one pinned certificate for this host only. See `projects/flood-sim/events/kaemi/DATA_SOURCES.md`. |
| Civil IoT sensors, recent | SensorThings API | sta.colife.org.tw | No Love River stage datastream inside the Kaohsiung box. |
| OpenStreetMap bridges and waterways | `projects/flood-sim/bridges.py` (QUERY, then `fetch`) | overpass-api.de | The direct connection from the cloud closed during the transfer (2026-12-28). |
| Kaohsiung storm sewer design rain | `projects/flood-sim/event.py design` (formula in the code) | www.nlma.gov.tw (guide PDF) | NLMA storm sewer design guide (2020), table 3-4. |
| Government open data search | POST https://data.gov.tw/api/front/dataset/list | data.gov.tw | Finds dataset pages and their file URLs. The files are often on other hosts. |
| Love River stage (Kaohsiung WRB) | none | wrb.kcg.gov.tw | Only real-time pages (wrbswi.kcg.gov.tw). No public history. An official request is slow (Archi, 2026-12-29). |
