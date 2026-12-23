# Site selection for blueprint step 3 (decision record)

Date: 2026-12-23. Status: recommendation; Archi can change it.

## Why this record exists

My first choice (Yongkang and Rende, Tainan, with Typhoon Gaemi) was not a fair choice.
I chose the event first, and then I searched for sensors only in a window around southern
Taiwan (longitude 120.0-120.6, latitude 22.5-23.3). I did not compare the north, the centre
or the east. Archi found this gap. This record does the comparison for all of Taiwan.

## Criteria

1. **Physics match.** Version 1 has no sewer model. So the event must be long and large, so
   that surface flow controls the flooding. A short storm that only just exceeds the sewer
   capacity is a sewer problem. The model would give the right answer for the wrong reason,
   or the wrong answer.
2. **Validation evidence.** The event must have many documented flood points and some
   measured depths inside one 5 x 5 km box.
3. **Sensor density.** IoW flood sensors inside the box (live Civil IoT STA scan of 4962
   stations, December 2026). The count in the event year is not confirmed.
4. **Boundary simplicity.** Few rivers or tidal outlets across the box edge.
5. **Data access.** The MOI 20 m DTM and the Civil IoT history archive cover all of Taiwan in
   the same way. So this criterion does not separate the candidates.

## Candidates

Sensor counts: all stations of `STA_WaterResource_v2` inside a 5 x 5 km box around the given
centre (script output, December 2026). "Not confirmed" means that I did not find the number.

| Region | Box centre | Sensors | Event | Evidence found | Main problem |
|---|---|---|---|---|---|
| North | Taipei Neihu | 1 (Taipei runs its own sensor network; its history: not confirmed) | 2026-06-25, outer rain of Typhoon Mikula | 100.5 mm/h in Neihu, sewer design 78.8 mm/h [1] | Short storm, sewer-controlled |
| North | Taoyuan Zhongli | 65 | Not confirmed | No documented event found | No event |
| Centre | Taichung city | 84 | 2025-07-05 afternoon storm | 60-80 mm/h (station not confirmed); flooding at Huanzhong Road blamed on a drain pipe [2] | Short storm, sewer-controlled |
| Centre | Changhua city / Yuanlin | 12 / 11 | 2026-08-30 afternoon storm | Underpasses closed; rainfall not confirmed [3] | Short storm, few sensors |
| South | Tainan Yongkang-Rende (first choice) | 34 | Typhoon Gaemi, 2024-07-23 to 26 | Only 5 (Yongkang) and 13 (Rende) flood points [4] | Event barely flooded the box |
| South | Kaohsiung Sanmin / Love River | 25 | Typhoon Gaemi, 2024-07-23 to 26 | 96 h event; Sanmin 247, Gushan 175, Zuoying 147 flood points; measured depths 138-140 cm in the Love River basin; max hourly rain 102.5 mm at Yanchao [4] | Tidal outlet (Love River to the harbour) |
| East | Hualien Guangfu | 7 | Barrier-lake overflow, Matai'an Creek, 2025-09 | News reports of a large flood [5] (I saw only the headlines); inflow hydrograph not confirmed | Sediment-laden flow: the clear-water SWE do not hold |
| East | Yilan city | 22 | Not confirmed | No event checked | No event |

## Recommendation

**Kaohsiung Sanmin and the Love River basin, Typhoon Gaemi (July 2024).**

- It is the only candidate that passes criteria 1 and 2 together: a 96-hour event with
  hundreds of flood points and measured depths in one box.
- Taichung and Taoyuan have more sensors, but their documented events are short storms where
  the sewer controls the flooding. Version 1 cannot model that.
- The first choice (Yongkang-Rende) is rejected: Gaemi caused only 18 flood points there.
- Cost: the Love River ends in a tidal harbour. The outlet needs a water-level boundary.
  The tide level for July 2024 is not confirmed yet.

Box (set 2026-12-23): TWD97 x 176000-180980 m, y 2502000-2506980 m (cell centres, 20 m).
It holds Sanmin, the east part of Gushan and the Love River down to its mouth at the harbour.
The MOI DTM sheets in the box are LiDAR with original data date 2024-06-28, about four weeks
before Gaemi. So works after the event cannot be in this DTM.
The box can move after the sensor history shows where the sensors recorded water.

## Limits of this comparison

- I compared only events that I found in news and NCDR reports. A wider search can add
  candidates, for example the 2025-07-28 south-west monsoon rain (its NCDR report did not
  load).
- The sensor counts are from December 2026, not from the event dates.
- Flood-point counts are reports, not a complete survey.

## Sources

1. udn, 2026-06-29: https://udn.com/news/story/124534/9595164
2. TVBS, 2025-07-06: https://news.tvbs.com.tw/life/2923901
3. CNA, 2026-08-30: https://cna.com.tw/news/aloc/202608300119.aspx
4. NCDR, Typhoon Gaemi disaster report (113年凱米颱風災情彙整報告): https://den.ncdr.nat.gov.tw/media/mlfbudwn/113年凱米颱風災情彙整報告.pdf
5. CNA, 2025-09-24: https://www.cna.com.tw/news/ahel/202509245005.aspx
