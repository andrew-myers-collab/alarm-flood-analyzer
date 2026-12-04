# alarm-flood-analyzer

[![ci](https://github.com/andrew-myers-collab/alarm-flood-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/alarm-flood-analyzer/actions/workflows/ci.yml)

Operators miss the important alarm when a console shows hundreds of alarms an hour, when one tag chatters, or when alarms stand for days. Few sites measure this. This tool reads HMI alarm event logs (CSV) and computes alarm rates, floods, chattering, stale and standing alarms, priority mix, and the top bad actors. It compares each metric with a configurable threshold. The default thresholds are in the style of public alarm management guidance.

## Quick start

Python 3.12 or later. Standard library only.

```
python tools/gen_samples.py
python -m alarm_flood_analyzer report samples/week.csv
python -m alarm_flood_analyzer floods samples/week.csv
python -m alarm_flood_analyzer badactors samples/week.csv --top 10
python -m alarm_flood_analyzer check samples/defects.csv
python -m unittest discover -s tests -t .
```

Common options: `LOG.csv [LOG2.csv ...] [--console NAME] [--from TS] [--to TS] [--thresholds FILE.json] [--format text|json|csv]`.

| Command | Output | Exit code |
|---|---|---|
| `report` | Each metric per console with value, threshold, and status | 0 all within, 1 any `exceeds` or any data error, 2 usage or file error |
| `floods` | Each flood episode: console, start, end, minutes, annunciations, peak, top 3 tags | 0 |
| `badactors [--top 10]` | Tag, annunciations, % of all, cumulative %, chatter episodes | 0 |
| `check` | Data findings only | 0, or 1 on any data error |

Status words are `within guidance` and `exceeds guidance`. Between the two rate limits, AFM01 shows `within guidance (manageable)`.

## Metrics

All metrics are per console. A period is a fixed 10-minute span aligned to the clock.

| ID | Formula | Default threshold | Guidance source |
|---|---|---|---|
| AFM01 | annunciations / window hours | <= 6 per hour; `exceeds` above 12 | ANSI/ISA-18.2-2016; EEMUA 191 |
| AFM02 | annunciations / periods | shown only | ANSI/ISA-18.2-2016 |
| AFM03 | peak annunciations in one period | <= 10 | ANSI/ISA-18.2-2016 |
| AFM04 | periods with >= 10 annunciations / periods x 100 | <= 1.0% | ANSI/ISA-18.2-2016 |
| AFM05 | flood episodes (start at 10 in a period, end after a period under 5) | listed only | ANSI/ISA-18.2-2016 |
| AFM06 | annunciations of the 10 most frequent tags / all x 100 | <= 5.0% | ANSI/ISA-18.2-2016 |
| AFM07 | tags with >= 3 annunciations inside 60 s | none | ANSI/ISA-18.2-2016 |
| AFM08 | tags active more than 24 h, counted per calendar day | <= 5 per day | ANSI/ISA-18.2-2016 |
| AFM09 | tags active at each whole hour (max and mean) | max <= 10 | EEMUA 191 |
| AFM10 | % of annunciations per priority | 80 / 15 / 5, +-10 points | ANSI/ISA-18.2-2016 |
| AFM11 | tags with an ACT and no later ACK at window end | shown only | - |

The thresholds are defaults in the style of public guidance (ANSI/ISA-18.2-2016, IEC 62682:2022, EEMUA 191 third edition). This tool makes no conformance claim and gives no advice on setpoints or priorities. Every threshold can be changed in a thresholds JSON file. Keys: `period_minutes`, `flood_start`, `flood_end`, `rate_per_hour_acceptable`, `rate_per_hour_max`, `max_per_period`, `pct_periods_in_flood`, `top10_share_pct`, `chatter_count`, `chatter_window_s`, `stale_hours`, `stale_max`, `standing_max`, `priority_targets`, `priority_tolerance_pct`. All keys are optional.

## Event log format

Header: `timestamp,console,tag,priority,event,message`.

```
2026-11-03T10:02:11.250-06:00,AREA-1,DEMO-PT-101.HI,HIGH,ACT,Reactor pressure high
```

- `timestamp`: ISO 8601 with an offset. Milliseconds are allowed.
- `console`: the operator position.
- `tag`: the alarm point with its condition.
- `priority`: `HIGH`, `MEDIUM`, or `LOW`.
- `event`: `ACT` (active, annunciated), `RTN` (returns to normal), or `ACK` (acknowledged).

Rows can be unsorted and can come from several files. The tool sorts by timestamp, then by file order. Data findings:

| Code | Level | Meaning |
|---|---|---|
| ALG001 | error | Bad timestamp, priority, or event. The row is skipped. |
| ALG002 | warning | ACT while the tag is already active. Not counted. |
| ALG003 | warning | RTN while the tag is inactive. Ignored. |
| ALG004 | info | Tag state at log start is unknown. The tool assumes inactive. |

## Sample output

From `python -m alarm_flood_analyzer report samples/week.csv` (exit code 1):

```
console AREA-1   window 7.0 days   annunciations 575
AFM01  rate per hour             3.4            guidance <= 6 (max 12)            within guidance
AFM02  average per 10 min        0.6
AFM03  peak per 10 min           25             guidance <= 10                    exceeds guidance
AFM04  periods in flood          0.2%           guidance <= 1.0%                  within guidance
AFM05  flood episodes            1              2026-11-04 10:00-10:40, 54 alarms
AFM06  top-10 share              22.3%          guidance <= 5.0%                  exceeds guidance
AFM07  chattering tags           1              DEMO-PT-101.HI (3 episodes)       exceeds guidance
AFM08  stale alarms (max/day)    1              guidance <= 5                     within guidance
AFM09  standing alarms (max)     4              guidance <= 10  mean 1.5          within guidance
AFM10  priority mix % L/M/H      77.9/13.9/8.2  targets 80/15/5 +-10              within guidance
AFM11  unacknowledged at end     58

console AREA-2   window 7.0 days   annunciations 774
AFM01  rate per hour             4.6            guidance <= 6 (max 12)            within guidance
AFM02  average per 10 min        0.8
AFM03  peak per 10 min           6              guidance <= 10                    within guidance
AFM04  periods in flood          0.0%           guidance <= 1.0%                  within guidance
AFM05  flood episodes            0
AFM06  top-10 share              51.0%          guidance <= 5.0%                  exceeds guidance
AFM07  chattering tags           0                                                within guidance
AFM08  stale alarms (max/day)    0              guidance <= 5                     within guidance
AFM09  standing alarms (max)     12             guidance <= 10  mean 0.6          exceeds guidance
AFM10  priority mix % L/M/H      46.6/11.4/42.0 targets 80/15/5 +-10              exceeds guidance
AFM11  unacknowledged at end     16

data findings: 0 errors, 0 warnings, 1 info (run check for detail)
Metrics follow the style of public alarm management guidance. This is not a conformance assessment.
```

## Design notes

- Fixed periods. AFM03 and AFM04 use fixed 10-minute periods aligned to the clock in the log offset. They do not use sliding windows. Empty periods count. The window is `[start, end)`. By default it runs from midnight of the first event day to midnight after the last event day.
- Episode rule. A flood episode starts at the first period with 10 or more annunciations. It ends at the end of the first later period with fewer than 5. Periods with 5 to 9 inside an episode extend it. The closing period is part of the episode.
- ACK does not end the active state. Only RTN ends it. An ACT while the tag is active is ALG002 and is not counted.
- Chatter. A window of 60 s that holds 3 or more annunciations of one tag is a chatter episode. Overlapping windows merge.
- Stale. A tag is stale after more than 24 h active. Time runs to the RTN or to the window end.
- Standing. The tool counts active tags at each whole hour. An RTN at the snapshot second counts as inactive.
- Top-10 share. The synthetic sample has only 60 background tags per console. The top 10 of 60 tags always hold at least 16.7% of the background annunciations. So AFM06 exceeds on both sample consoles.
- Sample generator. `tools/gen_samples.py` uses `random.Random(2026)` and writes the same files every run.

## Limits

- No shelving, suppression, or out-of-service states.
- The tool assumes every tag is inactive at the first timestamp of the log.
- All timestamps move to the offset of the first valid row. Use one offset per file.
- Acknowledgement time is not measured. AFM11 is a count only.
- The tool does not give root cause, setpoint advice, or priority advice.
- No live HMI or historian connection. CSV files only.
- Statuses compare numbers with thresholds. They are not a conformance assessment.

## References

- ANSI/ISA-18.2-2016, Management of Alarm Systems for the Process Industries.
- IEC 62682:2022, Edition 2.0 (EN IEC 62682:2023 is the European adoption).
- EEMUA Publication 191, Alarm Systems, Third Edition.

The tool uses only numbers and short term names from these documents.

All data is synthetic.

## License

MIT. See [LICENSE](LICENSE).
