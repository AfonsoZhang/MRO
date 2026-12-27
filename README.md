# AAE 5103 Group Project

**Maintenance scheduling with a genetic algorithm**

Run [the paired comparison](compare_windows.py) to compare 80–90% and 90–100% of each maintenance interval under the same 20 person-hour daily limit. Every task is assigned once. This is a course experiment on a fixed spreadsheet, with no validation for use in actual aircraft maintenance.

> **Correction.** The archived [GA80%](GA80%25.ipynb) and [GA90%](GA90%25.ipynb) notebooks both constructed the 80–90% window. They also used opposite signs for the interval term, different generation counts and different penalties. Their saved plots and workbook are historical artifacts. Use the new script for a controlled comparison.

## Reproduce

```bash
git clone https://github.com/AfonsoZhang/MRO.git
cd MRO
python -m venv .venv
source .venv/bin/activate  # PowerShell on Windows uses .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python compare_windows.py --output run-1
```

The output directory must be new. The command exports one CSV for each window and seed, reads each CSV back and checks IDs, inclusive date bounds and total hours per day against the original workbook. Omit `--output` to print the summary without writing files.

## Results for the 1,110 tasks

Across three paired seeds, every schedule placed all 1,110 tasks inside its window. Each peaked at 20 hours, with zero days over the limit.

| Window | Mean interval use across tasks (range of three runs) | Active days | Objective (median) |
|---|---:|---:|---:|
| 80–90% | 89.3840–89.3997% | 234 | 18.970717 |
| 90–100% | 99.8169–99.8278% | 251 | 16.604673 |

The later window used 17 more calendar days with assigned work. Its lower objective is expected because the formula favors larger gaps. The two windows change the feasible dates. The comparison does not measure safety or economic benefit.

[Six measured runs](results/paired_windows.json) use Python 3.12, NumPy 2.3.5, pandas 2.3.3, openpyxl 3.1.5 and Numba 0.68.1, with seeds 2024, 2025 and 2026. The optimizer is heuristic. These results establish feasibility on the supplied inputs without proving global optimality.

### Shared method

- For an interval of D days, the inclusive gap is from ceil(D × lower / 100) through floor(D × upper / 100) days after Last. An empty window fails explicitly. There is no 200-day truncation.
- A chromosome contains one priority per task. Decode in ascending priority order, placing each task on the latest day with remaining capacity. A failed order gets infinite cost. A fraction of the initial population favors tighter windows.
- Minimize the sum of estimated task hours divided by assigned gap days. The daily limit is a hard constraint. Both windows use 64 individuals and 80 generations. Each generation retains 12 elites, introduces 6 immigrants and crosses the other individuals with a 70% probability of inheriting each elite gene.

## Original course files

- `Clean Data 2.xlsx` (Sheet1) is the shared input. The comparison reads ID, Last, interval_days and EstMH_hours.
- [Data cleaning](Data%20Cleaning.ipynb), [exploration](EDA.ipynb) and `Clean Data.xlsx` document the earlier workflow.
- The two GA notebooks, `Optimized_Schedule.xlsx` and the charts retain the original experiments. Running a legacy notebook can overwrite its original export. Use the paired command above for new results.

## Authors

AAE 5103 Group Project Team

## License

This project is for educational purposes (AAE 5103 course).
