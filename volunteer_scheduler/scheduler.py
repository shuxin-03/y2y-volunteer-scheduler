"""Generate a draft Y2Y weekly volunteer schedule from CSV or Excel applications."""
import argparse
from datetime import date
from pathlib import Path

# Re-export the original public functions so existing scripts and tests still work.
from applications import application_rows, classify_age, read_volunteers
from config import read_config
from models import Volunteer, identity_ok, normalize, reserved, target
from optimizer import optimize, validate
from reporting import safe, write_schedule


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', help='FormAssembly export (.csv or .xlsx)')
    parser.add_argument('--sheet', default='Contact(FormAssembly)',
                        help='Input worksheet name (XLSX only; ignored for CSV)')
    parser.add_argument('--config', default=str(Path(__file__).with_name('shifts.json')))
    parser.add_argument('--output', default='generated_schedule.xlsx')
    parser.add_argument('--as-of', type=date.fromisoformat, default=date.today(),
                        help='Age eligibility reference date (YYYY-MM-DD; default: local run date)')
    parser.add_argument('--no-returning-priority', action='store_true')
    parser.add_argument('--use-existing-substitutes', action='store_true',
                        help='Import historical substitute labels as unverified roster entries')
    parser.add_argument('--alias-map', help='JSON file of rank-specific FormAssembly aliases')
    parser.add_argument('--allow-inferred-aliases', action='store_true',
                        help='DRAFT ONLY: use inferred historical aliases; verify before distributing')
    args = parser.parse_args()
    # Protect the input and configuration from accidental overwrites.
    output = Path(args.output).resolve()
    protected = [Path(args.input), Path(args.config),
                 Path(args.alias_map) if args.alias_map else Path(__file__).with_name('formassembly_aliases.json')]
    if output.suffix.casefold() != '.xlsx':
        parser.error('Output must have an .xlsx extension')
    if output in [path.resolve() for path in protected]:
        parser.error('Output must differ from input and configuration files')
    try:
        config = read_config(args.config)
        volunteers = read_volunteers(
            args.input, args.sheet, config, args.use_existing_substitutes,
            as_of=args.as_of, alias_map=args.alias_map,
            allow_inferred_aliases=args.allow_inferred_aliases,
        )
        if any(n.startswith('Inferred alias') for v in volunteers for n in v.notes):
            print('WARNING: DRAFT ONLY - inferred FormAssembly aliases require staff verification.')
        assignments = optimize(volunteers, config, prioritize_returning=not args.no_returning_priority)
        counts = write_schedule(
            args.output, volunteers, config, assignments,
            prioritize_returning=not args.no_returning_priority, as_of=args.as_of,
        )
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    print(dict(counts))
    print(f'Wrote {args.output}')


if __name__ == '__main__':
    main()
