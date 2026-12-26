"""Match published Hugo pages across deployments, then rename giscus threads in place."""
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import PurePosixPath
from urllib.parse import unquote

CATEGORY = "DIC_kwDOU2NFUc4DGyIT"
SITE_PREFIX = "https://ranch007.github.io/"
PERCENT_RE = re.compile(r"%[0-9A-Fa-f]{2}")


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8")


def pages(ref):
    import yaml

    result = {}
    for path in git("ls-tree", "-rz", "--name-only", ref, "--", "content/post", "content/page").split("\0"):
        if not PurePosixPath(path).match("index*.md"):
            continue
        lines = git("show", f"{ref}:{path}").splitlines()
        if not lines or lines[0].strip() != "---":
            raise ValueError(f"Unsupported front matter in {path}")
        meta = yaml.safe_load("\n".join(lines[1:lines.index("---", 1)]))
        if not meta.get("draft") and meta.get("comments") is not False:
            result[path] = str(meta["title"]).strip()
    return result


def key(title):
    return " ".join(unicodedata.normalize("NFKC", title).casefold().split())


def unquote_safe(text):
    if not PERCENT_RE.search(text):
        return text
    try:
        decoded = unquote(text, errors="strict")
    except UnicodeDecodeError:
        return text
    if "\r" in decoded or "\n" in decoded:
        return text
    return decoded


def decode_body(body):
    if not body or not PERCENT_RE.search(body):
        return body
    lines = body.splitlines()
    changed = False
    if lines and lines[0].startswith("# "):
        decoded_heading = "# " + unquote_safe(lines[0][2:])
        if decoded_heading != lines[0]:
            lines[0] = decoded_heading
            changed = True
    for i in range(1, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith(SITE_PREFIX) and not any(ch.isspace() for ch in stripped):
            decoded_url = unquote_safe(stripped)
            if decoded_url != stripped:
                label = decoded_url.replace("[", r"\[").replace("]", r"\]")
                lines[i] = f"[{label}]({stripped})"
                changed = True
    if not changed:
        return body
    suffix = "\n" if body.endswith("\n") else ""
    return "\n".join(lines) + suffix


def changes(before, after, moves):
    old = Counter(map(key, before.values()))
    new = Counter(map(key, after.values()))
    for path, title in before.items():
        dest = moves.get(path, path)
        if dest not in after or title == after[dest]:
            continue
        target = after[dest]
        a, b = key(title), key(target)
        if (not a or not b or old[a] != 1 or new[b] != 1
                or (a != b and (old[b] or new[a]))):
            print(f"::warning::Ambiguous title change at {path}, skipped")
            continue
        yield title, target


def graphql(query, **variables):
    payload = json.dumps(dict(query=query, variables=variables)).encode()
    result = subprocess.run(["gh", "api", "graphql", "--input", "-"],
                            input=payload, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout)["data"]


def discussions():
    cursor = None
    while True:
        data = graphql("""
          query($cursor:String) {
            repository(owner:"Ranch007",name:"Message-Boards") {
              discussions(first:100,after:$cursor) {
                nodes { id number title body author { login } category { id } viewerCanUpdate }
                pageInfo { hasNextPage endCursor }
              }
            }
          }""", cursor=cursor)["repository"]["discussions"]
        yield from data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            break
        cursor = data["pageInfo"]["endCursor"]


def sync(pairs, threads):
    for old, new in pairs:
        matches = [d for d in threads if key(d["title"]) in (key(old), key(new))]
        if not matches:
            print("No existing discussion, skipped")
            continue
        if len(matches) != 1:
            print("::warning::Multiple discussion matches, skipped")
            continue
        d = matches[0]
        if d["title"] == new:
            continue
        if (d["title"] != old or d["category"]["id"] != CATEGORY
                or (d["author"] or {}).get("login") not in ("giscus", "giscus[bot]")):
            print(f"::warning::Unverified discussion #{d['number']}, skipped")
            continue
        if not d["viewerCanUpdate"]:
            raise PermissionError("Missing discussion write permission")
        updated = graphql("""
          mutation($id:ID!, $title:String!) {
            updateDiscussion(input:{discussionId:$id,title:$title}) {
              discussion { id title }
            }
          }""", id=d["id"], title=new)["updateDiscussion"]["discussion"]
        if updated != {"id": d["id"], "title": new}:
            raise RuntimeError("Discussion update verification failed")
        print(f"Renamed discussion #{d['number']}")


def decode_discussions(threads, number=None):
    for d in threads:
        if number is not None and d["number"] != number:
            continue
        if (d["category"]["id"] != CATEGORY
                or (d["author"] or {}).get("login") not in ("giscus", "giscus[bot]")):
            continue
        old_body = d.get("body") or ""
        new_body = decode_body(old_body)
        if new_body == old_body:
            continue
        if not d["viewerCanUpdate"]:
            raise PermissionError("Missing discussion write permission")
        updated = graphql("""
          mutation($id:ID!, $body:String!) {
            updateDiscussion(input:{discussionId:$id,body:$body}) {
              discussion { id body }
            }
          }""", id=d["id"], body=new_body)["updateDiscussion"]["discussion"]
        if updated != {"id": d["id"], "body": new_body}:
            raise RuntimeError("Discussion body update verification failed")
        print(f"Decoded body of discussion #{d['number']}")


def plan(base, head):
    fields = git("diff", "--name-status", "-z", "-M", base, head,
                 "--", "content/post", "content/page").split("\0")
    moves = {}
    it = iter(fields[:-1])
    for status in it:
        path = next(it)
        if status.startswith("R"):
            moves[path] = next(it)
        elif status.startswith("C"):
            next(it)
    return list(changes(pages(base), pages(head), moves))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--decode-body":
        target = int(sys.argv[2]) if len(sys.argv) >= 3 and sys.argv[2] else None
        if not os.environ.get("GH_TOKEN"):
            raise PermissionError("Missing GH_TOKEN")
        decode_discussions(list(discussions()), number=target)
    else:
        pairs = plan(sys.argv[1], sys.argv[2])
        print(f"Title changes: {len(pairs)}", flush=True)
        if os.environ.get("GH_TOKEN"):
            threads = list(discussions())
            if any(not d["viewerCanUpdate"] for d in threads
                   if (d["author"] or {}).get("login") in ("giscus", "giscus[bot]")):
                raise PermissionError("Cannot update Message-Boards discussions")
            print("Discussion permission check passed")
            sync(pairs, threads)
        elif pairs:
            raise PermissionError("Missing GH_TOKEN")
