# FormAssembly exports and form maintenance

## Normal workflow (current form)

The Spring 2027 form, revision 80, was verified from the published HTML supplied on December 30, 2026. A current-form test CSV had aligned headers and human-readable preferences. The six field IDs are `tfa_547`, `tfa_576`, `tfa_606`, `tfa_635`, `tfa_665`, `tfa_694`; the choice IDs in `formassembly_aliases.json` are explicit, rank-specific mappings for all 168 choices. A field identifies the question; a choice identifies an answer. Do not infer an answer from a field ID.

Keep the existing questions and choices rather than deleting and recreating them. Update dates/wording in place; do not change a choice's meaning. Keep DOB required, validate its date format, and ensure the form's age instructions match Y2Y policy. Filter exports by application cycle and completion status. A hidden application-cycle field may help staff filter future reports; the scheduler does not currently filter cycles itself. Test an isolated submission and export after structural changes, taking care not to trigger real notifications or connectors.

A normal CSV is UTF-8 (BOM accepted), comma-separated, standard quoting, with headers in its first logical record or after the recognizable FormAssembly title/help-link preamble. Quoted newlines are supported. CSV source rows are logical record numbers, not physical lines. Blank rows are ignored; malformed or inconsistent nonblank records are rejected. XLSX supports the staff template's unlabeled helper columns. The parser never overwrites input files.

## Encoded choices

Most new exports contain readable shift names. If an export contains `tfa_` choice IDs, the tool decodes them by preference rank. The mapping is intentionally explicit rather than calculated from numerical ranges, so that a future reordered choice cannot silently produce the wrong shift. For example:

```json
{
  "1": {
    "tfa_548": {"shift": "Monday Breakfast", "verified": true}
  }
}
```

To add aliases, obtain the current published HTML (Chrome on Mac: Option+Command+U) or the Form Builder choice list. Check each dropdown ID and its option text, update the correct rank in `formassembly_aliases.json`, and run the tests. You may also provide a separate map with `--alias-map path/to/map.json`. Unknown IDs and wrong-rank IDs stop the run; an unverified ID stops the run unless the explicit draft-only flag is used.

## Historical exports (not needed for normal Spring 2027 scheduling)

The six Fall 2026 availability questions were deleted and recreated. Old answers were preserved as unknown fields in XML, and CSV exports inserted six values before the experience column without aligned headers. `formassembly.py` contains a narrow, tested adapter for the two observed layouts (missing preference headers or appended empty preference columns). It checks multiple row anchors, not just column counts, and rejects unexpected layouts. This compatibility path is isolated so it does not complicate normal current-form imports.

Older choice IDs starting at 29, 58, 116, 174, 232 and 290 were inferred from matching historical readable workbook preferences and ordering. They are **not independently verified**. A draft can be generated using:

```sh
python scheduler.py "../private/Fall applications.csv" --allow-inferred-aliases --as-of 2026-09-01 --output "../private/historical_draft.xlsx"
```

The date is illustrative. Every inferred value is flagged in Assignment Review and the Run Summary. Do not distribute assignments until the exact historical choice mappings are confirmed. The flag does not permit unknown IDs. Historical `Assigned Shift` labels are ignored by default; `--use-existing-substitutes` imports old substitute labels as unverified historical roster entries, not consent. Staff `Volunteer Type` takes precedence. These options are only for historical analysis and may be removed if Y2Y no longer needs it; keep tests in sync.

FormAssembly's [Export Troubleshooting](https://help.formassembly.com/help/340336-export-troubleshooting) discusses form revisions. Contact support if an export remains malformed. Do not restore a live form revision merely to fix a report without coordinating with staff. XML exports preserve field IDs, but XML is not accepted directly by this project and does not itself resolve missing old choice labels.
