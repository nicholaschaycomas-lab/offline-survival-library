# Looking after the library

Commands are for PowerShell, in the library folder. `python` below means `.\_ai\.venv\Scripts\python.exe -X utf8`.

## Once a year

Plug in and double-click **Yearly Health Check**. It reads every book and compares it with its checksum, checks the other files against saved fingerprints, tests the index, runs 40 test searches and reads the disk's health. It changes nothing. The report is `Last Health Check.txt`.

The 40 searches were written for the full set. With a smaller one some will miss, and the check then reports a problem with searches: that alone is not damage. Compare the number with last year's.

After you add or edit files on purpose, save new fingerprints: `python _library\health_check.py --save`

## Adding books

1. Put the `.zim` or `.pdf` file in the main folder. There are more books at https://library.kiwix.org.
2. Close Kiwix. Run **Organize New Files**, then **Update Library Index**.

A new `.zim` that no rule covers still gets indexed. To choose its folder, add part of its name to `FOLDERS` in `_library\organize.py`. To set its topic, trust and description, add it to `KNOWN` in `_library\update_index.py`. PDFs that belong together as one book are listed in `_library\pdf_books.py`.

`get-libraries.ps1` skips a book you already have, even if a newer edition is out. To get the newer one, move the old file out of the library folder first, run the download, and then index. In searches the newer edition replaces the older one.

## Scanned books

Some books are pictures of pages. They open in Kiwix, but the search knows only their titles. `_library\CATALOG.md` lists them. To read their text in, which is slow but needed only once:

```powershell
.\_ai\.venv\Scripts\python.exe -m pip install -r _ai\requirements-ocr.txt
.\_ai\.venv\Scripts\python.exe -X utf8 _library\ocr_scans.py
```

Then run **Update Library Index** again. The first line needs the internet.

## The checked answers

`CONTRADICTIONS - Which Source to Trust.md` is ranked above everything else in searches. If you edit it, keep the layout of each topic: the programs read the lines that begin **Use this**, **Why**, **Trust in this library** and **Checked against**. Then run `python _library\make_pages.py` and **Update Library Index**.

The guide people read is `_library\guide.html`. `make_pages.py` copies it to the main folder.

## If something breaks

- **A damaged index file:** delete that one `.db` file from `_library\books` and run **Update Library Index**. The rest keeps working meanwhile.
- **A damaged book:** restore it from your second copy, or move it away and download it again.
- **The programs stop working,** or you moved to another computer: run **Set Up This Computer**, or **Set Up Without Internet** in `Recovery Kit`.
- **Files sorted wrongly:** `python _library\organize.py --undo`

## Settings

| Setting (environment variable) | What it does |
|---|---|
| `SURVIVAL_LOW_POWER=1` | Searches skip the three largest books unless the others have no good answer |
| `SURVIVAL_LIBRARY` | Where the AI looks for the library, if not in the folder above `_ai` |
| `OLLAMA_SERVER` | Another address for Ollama. The default is `http://127.0.0.1:11434` |
