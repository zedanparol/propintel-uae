# Import inbox

Put files downloaded from Dubai Data (or the DLD open-data portal) here, then run
`propintel ingest-inbox` (or `./scripts/dev.ps1 cli ingest-inbox` in Docker).

- Gzip-compressed CSV (`.csv.gz`) works as it is, and so does a gzip file the browser
  saved as `.csv`. Excel files must be `.xlsx`.
- Keep Dubai Data's file names. Numbered parts of one register
  (`transactions_..._0001.csv.gz`, `..._0002.csv.gz`) are imported together as one dataset
  version once parts 1 to N are all here, so download every part.
- Imported files move to `done/`. A file that is not imported stays here with a
  `.not-imported.txt` note saying why (unknown layout, missing part, damaged download, wrong
  source).

Nothing in this folder is committed to git. The full registers are several gigabytes, so keep
them out of OneDrive or other synced folders. `DATA_DIR` in `.env` moves the data for host commands only;
Docker always uses `./data`.
