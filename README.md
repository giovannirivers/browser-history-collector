# Browser History Collector

A small Windows desktop tool for incident response. It collects Chrome or Edge history from a remote computer for a chosen time range, shows it in a table and exports it to CSV.

It helps answer questions that come up when investigating an alert:

- Did someone visit a known malicious or phishing site?
- Which pages were visited around the time of a suspicious download?
- What was open in the browser just before the alert?

**This tool is for security investigations, not for spying on people or monitoring them.** It collects one user's history from one computer for a time range you choose. It doesn't run in the background or watch browsing live.

![Browser History Collector showing Edge history collected from a demo profile](docs/screenshot.png)

## How it works

1. Copies the browser's `History` database over the `C$` share to a temporary folder.
2. Queries the copy, never the live file.
3. Deletes the temporary copy when the query finishes.

Two details affect whether the results are right:

- **Recent visits.** SQLite databases can keep new activity in a separate `-wal` file. If there is a `History-wal` file, the tool copies it too and lets SQLite merge it. If it can't be copied, the log says that recent visits may be missing.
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
- The end time is exact to the minute, so an end of `23:59` leaves out visits made during that last minute.
- The database is copied while the browser may be writing to it, so an occasional copy may need to be repeated.
- This is a triage tool, not a forensic acquisition tool. It does not hash or preserve evidence.
- Page titles and URLs in the CSV come from websites. Treat them as untrusted when opening the file in a spreadsheet.

## Testing status

I tested earlier versions of this tool, and tested this version on a single Windows virtual machine by collecting from `localhost`.

The unit tests use a made-up database to cover recent visits in the `-wal` file, time filtering and input checks:

```
python -m unittest discover tests
```

Checked on Windows with this version:

- [x] Collection from Edge while the browser is open
- [x] Collection from Chrome
- [x] The results match the browser's own history page
- [x] CSV export
- [x] A wrong computer name shows a clear error message

Not tested yet with this version:

- [ ] The error message when access is denied
- [ ] Collection from a separate computer over the network

## Authorized use

Browsing history is sensitive personal data. Use this only for investigations you are authorized to carry out, collect only the time range you need, and handle the exports under your organization's privacy rules.

## How this was built

Built with AI assistance. I defined the problem, requirements and workflow, and used AI to help write the code.

## License

[MIT](LICENSE)
