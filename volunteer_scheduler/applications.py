"""Import FormAssembly applications, normalize preferences, and verify eligibility."""
import csv
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from formassembly import EXPERIENCE, PREFERENCE_HEADERS, load_aliases, repair_legacy_layout
from models import Volunteer, normalize


def classify_age(value, as_of):
    """Determine 18+ eligibility on a reference date; never infer missing DOBs.

    Excel dates and ISO or US month/day/year strings are supported, including
    common timestamps from CSV exports. A birthday
    must have occurred by the reference date (Feb 29 birthdays use March 1
    in non-leap years). Raw birth dates are not retained in volunteer objects.
    """
    if isinstance(value, datetime):
        dob = value.date()
    elif isinstance(value, date):
        dob = value
    elif isinstance(value, str) and value.strip():
        dob = None
        for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%Y-%m-%d %H:%M:%S',
                    '%Y-%m-%dT%H:%M:%S', '%m/%d/%Y %H:%M:%S',
                    '%m/%d/%Y %I:%M:%S %p', '%m/%d/%Y %I:%M %p'):
            try:
                dob = datetime.strptime(value.strip(), fmt).date()
                break
            except ValueError:
                continue
    else:
        dob = None
    if dob is None or dob > as_of:
        return 'unknown'
    age = as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))
    return 'adult' if age >= 18 else 'minor'


@contextmanager
def application_rows(path, sheet):
    """Yield raw rows from either format; close the input even on failure.

    CSV exports use UTF-8 (with or without a BOM), comma delimiters and
    standard CSV quoting. Newlines inside quoted fields are handled by csv.
    Only XLSX files use the worksheet argument.
    """
    path = Path(path)
    extension = path.suffix.casefold()
    if extension == '.csv':
        try:
            with path.open(encoding='utf-8-sig', newline='') as handle:
                yield csv.reader(handle, strict=True)
        except UnicodeDecodeError as exc:
            raise ValueError('CSV must be saved as UTF-8') from exc
        except csv.Error as exc:
            raise ValueError(f'Invalid CSV syntax: {exc}') from exc
    elif extension == '.xlsx':
        try:
            workbook = load_workbook(path, data_only=True, read_only=True)
        except (BadZipFile, InvalidFileException) as exc:
            raise ValueError('Invalid XLSX workbook; export as a real Excel file.') from exc
        try:
            if sheet not in workbook.sheetnames:
                raise ValueError(f'Worksheet not found: {sheet}. Use --sheet to select a tab.')
            ws = workbook[sheet]
            ws.reset_dimensions()
            yield ws.iter_rows(values_only=True)
        finally:
            workbook.close()
    else:
        raise ValueError(f'Unsupported input format: {extension or "(no extension)"}. Use .csv or .xlsx.')


