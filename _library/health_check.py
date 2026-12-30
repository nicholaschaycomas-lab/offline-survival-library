"""Yearly health check: finds damaged or missing library files before you need them.

Run it once a year with "Yearly Health Check.cmd". It only reads; it changes and deletes nothing
except writing its report. Uses only Python's own parts, so it works on any computer with Python.

What it checks:
  1. Every .zim book against the checksum stored inside it (no outside list needed).
  2. Every other library file (PDFs, recovery kit, the AI program) against fingerprints saved earlier.
  3. Every AI model file against the fingerprint in its own name.
  4. Every search index file, with the database's own quick check.
  5. That 40 test questions still find the right pages.
  6. The disk's own health report, and free space.
"""
import datetime, hashlib, json, os, re, sqlite3, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent            # ...\Survival Library\_library
LIB = HERE.parent
AI = LIB / "_ai"
# Where Ollama keeps its models: the OLLAMA_MODELS setting if there is one, or its usual folder
MODELS = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models") / "blobs"
FINGERPRINTS = HERE / "fingerprints.json"
REPORTS = HERE / "health reports"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(HERE))

lines, bad = [], []


def say(text=""):
    print(text, flush=True); lines.append(text)


def problem(text):
    bad.append(text); say("  PROBLEM: " + text)


def digest(path, algo, stop=None, note=""):
    h, done, size = hashlib.new(algo), 0, stop if stop is not None else path.stat().st_size
    began = last = time.time()
    with open(path, "rb") as f:
        while done < size:
            block = f.read(min(16 << 20, size - done))
            if not block: break
            h.update(block); done += len(block)
            if size > 2 << 30 and time.time() - last > 30:
                last = time.time(); print(f"    {note}{path.name}: {done / size:.0%}", flush=True)
    return h.hexdigest()


def others():
    """Library files other than .zim books and the index, plus the AI program."""
    skip_dirs = {"_library", "_ai", "_duplicates", ".git", ".claude", "Kiwix", "__pycache__"}
    for p in LIB.rglob("*"):
        if p.is_file() and p.suffix.lower() not in (".zim", ".part") and p.name != "Last Health Check.txt" and not (set(p.relative_to(LIB).parts[:-1]) & skip_dirs):
            yield p
    for p in AI.glob("*.py"):
        yield p


def name(p):
    return str(p.relative_to(LIB)) if p.is_relative_to(LIB) else str(p)


def save():
    """Fingerprint the files that have no checksum of their own. Run after adding or changing files."""
    marks = {}
    for p in others():
        marks[name(p)] = {"size": p.stat().st_size, "sha256": digest(p, "sha256")}
    FINGERPRINTS.write_text(json.dumps(marks, indent=0, sort_keys=True), encoding="utf-8")
    print(f"Saved fingerprints of {len(marks)} files to {FINGERPRINTS}.")


