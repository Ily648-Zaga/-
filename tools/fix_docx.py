"""Give every bookmark in word/document.xml a unique id (docx-js reuses id=1)."""
import re
import sys
import zipfile

src, dst = sys.argv[1], sys.argv[2]
zin = zipfile.ZipFile(src)
xml = zin.read("word/document.xml").decode("utf-8")

counter = 0
current = None


def repl(m):
    global counter, current
    if m.group(1) == "Start":
        counter += 1
        current = counter
        return re.sub(r'w:id="\d+"', f'w:id="{counter}"', m.group(0))
    return re.sub(r'w:id="\d+"', f'w:id="{current}"', m.group(0))


xml = re.sub(r"<w:bookmark(Start|End)\b[^>]*/>", repl, xml)


def add_line_rule(x):
    # explicit lineRule="auto": without it some readers treat w:line as an exact height and clip images
    return re.sub(r'<w:spacing\b(?![^>]*w:lineRule)([^>]*\bw:line="\d+"[^>]*)/>', r'<w:spacing\1 w:lineRule="auto"/>', x)


xml = add_line_rule(xml)

with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        if item.filename.endswith("/"):
            continue
        if item.filename == "word/document.xml":
            data = xml.encode("utf-8")
        elif item.filename in ("word/styles.xml", "word/numbering.xml"):
            data = add_line_rule(zin.read(item.filename).decode("utf-8")).encode("utf-8")
        else:
            data = zin.read(item.filename)
        zout.writestr(item, data)
print("bookmarks renumbered:", counter)
