"""Create the staff review workbook from validated assignments."""
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from models import identity_ok, reserved, target
from optimizer import validate


def safe(value):
    if isinstance(value,str) and value.startswith(('=','+','-','@')): return "'"+value
    return value


def write_schedule(path, volunteers, config, assignments, experience_target=1,
                   prioritize_returning=True, as_of=None):
    """Export assignments, separate substitute/waitlist rosters and coverage audit."""
    validate(volunteers, config, assignments)
    as_of = as_of if as_of is not None else date.today()
    wb = Workbook()
    schedule = wb.active
    schedule.title = 'Shift Schedule'
    max_capacity = max((r['capacity'] for r in config.values()), default=7)
    schedule.append(['Shift'] + [f'Volunteer {i}' for i in range(1, max_capacity+1)])
    audit = wb.create_sheet('Assignment Review')
    audit.append(['Source row','Volunteer','Experience','Role','Assigned shift',
                  'Preference rank','Status','Status source','Review notes','Age eligibility'])
    subs = wb.create_sheet('Substitute Roster')
    subs.append(['Source row','Volunteer','Experience','Ranked availability','Status source','Review notes'])
    wait = wb.create_sheet('Waitlist')
    wait.append(['Source row','Volunteer','Experience','Ranked availability','Next action','Review notes'])
    age_review = wb.create_sheet('Age Eligibility Review')
    age_review.append(['Source row','Volunteer','Age eligibility','Next action'])
    coverage = wb.create_sheet('Coverage')
    coverage.append(['Shift','Capacity','Partner seats (unconfirmed)','Weekly assigned',
                     'Regular vacancies','Returning assigned','Experience target','Experience shortfall','Experience priority'])
    partners = wb.create_sheet('Partner Reservations')
    partners.append(['Shift','Partner group','Seats','Status'])
    summary = wb.create_sheet('Run Summary')
    summary.append(['Metric','Value'])
    by_shift, ranks, statuses = defaultdict(list), Counter(), Counter()
    tier_deficit, tier_targets, tier_met = Counter(), Counter(), Counter()
    for v in volunteers:
        s = assignments.get(v.row)
        availability = ', '.join(f'{r}: {sh}' for sh,r in sorted(v.preferences.items(),key=lambda p:p[1])) or 'Not specified'
        notes = '; '.join(v.notes)
        if s:
            status = 'Assigned'
            by_shift[s].append(v)
            ranks[v.preferences[s]] += 1
        elif v.age_status == 'minor':
            status = 'Ineligible - under 18'
            age_review.append([v.row,safe(v.name),v.age_status,'Do not place or offer substitute shifts'])
        elif v.age_status != 'adult':
            status = 'Age verification required'
            age_review.append([v.row,safe(v.name),v.age_status,'Verify age before any volunteer placement'])
        elif not identity_ok(v) or v.role == 'review':
            status = 'Manual review'
        elif v.role == 'substitute':
            status = 'Historical substitute - verify' if v.role_source.startswith('Historical') else 'Requested substitute'
            subs.append([v.row,safe(v.name),v.experience,availability,v.role_source,notes])
        else:
            # A valid unplaced weekly applicant belongs on the waitlist, even
            # when preferences are missing. Do not assume consent or availability.
            status = 'Waitlisted'
            action = 'Offer substitute option; confirm availability' if v.preferences else 'Verify availability; offer substitute option'
            wait.append([v.row,safe(v.name),v.experience,availability,action,notes])
        statuses[status] += 1
        audit.append([v.row,safe(v.name),v.experience,v.role,s,v.preferences.get(s),status,v.role_source,notes,v.age_status])
    previous = None
    for s,r in config.items():
        day = s.split()[0]
        if previous and day != previous:
            schedule.append([None])
        previous = day
        people = sorted(by_shift[s],key=lambda v:(v.preferences[s],v.name.casefold()))
        groups = r.get('partners',{'Unspecified partner':reserved(r)})
        labels = []
        for group,num in groups.items():
            if num:
                partners.append([s,safe(group),num,'Reserved - roster not verified'])
                labels += [safe(f'RESERVED: {group}')]*num
        vacancies = r['capacity'] - reserved(r) - len(people)
        schedule.append([s]+[safe(v.name) for v in people]+labels+['TO FILL']*vacancies)
        for cell in schedule[schedule.max_row][1:]:
            if cell.value is None:
                continue
            color = 'FCE8B2' if cell.value == 'TO FILL' else 'DFE5EE' if str(cell.value).startswith('RESERVED:') else 'E7F2E7'
            cell.fill = PatternFill('solid',fgColor=color)
        ret = sum(v.experience == 'returning' for v in people)
        t = target(r,experience_target)
        deficit = max(0,t-ret)
        tier = r.get('experience_priority',1)
        tier_deficit[tier] += deficit
        tier_targets[tier] += t
        tier_met[tier] += int(deficit == 0)
        coverage.append([s,r['capacity'],reserved(r),len(people),vacancies,ret,t,deficit,tier])
        if deficit:
            coverage.cell(coverage.max_row,8).fill = PatternFill('solid',fgColor='FCE8B2')
    metrics = [('Input records',len(volunteers)),*statuses.items(),
               ('Returning weekly assigned',sum(v.experience=='returning' and v.row in assignments for v in volunteers)),
               ('Total experience shortfall',sum(tier_deficit.values())),
               ('Unconfirmed partner seats',sum(reserved(r) for r in config.values())),
               ('Regular vacancies',sum(r['capacity']-reserved(r)-len(by_shift[s]) for s,r in config.items())),
               *[(f'Preference #{i}',ranks[i]) for i in range(1,7)]]
    for tier in sorted(tier_targets):
        metrics.extend([(f'Tier {tier} target seats',tier_targets[tier]),(f'Tier {tier} shortfall',tier_deficit[tier]),(f'Tier {tier} shifts meeting target',tier_met[tier])])
    metrics.extend([('Returning priority enabled',str(prioritize_returning)),
                    ('Age eligibility date',as_of.isoformat()),
                    ('Minimum age',18),
                    ('Alias verification', 'DRAFT ONLY - inferred FormAssembly aliases require verification' if any(n.startswith('Inferred alias') for v in volunteers for n in v.notes) else 'No inferred aliases used'),
                    ('Age policy','Only verified adults may enter weekly, waitlist or substitute rosters; minors are ineligible, unknown ages held for review.'),
                    ('Policy','Maximize placements; minimize experience shortfall by priority tier; maximize returning placements; minimize preference rank.'),
                    ('Partner policy','Reserved seats are not confirmed staffing and do not count toward experience.'),
                    ('Substitute policy','Waitlisted applicants are offered substitute shifts; consent and actual availability must be confirmed.'),
                    ('Source','Input FormAssembly CSV or XLSX export; user-specified scheduling policy; provisional capacities inferred from original schedule.')])
    for k,v in metrics:
        summary.append([k,v])
    layouts = [(schedule,[27]+[27]*max_capacity),(audit,[13,28,16,15,26,16,32,48,78,20]),
               (subs,[13,28,16,75,48,75]),(wait,[13,28,16,75,54,75]),
               (age_review,[13,28,20,58]),
               (coverage,[27,13,23,17,17,20,19,20,19]),(partners,[27,30,12,38]),(summary,[40,110])]
    for ws,widths in layouts:
        ws.freeze_panes = 'B2' if ws == schedule else 'A2'
        ws.sheet_view.showGridLines = False
        for c in ws[1]:
            c.fill = PatternFill('solid',fgColor='214E42')
            c.font = Font(bold=True,color='FFFFFF')
            c.alignment = Alignment(wrap_text=True,vertical='center')
        ws.row_dimensions[1].height = 32
        for i,w in enumerate(widths,1):
            ws.column_dimensions[get_column_letter(i)].width = w
        if ws not in (schedule,summary):
            ws.auto_filter.ref = ws.dimensions
    # Force text cells to remain text, including user-provided formula-like
    # values. Write atomically so a failed export cannot corrupt an old draft.
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.data_type == 'f':
                    cell.data_type = 's'
    destination = Path(path)
    temp_path = None
    try:
        with NamedTemporaryFile(dir=destination.parent, suffix='.xlsx', delete=False) as temp:
            temp_path = Path(temp.name)
        wb.save(temp_path)
        temp_path.replace(destination)
    finally:
        wb.close()
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return statuses


