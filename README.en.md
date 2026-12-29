# Fatawa Encyclopedia for Linux

[النسخة العربية](README.md)

**By Khaled Alsharqaawy**

**Tested on:** Ubuntu 26.

A Linux program with a GTK3 interface that lets you search and read fatwas from two sources: **Islam Question and Answer** and **Ibn Baz fatwas**. The whole index is inside the program (56,035 fatwas: 31,902 from Islam Question and Answer and 24,133 from Ibn Baz), and the answer itself is fetched from the site when you open the fatwa, or from a copy saved on your machine if you downloaded it for offline use.

The program is made for the Orca screen reader: the whole interface is right to left, every element has a readable name, and every action is announced in the status bar.

## Source and faithful transmission

- **Islam Question and Answer**: the fatwas come from [islamqa.info](https://islamqa.info/ar), and the answer is fetched from the fatwa page when it is opened.
- **Ibn Baz fatwas**: the fatwas come from [binbaz.org.sa](https://binbaz.org.sa/), and every fatwa has its original link stored in the index.

The fatwas are taken from their sources as they are, with no modification and no editing of the text, for faithfulness in transmission. The program shows with every fatwa the source's name, its original link and its date (when available in the page), and records the name of the site it came from.

The two sites themselves are not affiliated with the program, and the content belongs to its owners. The Ibn Baz site states in its notice that the content is for personal use only and that republishing or sharing it is not allowed, and the program shows that notice the first time you choose the Ibn Baz source. That is why the full answer is never stored or shipped with the program: the program fetches the text from the site at display time, and the saved copy (if you chose to save it) stays on your machine.

The index inside the program holds **only the question titles, the links and the categories**; there are no answer texts.

## License

There is no licence written in the program's files, so there is no LICENSE file in the repository: **all rights reserved to its author**. The code is by Khaled Alsharqaawy.

## Requirements

- Python 3 (present by default on Ubuntu).
- The interface libraries: `python3-gi`, `gir1.2-gtk-3.0` and `gir1.2-atk-1.0` (present on any Ubuntu with a desktop).
- Internet for online mode and for downloading for offline use. Offline mode works without internet.
- A GNOME, Cinnamon, MATE or XFCE desktop, so the global launch shortcut can register itself.

## Installation

Unpack the zip, enter the folder and run:

```
bash install.sh
```

One command, **without sudo**. What it does:

1. Checks that the interface libraries are present. If any is missing it prints the `apt` command to install them and stops.
2. Copies the files into `~/.local/share/Fatawa`.
3. Creates the run command `~/.local/bin/fatawa` and links it into `~/.local/bin`.
4. Creates an entry in the application menu: `~/.local/share/applications/fatawa.desktop`, named "Fatawa Encyclopedia".
5. Tries to register the global launch shortcut **Ctrl+Shift+F3** according to the desktop (GNOME, Cinnamon, MATE or XFCE). If it cannot, it tells you to set it by hand in the keyboard settings on the command `~/.local/share/Fatawa/fatawa`.
6. Prints at the end that the installation is done, and the command to run.

If a message says `~/.local/bin` is not in your `PATH`, run the program by its full path `~/.local/bin/fatawa`, or add the folder to `PATH`.

## Running

```
fatawa
```

Or from the application menu: "Fatawa Encyclopedia", or with the shortcut **Ctrl+Shift+F3** if it was registered.

## Shortcuts

### In the main window

| Key | Function |
| --- | --- |
| `F1` | Full help |
| `F2` | Switch mode: online / offline |
| `F3` | Search |
| `F4` | Favourites |
| `F5` | Assistant: ask in plain words |
| `F6` | Download sections for offline use |
| `F7` | Manage my own questions (questions and categories) |
| `F8` | Switch source: Islam Question and Answer, then Ibn Baz fatwas, then both together |
| `F9` | Diagnosis (the last 40 lines of the in-memory diagnosis log) |
| `Ctrl+H` | History: the last fatwas you opened |
| `Ctrl+D` | Fatwa of the day |
| `Ctrl+G` | Jump to the question-number field |
| `Ctrl+Q` | Quit |
| `Ctrl+Shift+F3` | Launch the program from anywhere (if it was registered during installation) |

### In the sections and questions list

| Key | Function |
| --- | --- |
| The digits `0` to `9` | Type a question number to jump to it inside the current list |
| `Enter` | Open the question or activate the focused element, or jump to the number you typed |
| `PageDown` | Next page (100 items per page) |
| `PageUp` | Previous page |
| `Backspace` or `Esc` | Go back one level (from a section upwards, and from the results to the list) |
| `F` | Add the current question to the favourites or remove it |

### In the question-number field

| Key | Function |
| --- | --- |
| `Enter` | Open the question by its global number (from 1 to the last fatwa in the index) |
| `Backspace` with the field empty | Back to the list |
| `Down` | Back to the list |

### In the fatwa window

| Key | Function |
| --- | --- |
| `Tab` | Move between the buttons |
| `Backspace` or `Esc` | Close the fatwa and go back to the list |

### In the download-sections window

| Key | Function |
| --- | --- |
| `Space` | Select or deselect the section |
| `Backspace` | Close the window |

## How you move around the program

The main screen has, at the top: the source, the mode (online/offline), and the question-number field. Below it is a list, in order: favourites, download sections for offline, search, the assistant, manage my own questions, history, fatwa of the day, settings and font size, and then the main sections (creed, worship, transactions, family law, morals and manners, the Quran and its sciences, hadith and its sciences, principles of jurisprudence, general fatwas, and so on), each with the number of its questions beside it.

- `Enter` on any section takes you inside it, and `Backspace` takes you back one step.
- Each page holds 100 items, and `PageDown` and `PageUp` move between pages.
- In the "my own questions" section you find two sections built automatically from the fatwa titles: "Judiciary" and "New juristic issues and contemporary matters".

## Online and offline

- **Online** (the default): you open any fatwa and the program fetches its text from the site. The fatwas are not stored on their own.
- **Offline** (`F2`): shows only the fatwas saved on your machine, and tells you how many there are.
- **Download for offline** (`F6`): you select sections with Space, and it tells you the number of questions, their approximate size and the expected time (about 200 fatwas per minute). The download runs on three threads and stops by itself at once if the site replies with 403 or 429; you can stop it and continue later, and what was already downloaded is not downloaded again.
- Downloading full text for search: the search window has an option that downloads the full text of the missing fatwas in the first search scope, so the search covers the question and the answer, not only the titles.

The saved fatwas and sections are stored in `~/.local/share/Fatawa/store`, each fatwa in its own compressed file.

## Search and the assistant

- **`F3` search**: you type part of the question's title or text. You choose where to search (all fatwas, the current section, what is saved on the machine only, my own questions) and how to search (every word must appear, or order by relevance). If there is no result with all the words, the program orders by relevance and tells you it did so.
- **`F5` assistant**: you type your question in plain words, and it ranks the closest fatwas for you. The assistant ranks results from the index; **it does not invent an answer of its own**.
- Arabic search ignores diacritics, treats alef, hamza, ta marbuta and ya alike, converts Arabic-Indic digits, drops stop words, and applies light stemming.
- In offline mode the search runs on what is saved only, and the scope says so.

## My own questions

`F7` manages your own questions: you add a question with a category, a question text and an answer, edit it, delete it, add a category or rename or delete one, and export your questions to a file. Your questions are saved on your machine only, in `~/.local/share/Fatawa/custom.json`, and appear in the "my own questions" section. Your questions are not added to the favourites, because they are already saved with you.

## The fatwa window

When you open a fatwa you find its full text, and below it the buttons:

| Button | Function |
| --- | --- |
| Question number | Tells you the question's number in the section and its global number in the index |
| My note | You write a note on the fatwa, and it appears at its end every time you open it |
| Export to a file | Saves the fatwa in a text file in `~/Documents/موسوعة الفتاوى - تصدير` |
| Copy the fatwa | Copies the text to the clipboard |
| Show in the browser | Opens the fatwa's page in the browser (needs internet) |
| Add to favourites / remove from favourites | Adds the question's title and link to the favourites, or removes it |
| Save for offline / delete the saved copy | Saves the fatwa's text on the machine so it opens offline, or deletes it |
| Previous fatwa / next fatwa | Moves between the section's fatwas without going back to the list |
| Edit my question / delete my question | In my own questions only |
| Close | Closes the fatwa |

The history keeps the last 200 fatwas you opened, and the fatwa of the day changes every day and stays fixed through the day. The settings include the fatwa font size (11 to 28).

## Diagnosis

```
fatawa --selftest
```

It prints in the terminal: the desktop and the session, the number of fatwas and sections and the time the index took to load, the state of GTK3, the number of fatwas saved on the machine, and a connection test to the site (it fetches a fatwa and tells you the character count and the time).

Inside the program `F9` shows the last 40 lines of the diagnosis log. That log is in memory only; the program writes no log files to disk.

Other commands:

- `fatawa --shortcut` prints the registered launch shortcut.
- `fatawa --register` re-registers the launch shortcut (it accepts another key as an argument, such as `fatawa --register "<Primary><Shift>F3"`).

## Privacy

Nothing of yours is sent anywhere except to the fatwa sites themselves when a fatwa is fetched. There is no analytics and no tracking. Everything is stored on your machine:

- `~/.local/share/Fatawa`: the files, the saved fatwas, the favourites, the history, the notes and your questions.
- `~/.config/fatawa`: the launch-shortcut settings.
- `~/Documents/موسوعة الفتاوى - تصدير`: the fatwas you exported.

## Removal

```
rm -rf ~/.local/share/Fatawa
rm -f ~/.local/bin/fatawa
rm -f ~/.local/share/applications/fatawa.desktop
rm -rf ~/.config/fatawa
```

And if the Ctrl+Shift+F3 shortcut was registered, remove it from the desktop's keyboard settings. And if you want to delete the fatwas you exported: `rm -rf ~/Documents/"موسوعة الفتاوى - تصدير"`.

## Notes

- Online mode needs the internet, and if the site replies with an error or changes the shape of its page, the program tells you with a clear message, and if there is a saved copy on your machine it shows that instead.
- The global launch shortcut depends on the desktop, and if it was not registered the program runs normally and you can register it by hand.
- The original `README.txt` file is kept as it is for reference, and the program's folder in the zip is named `fatawa-linux`.
- Code by Khaled Alsharqaawy, all rights reserved to its author.
