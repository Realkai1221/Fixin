"""Build the traceable, deduplicated import from original research notes."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
import json
import re

DATA = Path(__file__).resolve().parents[1] / "data"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def thread(url):
    location = urlsplit(url)
    host = location.hostname
    path = location.path.lower().rstrip('/')
    if host == "forums.ni.com":
        path = re.split(r"/(?:m-p|td-p)/", path)[0]
    elif host and (host.endswith("stackexchange.com") or host == "stackoverflow.com"):
        path = re.sub(r"(/questions/\d+)/.*", r"\1", path)
    elif host and host.endswith("reddit.com"):
        path = re.sub(r"(/comments/[^/]+)/.*", r"\1", path)
    return f"{host}{path}"


# Unique sources count once. Exclude the smartphone magnetometer of unknown type and
# keep the lab-project and teaching context visible without inferring occupations.
course_only = {"hall_questions": {1, 3, 4, 5}, "scope_questions": {5, 6, 7, 8}, "optics_questions": {3}}
outcomes = {
    "awg_solutions": {1: "requester", 3: "requester", 4: "requester"},
    "scope_solutions": {1: "bench", 2: "bench", 3: "bench", 4: "bench", 5: "requester"},
    "dmm_solutions": {1: "bench"},
    "physics_solutions": {5: "teaching", 6: "teaching"},
    "engineer_confirmed": {i: "requester" for i in (1, 2, 3, 5, 6, 8)},
}
images = read(DATA / "evidence.json") if (DATA / "evidence.json").exists() else {}
manual_pages = read(DATA / "pages.json") if (DATA / "pages.json").exists() else {}
media = read(DATA / "media-checks.json") if (DATA / "media-checks.json").exists() else {}
entries = {}
files = sorted((DATA / "research").glob("*.json"), key=lambda path: (
    path.stem in {"education_questions", "students_more"}, path.name))
for path in files:
    for i, row in enumerate(read(path), start=1):
        if path.stem == "hall_questions" and i == 6:
            continue
        for key in ("page", "model", "keywords", "author_role", "role_basis", "role_url", "media_url", "media_kind", "evidence"):
            row.setdefault(key, "")
        if i in course_only.get(path.stem, set()):
            row["author_role"] = "course"
        row["role_url"] = row.get("role_basis_url") or row["role_url"]
        row["outcome"] = outcomes.get(path.stem, {}).get(i, "")
        if row["kind"] == "case" and not row["outcome"]:
            row["kind"] = "reference"
        if row["kind"] == "manual" and not row.get("pdf_page"):
            row["pdf_page"] = manual_pages.get(row["instrument"], [None] * 20)[i - 1]
            if row["pdf_page"] is None and row["page"].startswith("PDF "):
                row["pdf_page"] = int(re.search(r"\d+",row["page"])[0])
        for key in ("source_url", "media_url", "role_url", "comparison_url"):
            if row.get(key) and urlsplit(row[key]).scheme not in {"https","http"}:
                raise ValueError(f"{path.name}:{i} invalid {key}")
        key = thread(row["source_url"]) if row["kind"] in ("question", "case", "reference") else row["source_url"] + row["title"]
        if key in entries:
            retained = entries[key]
            if not retained["media_url"] and row["media_url"]:
                retained["media_url"] = row["media_url"]
                retained["media_kind"] = row["media_kind"]
            print("Duplicate", path.stem, i, retained["title"])
            continue
        row["id"] = sha256(key.encode()).hexdigest()[:14]
        entries[key] = row

for row in entries.values():
    row["media_status"] = media.get(row["media_url"], "unconfirmed") if row["media_url"] else ""
    if row["media_url"] in images and (DATA / "evidence" / images[row["media_url"]]).is_file():
        row["image"] = "/evidence/" + images[row["media_url"]]
out = DATA / "library.json"
out.write_text(json.dumps(list(entries.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(Counter((r["kind"], r["author_role"]) for r in entries.values()))
print("Media references", Counter(r["media_status"] for r in entries.values() if r["media_url"]))
