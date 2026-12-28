# Browser History Collector

A small Windows desktop tool for incident response. It collects Chrome or Edge history from a remote computer for a chosen time range, shows it in a table and exports it to CSV.

It helps answer a common triage question: which sites did this user visit just before the alert?

<!-- Add a screenshot here. Use made-up computer, user and site names. -->

## How it works

1. Copies the browser's `History` database over the `C$` share to a temporary folder.
2. Queries the copy, never the live file.
3. Deletes the temporary copy when the query finishes.

Two details affect whether the results are right:

- **Recent visits.** Browsers keep new activity in a separate `History-wal` file. The tool copies that file too and lets SQLite merge it. If it can't be copied, the log says that recent visits may be missing.
- **Time zones.** Chrome and Edge store visit times in UTC, counted from 1601. The tool treats the times you enter as local to **your** computer, converts them for the search, and shows results in the same local time.

## Requirements

- Windows with Python 3 (standard library only). The unit tests were run on Python 3.12.
- Admin access to the target computer's `C$` share

## Run it

```
python browser_history_collector.py
```

Enter the computer name, the user's profile folder name, the browser and the time range, then select **Run Collection**.

## Limitations

- Only the browser's `Default` profile is read. Extra profiles such as `Profile 1` are not.
- Deleted history and private browsing are not recovered.
- The database is copied while the browser may be writing to it, so an occasional copy may need to be repeated.
- This is a triage tool, not a forensic acquisition tool. It does not hash or preserve evidence.
- Page titles and URLs in the CSV come from websites. Treat them as untrusted when opening the file in a spreadsheet.

## Testing status

I tested earlier versions of this tool. This cleaned-up version still needs testing on Windows.

The unit tests use a made-up database to cover recent visits in the `-wal` file, time filtering and input checks:

```
python -m unittest discover tests
```

Still to be checked on Windows with this version:

- [ ] Collection from a test computer with Chrome, and with Edge, while the browser is open
- [ ] The results match the browser's own history page
- [ ] Error messages for a wrong computer name and for denied access
- [ ] CSV export

## Authorized use

Browsing history is sensitive personal data. Use this only for investigations you are authorized to carry out, and handle the exports under your organization's privacy rules.

## How this was built

Built with AI assistance. I defined the problem, requirements and workflow, and used AI to help write the code.

## License

[MIT](LICENSE)
