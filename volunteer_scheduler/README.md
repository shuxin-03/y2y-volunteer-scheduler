# Volunteer Scheduler

A Python tool for Y2Y volunteer directors that turns weekly volunteer applications into a draft Excel shift schedule. It balances availability, staffing capacity, partner reservations, returning-volunteer experience, and ranked preferences using mixed-integer optimization. No API key, AI model, or paid service is required.

**Start here if you are a new volunteer director.** Read the steps below; you do not need to edit Python code for normal scheduling. The project contains fictional practice data only. Keep real volunteer data private.

## 1. Set up once

Install [Python](https://www.python.org/downloads/) (3.11 or 3.13 recommended) and [VS Code](https://code.visualstudio.com/). Open the `volunteer_scheduler` folder in VS Code, then choose **Terminal > New Terminal**. Run these commands one at a time on macOS/Linux:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scheduler.py example_input.csv --as-of 2027-01-25
python -m unittest -v
```

On Windows, create the environment with `py -m venv .venv`, then in PowerShell use `.venv\Scripts\Activate.ps1` (or `.venv\Scripts\activate.bat` in Command Prompt). If PowerShell blocks activation, use `.venv\Scripts\python.exe` instead of `python` in the remaining commands.

The sample produces `generated_schedule.xlsx` in the current directory. The sample CSV and XLSX are equivalent and fictional. The date is a practice cutoff. The test suite should finish with `OK`. If you start another terminal, activate the existing `.venv` again; there is no need to recreate it.

## 2. Prepare each semester's data

- In FormAssembly, filter to **completed responses for the intended application cycle**, excluding test submissions. Download a UTF-8, comma-separated CSV. The filename can be anything. An XLSX workbook also works; its default worksheet is `Contact(FormAssembly)` (override with `--sheet`).
- Keep real files **outside the GitHub repository**, e.g. in an approved staff-only folder. Do not upload original exports or generated schedules to GitHub, even if the repository is private without organizational approval.
- Check the headers: `First Name:`, `Last Name:`, `Date of Birth:`, and `First preference availability:` through `Sixth preference availability:` (all six required). Include `Have you ever been a weekly volunteer at Y2Y before?` for experience; an absent/blank answer is treated as unknown, not returning.
- All applicants are weekly by default. When someone explicitly requests substitute-only status, add a staff column `Volunteer Type` and enter `Substitute`. Leave other rows blank or use `Weekly`. Do not copy previous assignments or waitlist outcomes as confirmed substitute requests.
- Review any commitment conflicts, incomplete applications, partner lists and onboarding requirements separately. The tool does not interpret free-text conflicts or decide acceptance beyond its coded eligibility rules.

See [FormAssembly troubleshooting](docs/FORMASSEMBLY.md) for exports containing old field IDs, changed column layouts or encoded shift labels.

## 3. Confirm the scheduling policy

Open `shifts.json` in VS Code. Change values only; JSON uses double quotes and does not allow comments or trailing commas. For example:

```json
"Monday Evening": {
  "capacity": 6,
  "partners": {"4Boston": 3},
  "experience_target": 1,
  "experience_priority": 2
}
```

`capacity` is the total maximum, including partner seats. In this example, three regular applicants can be assigned. `experience_target` is a soft goal for returning regular volunteers. `experience_priority` determines the order in which goals are optimized (smaller number first).

| Shift type | Returning target | Priority tier |
|---|---:|---:|
| Breakfast | 2 | 1 |
| Dinner | 2 | 1 |
| Evening | 1 | 2 |
| Overnight | 1 | 3 |

Current reservations are three 4Boston seats on each Monday, Tuesday and Wednesday evening, and two HMS/HSDM seats on Thursday evening. Partner placeholders are not confirmed people and never count toward experience. Confirm all capacities (originally inferred from the Fall 2026 schedule), partner commitments, and the overnight target of one before each cycle. Remove or change reservations in the configuration only after staff approval.

The solver never violates availability, regular capacity, age eligibility or confirmed substitute status. It assigns at most one shift per applicant, then optimizes these goals in order, preserving each preceding optimum:

1. Maximize total weekly placements.
2. Minimize missing returning-volunteer seats for breakfast and dinner together.
3. Minimize missing returning-volunteer seats for evening.
4. Minimize missing returning-volunteer seats for overnight.
5. Maximize returning-volunteer placements.
6. Minimize the sum of assigned preference ranks.

Experience goals are soft: a missed target is reported, not an error. The objective measures the sum of missing seats within a tier, not the count of shifts meeting the target. Returning volunteers get priority for placement, not an automatic first choice. Equivalent optimal schedules can differ.

## 4. Run the tool

Use the actual date by which volunteers must be 18 (not necessarily today's date). This example uses January 25, 2027, the planned Spring 2027 start in the form at the time of development. Confirm the cutoff for your cycle.

```sh
source .venv/bin/activate
python scheduler.py "../private/Applications.csv" --as-of 2027-01-25 --output "../private/draft.xlsx"
```

Replace paths and dates with your own; make sure the output folder exists. Quote filenames containing spaces. The default output is `generated_schedule.xlsx`. Output is always XLSX; rerunning with the same output name replaces the old draft only after a successful write. The input is never edited. Use a different output name if you want to retain earlier drafts.

For XLSX input with a different worksheet:

```sh
python scheduler.py "../private/Applications.xlsx" --sheet "Responses" --as-of 2027-01-25
```

`python scheduler.py --help` lists all options. Omitting `--as-of` uses the local run date, which may be wrong for future or historical scheduling. Always specify it for real data.

## 5. Review the eight output tabs before assigning shifts

| Sheet | What to check |
|---|---|
| Run Summary | Record counts, eligibility date, preference ranks, inferred-alias warning, experience totals |
| Age Eligibility Review | Minors are excluded; verify missing or invalid birth dates before any placement |
| Assignment Review | One status per imported record; review duplicate/missing names, unfamiliar preferences, and other notes |
| Shift Schedule | Draft weekly assignments; `TO FILL` means vacant, `RESERVED:` means unconfirmed partner seat |
| Coverage | Regular vacancies and returning-volunteer shortfalls |
| Partner Reservations | Confirm actual partner names, ages, attendance and training separately |
| Waitlist | Unplaced eligible applicants; offer substitute option, do not assume consent |
| Substitute Roster | Confirmed staff-recorded requests or explicitly imported unverified historical labels |

Applicants must be at least 18 on the eligibility date. Missing, invalid, or future dates of birth are held for review. The tool accepts Excel date cells and four-digit-year ISO/US dates and common timestamps; ambiguous formats (including two-digit years) require verification. DOBs are not copied to the output. For Feb 29 birthdays in non-leap years the conservative cutoff is March 1; confirm this convention with Y2Y. Age checks depend on the accuracy of the reported date, not independent identity verification.

Do not send the staff workbook to all applicants. Confirm identities, availability, partner rosters, training and administrative requirements before communicating individual placements. No emails are sent automatically. After the cycle, retain files only in approved storage under Y2Y's data retention rules.

## Troubleshooting

| Message or issue | What to do |
|---|---|
| `command not found` or `ModuleNotFoundError` | Activate `.venv` and install requirements again |
| `No such file or directory` | Run `pwd` and `ls`; use the exact quoted path |
| `Missing column` / duplicate header | Export all required questions; compare the header with `example_input.csv` |
| Wrong worksheet | Use `--sheet "Actual tab name"` (XLSX only) |
| Extra columns, invalid CSV or unknown alias | Re-export; see [FormAssembly guide](docs/FORMASSEMBLY.md). Do not guess shift IDs |
| Invalid configuration | Check JSON punctuation, capacity, partner counts, and exact option names |
| Experience shortfall or vacancies | Inspect Coverage; recruit/reconfirm availability, do not manually force unsafe assignments |
| Output cannot be written | Close the workbook in Excel, verify the folder exists and you have write access |

## For future maintainers

- [Developer guide](docs/DEVELOPMENT.md): code layout, optimizer explanation, testing and safe changes.
- [FormAssembly guide](docs/FORMASSEMBLY.md): current and legacy exports, verified alias mapping, historical recovery.
- [Handoff checklist](docs/HANDOFF.md): repeatable semester workflow and approval checks.

This is a tested prototype, not an independently certified scheduling or compliance system. It does not implement email/API/LLM integrations, individual partner roster import, overflow, locked assignments, automatic onboarding checks, or unique-ID-based applicant deduplication. It holds ambiguous names for manual review. XML is not a supported scheduler input. See the developer guide for remaining limitations.
