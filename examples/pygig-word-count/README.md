# pygig-word-count

An example Pygig plugin. It adds:

- the tool `count_words`, which counts the words, lines and characters of a file in the project folder;
- the skill `word-report`, which uses that tool to report the length of every document.

Install it into the same Python environment as Pygig, from this folder:

```
pip install -e .
```

Then start `pygig` and type `/plugins`, `/tools` or `/skills` to see what it added.
Remove it with `pip uninstall pygig-word-count`.
