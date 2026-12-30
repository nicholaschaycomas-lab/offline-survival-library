# Offline Survival Library

A library of practical knowledge that works with no internet and no power grid: medicine, water, food, farming, building, repair, radio, science and maps. It runs on one Windows laptop. You can ask it questions in plain words, search it, or open the books themselves.

This repository holds the **instructions, lists and programs**. It does not hold the books. Your computer downloads those from the places that publish them, then builds its own search index.

> This is reference information, not medical advice. If phones work, call for help first. The AI is small and can mix up amounts: go by the books' own words, which it always shows first. Never take a medicine dose from the AI's summary.

## The easy way: let Claude set it up

You need the [Claude desktop app](https://claude.com/download) and a paid Claude plan, because Claude Code is not in the free plan.

1. Download this repository. Either click **Code > Download ZIP** above and unzip it, or run `git clone`. Put it where you want the finished library to live, on a disk with enough room, such as `D:\Survival Library`.
2. Open the Claude desktop app, go to the **Code** tab, and choose that folder.
3. Paste this:

   > Read CLAUDE.md and set up this library on my computer. Ask me what you need to know first.

Claude will ask how much you want to download and which area you want maps for, then do the rest with you. After setup, nothing here needs Claude or the internet.

## The other way: do it yourself

Follow [docs/SETUP.md](docs/SETUP.md). It is about six steps, mostly waiting for downloads.

## What you need

- Windows 10 (version 1809 or later) or Windows 11, 64-bit.
- Room on a disk. Leave another 20 GB free on top of this.

| Set | Books | Search index | What you get |
|---|---|---|---|
| essential | 15 GB | 2 GB | Medicine, water, food, farming, repair and emergency guides |
| standard | 58 GB | 12 GB | Adds textbooks, Army manuals, iFixit, village technology and more |
| full | 518 GB | 28 GB | Adds Wikipedia, about 12,000 old books on trades and farming, and Project Gutenberg |

- About 15 GB more for the AI and other programs. The AI goes on drive C unless you choose otherwise. You can leave it out: the searches work without it.
- An NVIDIA graphics card helps the AI a lot but is not required. On a laptop with a GTX 1060, an answer took 25 to 40 seconds with the careful AI and about 5 with the fast one.

You can start with the essential set and add more later. Everything already downloaded is kept.

## What is in this repository

| Path | What it is |
|---|---|
| `CLAUDE.md` | Setup steps for Claude to follow |
| `docs/` | [Setup](docs/SETUP.md), [maps](docs/MAPS.md), [upkeep](docs/MAINTENANCE.md), and [the list of every source](docs/WHAT-IS-IN-IT.md) |
| `CONTRADICTIONS - Which Source to Trust.md` | 42 topics where the books disagree (bleach doses, snakebite, canning and more), with checked answers |
| `Set Up This Computer.cmd`, `setup.ps1` | Installs the programs |
| `_library/` | The download, sorting, indexing, search and health-check programs, and the lists of sources |
| `_ai/` | The question-and-answer program |
| `10 Maps/` | The offline map viewer |
| `Recovery Kit/` | Set everything up again later with no internet |

The other `.cmd` files are what you double-click once it is set up.

## Good to know

- The books belong to their publishers. Some may be freely copied and some may not. Keep the downloaded books and the search index, which contains their text, to yourself. The `.gitignore` file keeps them out of Git.
- Programs and data by others in this repository are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
- Installing on a second computer has not been tried yet. If a step fails, show Claude the message.