def read_volunteers(path, sheet, config, use_existing_substitutes=False, as_of=None,
                    alias_map=None, allow_inferred_aliases=False):
    """Read either input format using shared validation and role classification.

    Historical Assigned Shift values are ignored unless explicitly requested.
    An imported substitute label is not proof of a volunteer's consent.
    """
    as_of = as_of if as_of is not None else date.today()
    aliases = None  # Load only if encoded choices are encountered.
    with application_rows(path, sheet) as rows:
        # FormAssembly CSV reports may start with an export title and help URL.
        # Skip only recognizable metadata, not arbitrary malformed header rows.
        header = next(rows, None)
        header_record = 1
        if Path(path).suffix.casefold() == '.csv':
            if (header and len(header) == 1 and
                    normalize(header[0]).startswith('export "') and
                    ' as of ' in normalize(header[0])):
                header = next(rows, None)
                header_record += 1
                if (header and len(header) == 1 and
                        'help.formassembly.com/help/export' in normalize(header[0])):
                    header = next(rows, None)
                    header_record += 1
        if not header or not any(normalize(v) for v in header):
            raise ValueError('Input must contain a header row')
        if header_record > 1:
            header, rows = repair_legacy_layout(header, rows)
        h = {}
        for i, value in enumerate(header):
            key = normalize(value)
            if not key:
                continue
            if key in h:
                raise ValueError(f'Duplicate column: {value}')
            h[key] = i
        def idx(label, required=True):
            result = h.get(normalize(label))
            if required and result is None:
                raise ValueError(f'Missing column: {label}')
            return result
        first,last = idx('First Name:'),idx('Last Name:')
        dob = idx('Date of Birth:')  # Required: absent column is an input error.
        preference_headers = PREFERENCE_HEADERS
        missing_preferences = [label for label in preference_headers if normalize(label) not in h]
        if missing_preferences and header_record > 1:
            raise ValueError('FormAssembly export is missing ranked preference headers: '
                             + ', '.join(missing_preferences) +
                             '. Re-export with all six preference labels and readable shift names. '
                             'Internal tfa_ choice IDs require a verified mapping; do not guess.')
        prefs = [idx(label) for label in preference_headers]
        exp = idx(EXPERIENCE, False)
        role = idx('Volunteer Type',False)
        assigned = idx('Assigned Shift',False)
        names = {normalize(s): s for s in config}
        result = []
        is_csv = Path(path).suffix.casefold() == '.csv'
        unlabeled = [i for i, label in enumerate(header) if not normalize(label)]
        for rownum,row in enumerate(rows, header_record + 1):
            # Record numbers include the header, not physical CSV line numbers.
            if any(normalize(v) for v in row[len(header):]):
                raise ValueError(f'Record {rownum} has values beyond the header columns')
            # CSV records must match their schema. Excel staff workbooks may
            # contain unlabeled helper columns and trailing formatted cells.
            if is_csv and any(normalize(v) for v in row):
                if len(row) != len(header):
                    raise ValueError(f'Record {rownum} has {len(row)} fields; expected {len(header)}')
                if any(normalize(row[i]) for i in unlabeled):
                    raise ValueError(f'Record {rownum} has data under an empty header')

            def get(i):
                return row[i] if i is not None and i < len(row) else None

            # Keep incomplete records for staff review if scheduling fields
            # contain data, even when the name and preferences are missing.
            has_application_data = any(
                normalize(get(i)) for i in (first, last, exp, role, assigned, *prefs)
            )
            birth_value = get(dob)
            # Some staff templates contain a formula-only footer in the DOB
            # column. It is not a submitted application. Keep actual incomplete
            # applications for review, including a record with only a DOB.
            template_formula = (not is_csv and isinstance(birth_value, str)
                                and birth_value.startswith('='))
            if is_csv:
                # A CSV export contains response records, not worksheet footers.
                if not any(normalize(value) for value in row):
                    continue
            elif not has_application_data and (not normalize(birth_value) or template_formula):
                continue
            name=' '.join(str(get(i)).strip() for i in (first,last) if get(i) is not None and str(get(i)).strip())
            v=Volunteer(rownum,name or '(missing name)',{})
            v.age_status = classify_age(get(dob), as_of)
            if v.age_status == 'minor':
                v.notes.append('Under 18 on eligibility date; ineligible')
            elif v.age_status != 'adult':
                v.notes.append('Missing or invalid birth date; verify age before volunteering')
            if not normalize(get(first)) or not normalize(get(last)):
                v.notes.append('Missing first or last name; manual review required')
            v.experience={'yes':'returning','no':'new'}.get(normalize(get(exp)),'unknown')
            if v.experience == 'unknown':
                v.notes.append('Experience unspecified; not counted as returning')
            explicit=normalize(get(role))
            legacy=normalize(get(assigned))=='substitute'
            if explicit in ('substitute','substitute-only','substitute only'):
                v.role='substitute'
                v.role_source='Staff-recorded substitute request'
            elif explicit in ('weekly','weekly volunteer'):
                v.role='weekly'
                v.role_source='Staff-confirmed weekly'
            elif explicit:
                v.role='review'
                v.notes.append('Unrecognized Volunteer Type')
            elif legacy and use_existing_substitutes:
                v.role='substitute'
                v.role_source='Historical substitute label (origin unverified)'
                v.notes.append('Historical substitute label; confirm whether requested or waitlisted')
            elif legacy:
                v.notes.append('Historical substitute label ignored for fresh scheduling')
            for rank,i in enumerate(prefs,1):
                value=normalize(get(i))
                if value.startswith('tfa_'):
                    if aliases is None:
                        aliases = load_aliases(alias_map)
                    item = aliases.get((rank, value))
                    if item is None:
                        raise ValueError(f'Record {rownum}: encoded FormAssembly choice in preference #{rank} ({value}) has no mapping; supply a verified alias map')
                    if not item['verified']:
                        if not allow_inferred_aliases:
                            raise ValueError(f'Record {rownum}: encoded FormAssembly choice in preference #{rank} ({value}) is inferred, not verified; confirm the map or use --allow-inferred-aliases for a draft only')
                        v.notes.append(f'Inferred alias for preference #{rank} ({value}); verify before use')
                    value = normalize(item['shift'])
                    if value not in names:
                        raise ValueError(f'Record {rownum}: alias maps to an unconfigured shift: {item["shift"]}')
                if value in names:
                    # A repeated shift keeps its best (earliest) rank.
                    v.preferences.setdefault(names[value], rank)
                elif value:
                    v.notes.append(f'Unrecognized preference #{rank}; not used')
            if not v.preferences and v.role != 'substitute':
                v.notes.append('No recognized ranked availability')
            result.append(v)
        counts=Counter(normalize(v.name) for v in result)
        for v in result:
            if counts[normalize(v.name)] > 1:
                v.notes.append('Duplicate name; verify identity before assigning')
        return result
