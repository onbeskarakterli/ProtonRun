"""Validate repository-relative Markdown links and heading fragments."""

from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token

from scripts.architecture_metrics import physical_lines

MARKDOWN = MarkdownIt()
README_LIMIT = 150


def slug(text: str) -> str:
    return "".join(char for char in text.lower() if char.isalnum() or char in " _-").replace(
        " ", "-"
    )


def heading_ids(tokens: list[Token]) -> set[str]:
    headings: set[str] = set()
    counts: Counter[str] = Counter()
    for opening, content in zip(tokens, tokens[1:], strict=False):
        if opening.type != "heading_open":
            continue
        text = "".join(
            child.content
            for child in content.children or []
            if child.type in {"text", "code_inline"}
        )
        base = slug(text)
        identifier = base
        while identifier in headings:
            counts[base] += 1
            identifier = f"{base}-{counts[base]}"
        headings.add(identifier)
    return headings


def destinations(tokens: list[Token]) -> Iterator[str]:
    for token in tokens:
        if token.type == "link_open":
            target = token.attrGet("href")
            if isinstance(target, str):
                yield target
        if token.type == "image":
            target = token.attrGet("src")
            if isinstance(target, str):
                yield target
        yield from destinations(token.children or [])


def link_issue(root: Path, source: Path, target: str) -> str | None:
    url = urlsplit(target)
    if url.scheme or url.netloc:
        return None
    path = unquote(url.path)
    if not path:
        destination = source
    elif path.startswith("/"):
        destination = root / path.lstrip("/")
    else:
        destination = source.parent / path
    destination = destination.resolve()
    if not destination.is_relative_to(root) or not destination.exists():
        return f"{source.relative_to(root)}: missing local target {target}"
    if url.fragment and destination.suffix.lower() == ".md":
        anchors = heading_ids(MARKDOWN.parse(destination.read_text(encoding="utf-8")))
        if unquote(url.fragment) not in anchors:
            return f"{source.relative_to(root)}: missing anchor {target}"
    return None


def documentation_issues(root: Path, paths: list[Path]) -> Iterator[str]:
    for path in paths:
        if path.suffix.lower() != ".md" or not (root / path).is_file():
            continue
        source = root / path
        content = source.read_text(encoding="utf-8")
        if path == Path("README.md") and (lines := physical_lines(content)) > README_LIMIT:
            yield f"README.md: {lines} physical lines exceed {README_LIMIT}"
        tokens = MARKDOWN.parse(content)
        for target in destinations(tokens):
            if (issue := link_issue(root, source, target)) is not None:
                yield issue