def check():
    began = time.time()
    say(f"SURVIVAL LIBRARY HEALTH CHECK, {datetime.datetime.now():%B %d, %Y %I:%M %p}")
    say(f"Library: {LIB}")
    from zimread import Zim

    say("\n1. Kiwix books (.zim), against the checksum inside each one")
    zims = sorted(LIB.rglob("*.zim"))
    for i, p in enumerate(zims, 1):
        try:
            z = Zim(p); pos = z.checksum_pos; z.close()
            with open(p, "rb") as f:
                f.seek(pos); stored = f.read(16).hex()
            ok = digest(p, "md5", stop=pos, note=f"[{i}/{len(zims)}] ") == stored
        except Exception as e:
            ok = False
        say(f"  {'ok     ' if ok else 'DAMAGED'} {p.name}")
        if not ok: problem(f"{name(p)} is damaged. Copy it again from a backup, or download it again.")

    say("\n2. Other library files and the AI program, against saved fingerprints")
    if not FINGERPRINTS.exists():
        problem("No fingerprints were saved yet, so these files could not be checked. Run: health_check.py --save")
    else:
        marks = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))
        now = {name(p): p for p in others()}
        good = 0
        for n, m in sorted(marks.items()):
            p = now.get(n)
            if p is None: problem(f"{n} is missing."); continue
            if p.stat().st_size != m["size"] or digest(p, "sha256") != m["sha256"]:
                problem(f"{n} has changed or is damaged. If nobody edited it on purpose, restore it from a backup.")
            else: good += 1
        new = sorted(set(now) - set(marks))
        say(f"  {good} of {len(marks)} files unchanged.")
        if new: say(f"  {len(new)} new file(s) since the fingerprints were saved (not a problem): " + ", ".join(new[:8]) + (" ..." if len(new) > 8 else ""))

    say("\n3. AI model files, against the fingerprint in each file's name")
    if not MODELS.exists():
        say("  No AI models found. Skipped.")
    else:
        blobs = [p for p in MODELS.glob("sha256-*") if not p.name.endswith("-partial")]
        good = 0
        for i, p in enumerate(blobs, 1):
            if digest(p, "sha256", note=f"[{i}/{len(blobs)}] ") == p.name[7:]: good += 1
            else: problem(f"AI model file {p.name} is damaged. The AI may fail; re-download the model when you have internet.")
        say(f"  {good} of {len(blobs)} model files good.")

    say("\n4. Search index files")
    for p in sorted((HERE / "books").glob("*.db")):
        try:
            with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as db:
                r = db.execute("PRAGMA quick_check").fetchone()[0]
        except Exception as e:
            r = str(e)
        if r != "ok": problem(f"Search index {p.name} is damaged ({r}). Rebuild it with update_index.py.")
    say(f"  Checked {len(list((HERE / 'books').glob('*.db')))} index files.")

    say("\n5. Test searches (40 questions with known answers)")
    r = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "search_check.py")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = r.stdout.strip().splitlines()
    for l in out:
        if l.startswith("MISS"): say("  " + l)
    say("  " + (out[-1] if out else "The search check did not run: " + r.stderr[-300:]))
    m = re.match(r"(\d+)/(\d+)", out[-1] if out else "")
    if not m or int(m[2]) - int(m[1]) > 2:
        problem("Searches are missing answers. If you installed only the essential set, a few misses are normal. Otherwise rebuild the index with update_index.py, then run this again.")

    say("\n6. The disk")
    try:
        ps = ("$p = Get-Partition -DriveLetter '%s' | Get-Disk | Get-PhysicalDisk; "
              "$r = $p | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue; "
              "'{0}|{1}|{2}|{3}|{4}' -f $p.FriendlyName, $p.HealthStatus, $r.Wear, $r.ReadErrorsUncorrected, $r.Temperature") % LIB.drive[0]
        info = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60).stdout.strip().split("|")
        disk, health, wear, errors, temp = (info + [""] * 5)[:5]
        say(f"  {disk}: Windows says {health or 'unknown'}." + (f" Worn {wear}%." if wear else "") + (f" Uncorrected read errors: {errors}." if errors else ""))
        if health and health != "Healthy": problem(f"Windows reports the disk as {health}. Copy the library to another disk now.")
        if wear and int(wear) >= 80: problem(f"The disk is {wear}% worn out. Plan to copy the library to a new disk.")
        if errors and int(errors) > 0: problem("The disk has had read errors it could not fix. Copy the library to another disk soon.")
    except Exception as e:
        say(f"  Could not read the disk's health ({e}).")
    import shutil
    u = shutil.disk_usage(LIB)
    say(f"  Free space: {u.free / 1e9:,.0f} GB of {u.total / 1e9:,.0f} GB.")
    if u.free < 20e9: problem("Less than 20 GB free. Searches and updates may fail.")

    say(f"\nRESULT: {'ALL GOOD' if not bad else str(len(bad)) + ' PROBLEM(S)'}. Took {(time.time() - began) / 60:.0f} minutes.")
    for b in bad: say("  - " + b)
    say("\nNext check: in about a year. Also run it after copying the library to a new disk.")
    REPORTS.mkdir(exist_ok=True)
    text = "\n".join(lines) + "\n"
    (REPORTS / f"Health check {datetime.date.today()}.txt").write_text(text, encoding="utf-8")
    (LIB / "Last Health Check.txt").write_text(text, encoding="utf-8")
    return not bad


if __name__ == "__main__":
    if "--save" in sys.argv: save()
    else: sys.exit(0 if check() else 1)
