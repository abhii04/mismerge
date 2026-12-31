# mismerge

Find out why rows failed to match in a pandas merge, before the missing values reach your results.

```python
import pandas as pd
import mismerge

cases = pd.read_csv("https://raw.githubusercontent.com/nytimes/covid-19-data/master/us-counties-recent.csv", dtype={"fips": str})
counties = pd.read_csv("https://raw.githubusercontent.com/CSSEGISandData/COVID-19/master/csse_covid_19_data/UID_ISO_FIPS_LookUp_Table.csv")

print(mismerge.explain(cases, counties, left_on="fips", right_on="FIPS"))
```

```
97,701  rows in the left table
 1,101  match
96,330  do not match, but the key is there, written differently
   270  have a key that is not in the right table
     0  have no key

Watch out: 1,101 of the matches have a missing value in the key. pandas joins missing to missing.

Written differently
    rows   keys  left     right    difference
  86,970  2,899  '10001'  10001.0  number or date against text
   9,360    312  '01001'  1001.0   number or date against text + leading zeros

Repairs
  type   96,330 rows need it  safe, right keys stay different
  zeros  9,360 rows need it   safe, right keys stay different

Apply the safe ones
  left['fips'] = mismerge.clean(left['fips'], ['type', 'zeros'])
  right['FIPS'] = mismerge.clean(right['FIPS'], ['type', 'zeros'])
  After this 97,431 of 97,701 rows match.

Not in the right table
  '02997'  (30 rows)
  '02998'  (30 rows)
  '69100'  (30 rows)
  '69110'  (30 rows)
  '69120'  (30 rows)
  and 4 more keys, see report.unmatched
```

It is for anyone who joins tables that come from different places: exports, spreadsheets, public data.

The usual way is `merge(..., indicator=True)` to see which rows missed, then strip and lowercase both
sides until more of them match. That does not tell you what was wrong, and it can make two keys equal
that were not, so rows get duplicated. mismerge gives the reason for each row and checks every repair
for that before it suggests it. This is a join on city names, from two public airport lists:

```
Written differently
  rows  keys  left                                 right                               difference
   253   241  'Sao Paulo'                          'São Paulo'                         accents
    66    66  'Fort Mcmurray'                      'Fort McMurray'                     letter case
    17    16  'Foz Do Iguacu'                      'Foz do Iguaçu'                     letter case + accents
     5     5  'Courtelary '                        'Courtelary'                        extra or unusual spaces
     1     1  'Vila Bela da Santissima Trindade '  'Vila Bela da Santíssima Trindade'  extra or unusual spaces + accents

Repairs
  spaces   6 rows need it    safe, right keys stay different; left keys become equal: 'Phoenix ' and 'Phoenix'
  case     83 rows need it   NOT SAFE, right keys become equal: "Alta Floresta D'Oeste" and "Alta Floresta d'Oeste", 143 more
  accents  271 rows need it  NOT SAFE, right keys become equal: 'Aarhus' and 'Åarhus', 196 more
```

## Install

```
pip install git+https://github.com/abhii04/mismerge
```

Python 3.10 or newer, pandas 2.2 or newer. It is not on PyPI.

## Use

`mismerge.explain(left, right, on=...)` takes the same key arguments as `pandas.merge`: `on`, or
`left_on` and `right_on`, with one column or a list. It changes nothing. In the
printed lines, `left` and `right` stand for the tables you passed. Print the result, or use:

- `report.unmatched`: every left row without a match, with the `reason`, the `partner` on the
  right that needs the fewest repairs, and how many `candidates` there were. When a repair is not safe for the whole column, the
  rows with one candidate can still be mapped from here.
- `report.matched`, `report.matched_after` and `report.rows`, for a check in a script.

`mismerge.clean(column, repairs)` returns the column with the named repairs applied:

| Repair | Makes these equal |
|---|---|
| `type` | `1001`, `1001.0` and `"1001"`; a date and `"2026-03-01"` |
| `invisible` | text with and without zero-width characters or a byte order mark |
| `spaces` | `"A1 "`, `"A1"`; non-breaking and double spaces |
| `decimal` | `"1001.0"` and `"1001"` |
| `zeros` | `"01001"` and `"1001"` |
| `unicode` | `é` as one character or as two |
| `punctuation` | curly and straight quotes, long and short dashes |
| `case` | `"DE"` and `"de"` |
| `accents` | `"São Paulo"` and `"Sao Paulo"` |

## How it works

Each key that has no match is fully repaired and looked up among the fully repaired keys of the right
table. If it is there, repairs are taken away one at a time, riskiest first, until only the ones that
pair needs are left. That is the reason you see. The repairs are then added up column by column, and
one that would make two right keys equal is left out.

The tests compare the counts with what pandas itself matches, before and after the repairs, on 150
pairs of small random tables.

## Limits

- It does not guess. A typo, an abbreviation or another name for the same thing ("UK", "United
  Kingdom") is listed as not in the right table. Use a fuzzy matcher for those.
- "Safe" means that right keys stay different. If two left keys become equal, the report says so and
  you decide. It cannot know whether `"007"` and `"7"` are the same thing in your data.
- One clash anywhere in the right table is enough to call a repair not safe, even if none of your
  rows touch it.
- It reads only year-first dates such as `2026-03-01`, not `01/03/2026`.
- It works on distinct keys in plain Python. 100,000 distinct keys on each side took 19 seconds on a
  busy laptop.

Built with AI agents. MIT licence.
