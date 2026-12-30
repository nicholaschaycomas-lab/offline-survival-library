# Recovery Kit

Use this to set up the library's programs on another Windows computer, or on this one again, **with no internet**.

1. Connect the disk with the library to the computer. The drive letter does not matter.
2. Double-click **Set Up Without Internet** in this folder. Wait for "The programs are ready".
3. Go back to the main folder and use the library as before.

It works only after **Set Up This Computer** has been run once with internet, because that fills this folder with the installers for Python and Ollama and the Python packages. None of those are in the repository.

The AI models come along only if you set up with `-ModelsHere` (see [SETUP.md](../docs/SETUP.md)). Otherwise they are on the first computer's drive C, and a new computer needs the internet to get them. The searches and Kiwix work without them.

Try this on a second computer while you still have a working one.
