import re
from app.schemas.chunk import Block

def parse(path):
    text = path.read_text(encoding="utf-8-sig")
    blocks, lines = [], []
    section = None
    for line in text.splitlines():
        if re.match(r"^#{1,6}\s+", line):
            if lines:
                blocks.append(Block(content="\n".join(lines), section=section))
            lines = []
            section = line.lstrip("#").strip()
        lines.append(line)
    if lines:
        blocks.append(Block(content="\n".join(lines), section=section))
    return blocks
