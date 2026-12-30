# Setting it up yourself

Every step is safe to run again. If something stops, do the same step again and it carries on. Keep the computer plugged in, and set it not to sleep while it downloads (Settings > System > Power).

To open PowerShell in the library folder: open the folder in File Explorer, click the address bar, type `powershell` and press Enter.

## 1. Put this folder where the library will live

Pick the disk with the most room, for example `D:\Survival Library`. The finished library is this folder. The [README](../README.md#what-you-need) says how much room each set takes.

## 2. Install the programs

Double-click **Set Up This Computer**. If Windows shows a blue "Windows protected your PC" box, that is because the file came from the internet: click **More info**, then **Run anyway**.

It installs, only if missing:

- Python 3.12, from python.org, for your Windows user only
- Ollama, from ollama.com, and two AI models (about 8 GB)
- Kiwix, from kiwix.org, which opens the books. This goes in the `Kiwix` folder here

It keeps the installers in `Recovery Kit`, so that you can set up again with no internet. It checks that Python and Ollama are signed by their makers before running them.

Two choices, typed in PowerShell instead of double-clicking:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -NoAI
```

leaves out the AI. The searches still work.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -ModelsHere
```

keeps the AI models in this folder instead of on drive C. A copy of the folder then holds everything. If you already use Ollama, be aware that this changes where it looks for all its models.

## 3. Download the books

See what a set contains, and whether it fits:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\_library\get-libraries.ps1 -Set essential -List
```

Then download it. Use `essential`, `standard` or `full`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\_library\get-libraries.ps1 -Set essential
```

Then the PDF books (about 80 MB):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\_library\get-pdfs.ps1
```

At 100 megabits a second, 15 GB takes about 20 minutes, 58 GB about an hour and a half, and 518 GB about 12 hours. The book server is often slower than that.

## 4. Sort and index them

Wait a minute after the last download. Then double-click **Organize New Files**, and after it **Update Library Index**. The second one makes the books searchable. It can take from under an hour to most of a day, depending on the set and the computer.

## 5. Get maps of your area

See [MAPS.md](MAPS.md).

## 6. Check it, with the internet off

Turn off Wi-Fi, then:

1. Double-click **Search Library (no AI)** and type `disinfect water bleach`.
2. Double-click **Ask the Library (AI)** and ask "How many drops of bleach do I add to a gallon of clear water?" The answer should be 8 drops of 6% bleach.
3. Double-click **Open Kiwix (browse the books)**. The first time, open a `.zim` file from one of the numbered folders. If Kiwix will not start, run `vc_redist.x64.exe` from inside the `Kiwix` folder first.
4. Double-click **Open the Street Map** in `10 Maps`.
5. Open **00 START HERE - How to Use This Library** and print it.

Last, save a fingerprint of every file, so that the yearly check can spot damage:

```powershell
.\_ai\.venv\Scripts\python.exe -X utf8 _library\health_check.py --save
```

Then copy the whole folder to a second disk and keep that disk unplugged somewhere dry.

## If something goes wrong

| What you see | What to do |
|---|---|
| `NOT FOUND` for a book | The server renamed or removed it. The others are not affected. Look for it at https://library.kiwix.org |
| `NO ROOM` for a book | It would leave under 20 GB free. Make room, or choose a smaller set |
| A PDF keeps failing | Open the link it shows in a web browser and save the file under the name it shows |
| "Ollama did not start" | Open Ollama from the Start menu, then run setup again |
| "This is not set up yet" | Do step 2 again and read its last lines |
| Anything else | Open this folder in Claude Code and show it the message |
