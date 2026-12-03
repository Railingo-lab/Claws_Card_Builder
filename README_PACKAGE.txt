Card Blank Builder (Claude's), self-contained package, 2026-12-03.

Please read README.md in this folder. It covers what the tool is, how to install
and run it, the folder layout, what it outputs, how types.json and the masks work,
and troubleshooting.

Quick start:
  pip install -r requirements.txt
  Then, on Windows, double-click CardStudio\tools\blank_builder\Blank Builder.bat
  Or, from the CardStudio folder:
    python tools\blank_builder\blank_builder.py

Output goes to CardStudio\exports\_REVIEW\ (review only). It never writes into
the live blanks or cards.json. Samuel approves blanks before they go live.
