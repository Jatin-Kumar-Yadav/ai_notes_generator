"""Prepare display equations for Markdown renderers."""

import re


# Skip fenced code. Only normalize math with a closing delimiter before the
# next blank line or heading, so normalization leaves unrelated prose intact.
BLOCKS = re.compile(
    r"(?P<code>^[ \t]{0,3}(?P<fence>~{3,}|`{3,})[^\n]*\n"
    r"[\s\S]*?(?:^[ \t]{0,3}(?P=fence)[ \t]*$|\Z))"
    r"|^(?P<indent>[ \t]{0,3})\$\$(?!\$)(?P<math>"
    r"(?:(?!\$\$)[^\n])*"
    r"(?:\n(?![ \t]*(?:$|#{1,6}[ \t]))(?:(?!\$\$)[^\n])*)*"
    r")\$\$[ \t]*$",
    re.MULTILINE,
)


def normalize_display_math(markdown):
    def normalize(match):
        if match["code"] is not None:
            return match[0]
        indent = match["indent"]
        lines = match["math"].strip("\n ").split("\n")
        body = "\n".join(indent + line.strip() for line in lines)
        return f"{indent}$$\n{body}\n{indent}$$"

    return BLOCKS.sub(normalize, markdown)
