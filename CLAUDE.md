# Instructions for Claude

This folder is an offline survival library for one Windows computer. **The folder this file is in is the library itself**: books, index and programs all live here. Your job is usually one of two things: set it up, or look after it. The owner may not be a programmer, so use plain words.

## First, find out where things stand

Setup may be half finished from an earlier session. Before doing anything, check:

- `_ai\.venv\Scripts\python.exe` exists: the programs are set up
- `.zim` files here or in the numbered folders: some books are downloaded. `.part` files are unfinished downloads
- `_library\books\*.db`: these books are indexed
- `10 Maps\Street map\street-map.pmtiles`: maps are done

## Ask before starting

1. **Is this folder where the library should stay?** It is easy to move now and slow later. If it is on a small drive C and there is a bigger disk, suggest that disk. Check free space with `Get-PSDrive -PSProvider FileSystem`.
2. **Which set?** essential (15 GB of books + 2 GB index), standard (58 + 12) or full (518 + 28). Recommend the largest that leaves 20 GB free after about 15 GB for programs. If unsure, essential: more can be added later.
3. **The AI too?** Recommend yes. Its files (about 8 GB, plus a few GB for Ollama itself) go to drive C by default. If C is short of room, or they want a copy of this folder to hold everything, use `-ModelsHere`. If they already use Ollama, warn that this setting moves where Ollama looks for **all** its models, so their existing ones would seem to vanish until the setting is changed back or the files are moved.
4. **Which area for maps?** A county or region name is enough. Work out the box yourself.

## Set it up

Run these from this folder in PowerShell. Every script is safe to run again and picks up where it stopped. Run long ones in the background, and keep the computer plugged in and awake.

1. Programs (installs Python and Ollama for this Windows user, after checking who signed them; downloads the AI models and Kiwix). Tell the owner what will be installed first.
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
   ```
   Options: `-NoAI`, `-ModelsHere`.
2. Books. Show the list first, then download.
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\_library\get-libraries.ps1 -Set essential -List
   powershell -NoProfile -ExecutionPolicy Bypass -File .\_library\get-libraries.ps1 -Set essential
   powershell -NoProfile -ExecutionPolicy Bypass -File .\_library\get-pdfs.ps1
   ```
   `_library\download.log` shows progress. If a PDF keeps failing, look for its new address on the publisher's own site and save it under the same name and folder. Do not get books from pirate sites.
   If a book is "NOT FOUND", it was probably renamed: look in the folder listing at `https://download.kiwix.org/zim/<kiwix_folder>/`, then correct `prefix` in `_library\sources\libraries.csv`.
3. Sort and index. Kiwix must be closed. Files changed in the last minute are skipped, so wait a minute after the last download.
   ```powershell
   .\_ai\.venv\Scripts\python.exe -X utf8 _library\organize.py --go
   .\_ai\.venv\Scripts\python.exe -X utf8 _library\update_index.py
   ```
   The full set took almost 7 hours to index on a 2017 laptop. Smaller sets take less.
4. Maps. The box is west,south,east,north in degrees. Use `--list` first to see sizes, and keep the topo area small: each sheet is about 40 MB. See `docs\MAPS.md`.
   ```powershell
   .\_ai\.venv\Scripts\python.exe -X utf8 _library\get_maps.py --name "Boulder" --bbox=-105.7,39.7,-104.8,40.3 --topo-bbox=-105.4,39.9,-105.1,40.1 --list
   ```
   The topographic sheets are also indexed as books, so run `update_index.py` again afterwards.
5. Check it.
   ```powershell
   .\_ai\.venv\Scripts\python.exe -X utf8 _library\search_check.py
   .\_ai\.venv\Scripts\python.exe -X utf8 _library\library_search.py "disinfect water bleach"
   .\_ai\.venv\Scripts\python.exe -X utf8 _ai\library_assistant.py "How many drops of bleach do I add to a gallon of clear water?"
   .\_ai\.venv\Scripts\python.exe -X utf8 _library\health_check.py --save
   ```
   The answer about bleach should agree with topic 1 of the contradictions file. The search check has 40 questions. It was written for the full set, so some misses are normal with a smaller one.
6. Finish with the owner. Have them double-click each launcher once **with Wi-Fi off**, open `00 START HERE - How to Use This Library.html`, and print it. Suggest a second copy of this folder on a disk kept unplugged.

## Rules

- Never delete, rename or edit a finished book file. `organize.py` may move them; `organize.py --undo` puts them back.
- Never commit or upload books, PDFs, maps or anything in `_library\books` or `_library\ocr`. Many are copyrighted, and the index contains their text. The `.gitignore` blocks them: do not work around it.
- Report what failed or was skipped. This library may be used when nothing can be looked up, so a quiet gap is worse than a known one.
- Do not change a dose, amount or time in the contradictions file from memory. Check the health or safety agency that the topic links to, and update its "Checked against" line.
- Everything must keep working offline. Do not add anything that needs the internet at run time.

## How it fits together

- `_library\library_search.py`: the search. Python's own parts only. `import library_search as s; s.search("disinfect water bleach", n=5); s.read("guide-water:10")`
- `_library\update_index.py`: makes one SQLite FTS5 file per source in `_library\books`. `KNOWN` holds each source's topic, trust weight and description.
- `_library\build_contradictions.py`: makes the checked answers searchable. `update_index.py` runs it.
- `_library\pdf_books.py`: says which PDFs belong to which book. `organize.py` holds the folder rules in `FOLDERS`.
- `_ai\library_assistant.py`: searches first, then gives the passages to the local model. It creates two Ollama entries, `library-assistant` (from `qwen3.5:4b`) and `library-fast` (from `gemma4:e2b-it-qat`).
- Adding sources and other upkeep: `docs\MAINTENANCE.md`.
