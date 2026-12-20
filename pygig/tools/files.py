"""File tools: read, write, edit, list, find and search files, and move them to the Recycle Bin.

All paths are relative to the project folder (the folder Pygig was started in), and
any path leading outside it is refused. Each function returns text for the model;
failures raise exceptions, which the agent loop turns into "Error: ..." results.
"""

import fnmatch
import os
import platform
from pathlib import Path

import docx                    # python-docx
from pypdf import PdfReader
from send2trash import send2trash

project_folder = Path.cwd()   # set by the chat to the folder Pygig was started in
MAX_CHARACTERS = 50000        # longest text read_file returns
MAX_RESULTS = 100             # most lines find_files and search_files return

# Folders never searched: they hold tools' files, not the user's work.
SKIP_FOLDERS = [".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", ".pygig"]

# File types search_files skips because they are not plain text.
NOT_TEXT = [".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".png", ".jpg", ".jpeg", ".gif", ".exe", ".dll", ".pyc"]


def safe_path(path):
    """Resolve path inside the project folder; raise ValueError if it leads outside."""
    root = project_folder.resolve()
    full = (root / path).resolve()          # resolves "..", "." and links before the check
    if full != root and root not in full.parents:
        raise ValueError(f"{path} is outside the project folder.")
    return full


def read_file(path):
    """Return the text of a text, PDF or Word (.docx) file."""
    full = safe_path(path)
    if not full.exists():
        raise FileNotFoundError(f"{path} does not exist.")
    if full.is_dir():
        raise IsADirectoryError(f"{path} is a folder. Use list_files to see what is in it.")

    ending = full.suffix.lower()
    if ending == ".pdf":
        text = read_pdf(full)
    elif ending == ".docx":
        text = read_word(full)
    elif ending == ".doc":
        raise ValueError(f"{path} is an old Word file (.doc). Save it as .docx in Word first.")
    else:
        text = full.read_text(encoding="utf-8", errors="replace")   # invalid bytes become U+FFFD
    if len(text) > MAX_CHARACTERS:
        text = text[:MAX_CHARACTERS] + f"\n[... cut: only the first {MAX_CHARACTERS} characters are shown]"
    return text


def read_pdf(full):
    """Text of a PDF, page by page; scanned pages contain no extractable text."""
    reader = PdfReader(str(full))
    parts = []
    number = 0
    found_text = False
    for page in reader.pages:
        number = number + 1
        page_text = page.extract_text() or ""
        if page_text.strip() != "":
            found_text = True
        parts.append(f"--- page {number} ---\n{page_text}")
    if not found_text:
        return "(No text found in this PDF. It may be scanned pages, which are pictures, not text.)"
    return "\n".join(parts)


def read_word(full):
    """Text of a .docx file: its paragraphs, then its tables with cells joined by " | "."""
    document = docx.Document(str(full))
    lines = []
    for paragraph in document.paragraphs:
        lines.append(paragraph.text)
    for table in document.tables:
        lines.append("")
        for row in table.rows:
            cells = []
            for cell in row.cells:
                cells.append(cell.text.strip())
            lines.append(" | ".join(cells))
    return "\n".join(lines)


def write_file(path, content):
    """Create a file or replace its whole content, creating missing folders."""
    full = safe_path(path)
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {path}."


def edit_file(path, old_text, new_text):
    """Replace old_text with new_text; old_text must occur exactly once, so the edit is unambiguous."""
    full = safe_path(path)
    if not full.exists():
        raise FileNotFoundError(f"{path} does not exist.")
    text = full.read_text(encoding="utf-8")
    count = text.count(old_text)
    if count == 0:
        raise ValueError(f"old_text was not found in {path}. Read the file first and copy the text exactly.")
    if count > 1:
        raise ValueError(f"old_text appears {count} times in {path}. Include more of the text around it, "
                         "so it appears only once.")
    full.write_text(text.replace(old_text, new_text), encoding="utf-8")
    return f"Edited {path}."


def list_files(path="."):
    """Names in a folder, sorted, one per line; folder names end with "/"."""
    full = safe_path(path)
    if not full.is_dir():
        raise NotADirectoryError(f"{path} is not a folder.")
    names = []
    for item in full.iterdir():
        if item.is_dir():
            names.append(item.name + "/")
        else:
            names.append(item.name)
    if len(names) == 0:
        return "(empty folder)"
    names.sort()
    return "\n".join(names)


def all_files(start):
    """All files below start, sorted, skipping SKIP_FOLDERS and symbolic links."""
    found = []
    for folder, subfolders, names in os.walk(start):
        # Removing a name from subfolders stops os.walk from descending into it.
        for skip in SKIP_FOLDERS:
            if skip in subfolders:
                subfolders.remove(skip)
        for name in names:
            full = Path(folder) / name
            if not full.is_symlink():          # a link could lead outside the project folder
                found.append(full)
    found.sort()
    return found


def relative(full):
    """Path relative to the project folder, with "/" on every system, e.g. "reports/q3.pdf"."""
    return full.relative_to(project_folder.resolve()).as_posix()


def find_files(pattern, path="."):
    """Find files whose name or relative path matches pattern, in all subfolders.

    Examples: "*.pdf" (every PDF), "report*" (names starting with "report"),
    "reports/*.docx" (Word files under reports). Returns one path per line.
    """
    start = safe_path(path)
    if not start.is_dir():
        raise NotADirectoryError(f"{path} is not a folder.")
    matches = []
    for full in all_files(start):
        name = full.name
        rel = relative(full)
        if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(rel, pattern):
            matches.append(rel)
    if len(matches) == 0:
        return f"No files match {pattern}."
    if len(matches) > MAX_RESULTS:
        return "\n".join(matches[:MAX_RESULTS]) + f"\n[... {len(matches) - MAX_RESULTS} more not shown]"
    return "\n".join(matches)


def search_files(text, path="."):
    """Find lines containing text (case-insensitive) in the text files below path.

    Returns one match per line: "file:line number: line".
    """
    start = safe_path(path)
    if not start.is_dir():
        raise NotADirectoryError(f"{path} is not a folder.")
    wanted = text.lower()
    matches = []
    for full in all_files(start):
        if full.suffix.lower() in NOT_TEXT:
            continue
        if full.stat().st_size > 1000000:           # skip files over 1 MB
            continue
        content = full.read_bytes()
        if b"\0" in content[:1000]:                 # a zero byte marks a binary file
            continue
        lines = content.decode("utf-8", errors="replace").splitlines()
        number = 0
        for line in lines:
            number = number + 1
            if wanted in line.lower():
                matches.append(f"{relative(full)}:{number}: {line.strip()[:200]}")
    if len(matches) == 0:
        return f"No lines contain {text}."
    if len(matches) > MAX_RESULTS:
        return "\n".join(matches[:MAX_RESULTS]) + f"\n[... {len(matches) - MAX_RESULTS} more not shown]"
    return "\n".join(matches)


def move_to_trash(path):
    """Move a file or folder of the project folder to the Recycle Bin (Trash on macOS and
    Linux), where the user can restore it. Nothing is ever deleted for good."""
    if (project_folder / path).is_symlink():
        raise ValueError(f"{path} is a link. Links are not moved, so the place it points to stays safe.")
    full = safe_path(path)
    if full == project_folder.resolve():
        raise ValueError("The project folder itself cannot be moved to the " + trash_name() + ".")
    if not full.exists():
        raise FileNotFoundError(f"{path} does not exist.")
    summary = trash_summary(path)
    send2trash(str(full))
    return f"Moved {path} ({summary}) to the {trash_name()}. It can be restored from there."


def trash_summary(path):
    """A short description of what would be moved: "file, 2 KB" or "folder with 12 files"."""
    full = safe_path(path)
    if full.is_dir():
        count = 0
        for folder, subfolders, names in os.walk(full):
            count = count + len(names)
        if count == 1:
            return "folder with 1 file"
        return f"folder with {count} files"
    size = full.stat().st_size
    if size < 1024:
        return f"file, {size} bytes"
    return f"file, {round(size / 1024)} KB"


def trash_name():
    """What the system calls its bin for deleted files."""
    if platform.system() == "Windows":
        return "Recycle Bin"
    return "Trash"
