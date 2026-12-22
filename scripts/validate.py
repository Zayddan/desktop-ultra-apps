#!/usr/bin/env python3
"""Validate the app catalog, and build index.json from it.

The catalog is one file per app, apps/<id>.json, and the withdrawn apps in
revoked.json. index.json, which Desktop Ultra reads, is made from them.

    python3 scripts/validate.py                  # format only
    python3 scripts/validate.py --download       # also check every archive
    python3 scripts/validate.py --download --only ID ...
    python3 scripts/validate.py --build          # check the format, write index.json

    # entries without download and sha256: the catalog packs them from their
    # source, into OUT, to publish at URL/<id>-<version>.tar.gz
    python3 scripts/validate.py --build --pack OUT --archives URL

    # a pull request: format, who may change what, and the archives of the
    # entries it adds or changes (both folders hold apps/ and revoked.json)
    python3 scripts/validate.py --root pr/ --base main/ --author LOGIN [--trusted]

Checking an archive means: it matches its sha256, it is a safe .tar.gz, its
manifest agrees with the entry, and its files are exactly those of the source
repository at the given tag (as "desktop-ultra app pack" would pack them).
An entry may leave download and sha256 out: the catalog then packs the
archive itself from the source, so it can only be what the source holds.
Standard library only.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import urllib.request

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*){1,5}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+([-+][0-9A-Za-z.-]+)?$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REPO_RE = re.compile(r"^https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)$")
TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,99}$")
LANG_RE = re.compile(r"^[a-z]{2,3}(-[A-Z]{2})?$")
PERMISSIONS = {"fs.read", "fs.write", "open", "notify", "dialog", "clipboard", "network", "backend", "account"}
FIELDS = {"id", "name", "version", "requires", "description", "author", "homepage", "license", "icon",
          "permissions", "source", "maintainers", "download", "sha256", "translations"}
REQUIRED = {"id", "name", "version", "source", "maintainers"}
MAX_SIZE = 200 << 20
UA = {"User-Agent": "desktop-ultra-catalog-ci"}
TRANSLATIONS_SINCE = (0, 5, 0)
ACCOUNT_SINCE = (0, 6, 0)


def fetch(url, limit=MAX_SIZE):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{url}: larger than {limit >> 20} MB")
    return data


def lower(xs):
    return {x.lower() for x in xs}


def github_owner(app_id):
    parts = app_id.split(".")
    return parts[2] if len(parts) >= 4 and parts[:2] == ["io", "github"] else ""


def version_tuple(v):
    return tuple(int(x) for x in re.match(r"^(\d+)\.(\d+)\.(\d+)", v).groups())


def check_translations(tr, requires):
    if not isinstance(tr, dict) or len(tr) > 50:
        return ['translations: {"fr": {"name": "…", "description": "…"}}, at most 50 languages']
    errs = []
    for lang, t in tr.items():
        if not LANG_RE.match(str(lang)):
            errs.append(f"translations: {lang!r} is not a language code (like fr or pt-BR)")
        elif not isinstance(t, dict) or set(t) - {"name", "description"}:
            errs.append(f"translations.{lang}: only name and description")
        elif len(str(t.get("name", "")).strip()) > 60 or len(str(t.get("description", ""))) > 300:
            errs.append(f"translations.{lang}: name up to 60 characters, description up to 300")
    if not requires or not VERSION_RE.match(str(requires)) or version_tuple(requires) < TRANSLATIONS_SINCE:
        errs.append("translations: Desktop Ultra reads them from 0.5.0: set requires to 0.5.0 or later")
    return errs


def catalog_text(man):
    """The manifest's translations as the catalog lists them: name and description only."""
    out = {}
    for lang, t in (man.get("translations") or {}).items():
        t = {k: t[k] for k in ("name", "description") if isinstance(t, dict) and t.get(k)}
        if t:
            out[lang] = t
    return out


def check_entry(p):
    errs = []
    unknown = set(p) - FIELDS
    if unknown:
        errs.append(f"unknown fields {sorted(unknown)}")
    missing = REQUIRED - set(p)
    if missing:
        errs.append(f"missing fields {sorted(missing)}")
    if not ID_RE.match(str(p.get("id", ""))) or len(p.get("id", "")) > 100:
        errs.append("id: reverse domain name in lowercase, like com.example.notes")
    if not (1 <= len(str(p.get("name", "")).strip()) <= 60):
        errs.append("name: 1 to 60 characters")
    if not VERSION_RE.match(str(p.get("version", ""))):
        errs.append("version: semantic versioning, like 1.0.0")
    if "requires" in p and not VERSION_RE.match(str(p["requires"])):
        errs.append("requires: the oldest Desktop Ultra version the app runs on, like 0.2.0")
    if len(p.get("description", "")) > 300:
        errs.append("description: at most 300 characters")
    for k in ("homepage", "icon"):
        if k in p and not str(p[k]).startswith("https://"):
            errs.append(f"{k}: an https:// address")
    if ("download" in p) != ("sha256" in p):
        errs.append("download and sha256 go together; leave both out to have the catalog pack the archive")
    elif "download" in p:
        if not str(p["download"]).startswith("https://"):
            errs.append("download: an https:// address to a .tar.gz")
        if not SHA_RE.match(str(p["sha256"])):
            errs.append("sha256: 64 lowercase hex characters")
    if "translations" in p:
        errs += check_translations(p["translations"], p.get("requires"))
    perms = p.get("permissions", [])
    if not isinstance(perms, list) or set(perms) - PERMISSIONS:
        errs.append(f"permissions: known values are {sorted(PERMISSIONS)}")
    elif "account" in perms:
        req = p.get("requires")
        if not req or not VERSION_RE.match(str(req)) or version_tuple(req) < ACCOUNT_SINCE:
            errs.append("permissions: Desktop Ultra knows \"account\" from 0.6.0: set requires to 0.6.0 or later")
        if "backend" not in perms:
            errs.append('permissions: "account" is for an app with a program (backend)')

    src = p.get("source")
    if src is not None:
        if not isinstance(src, dict) or set(src) - {"repo", "tag", "path"}:
            errs.append('source: {"repo": "https://github.com/OWNER/REPO", "tag": "v1.0.0", "path": "optional/subfolder"}')
        else:
            if not REPO_RE.match(str(src.get("repo", ""))):
                errs.append("source.repo: https://github.com/OWNER/REPO")
            if not TAG_RE.match(str(src.get("tag", ""))):
                errs.append("source.tag: the release tag, like v1.0.0")
            path = src.get("path", "")
            if not isinstance(path, str) or path.startswith("/") or ".." in path.split("/") or "\\" in path:
                errs.append("source.path: a folder inside the repository, like apps/notes")

    ms = p.get("maintainers")
    if ms is not None:
        if not isinstance(ms, list) or not 1 <= len(ms) <= 10 or not all(isinstance(m, str) and LOGIN_RE.match(m) for m in ms):
            errs.append("maintainers: 1 to 10 GitHub account names")
        else:
            owner = github_owner(p.get("id", ""))
            if owner and owner not in lower(ms):
                errs.append(f"maintainers: an io.github.{owner}.* id belongs to the GitHub account {owner}: list it")
    return errs


def check_revoked(rv):
    errs = []
    if not isinstance(rv, list):
        return ['revoked: a list of {"id", "versions", "reason"}']
    for r in rv:
        if not isinstance(r, dict) or set(r) - {"id", "versions", "reason"}:
            errs.append(f"revoked: unexpected entry {r!r}")
            continue
        if not ID_RE.match(str(r.get("id", ""))):
            errs.append(f"revoked: invalid id {r.get('id')!r}")
        vs = r.get("versions", [])
        if not isinstance(vs, list) or not all(VERSION_RE.match(str(v)) for v in vs):
            errs.append(f'revoked {r.get("id")}: versions is a list like ["1.0.0"] (leave it out for all)')
        if not (1 <= len(str(r.get("reason", "")).strip()) <= 300):
            errs.append(f"revoked {r.get('id')}: a reason, at most 300 characters")
    return errs


def skipped(parts):
    """What "desktop-ultra app pack" leaves out."""
    return any(x.startswith(".") or x.endswith(".tar.gz") or x in ("node_modules", "__pycache__") for x in parts)


def read_tar(data, what):
    try:
        return tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    except tarfile.TarError:
        raise ValueError(f"{what} is not a .tar.gz archive")


def archive_files(tf):
    """The app's files, relative to its folder (the archive's single top folder, if any)."""
    errs, files = [], {}
    members = tf.getmembers()
    for m in members:
        if m.name.startswith("/") or ".." in m.name.split("/"):
            errs.append(f"unsafe path in archive: {m.name}")
        if not (m.isfile() or m.isdir()):
            errs.append(f"links and special files are not allowed: {m.name}")
    if errs:
        return {}, errs
    names = [[x for x in m.name.split("/") if x not in ("", ".")] for m in members]
    tops = {n[0] for n in names if n}
    single = len(tops) == 1 and all(len(n) > 1 or m.isdir() for n, m in zip(names, members))
    strip = 1 if single else 0
    for n, m in zip(names, members):
        if m.isfile() and len(n) > strip:
            files["/".join(n[strip:])] = tf.extractfile(m).read()
    return files, errs


def source_files(src, modes=None):
    """The app's files at the tag; modes, when given, gets each file's mode."""
    owner, repo = REPO_RE.match(src["repo"]).groups()
    data = fetch(f"https://codeload.github.com/{owner}/{repo}/tar.gz/refs/tags/{src['tag']}")
    tf = read_tar(data, "the source")
    prefix = [x for x in src.get("path", "").split("/") if x]
    files, errs = {}, []
    for m in tf.getmembers():
        parts = [x for x in m.name.split("/") if x not in ("", ".")][1:]  # GitHub's REPO-TAG/ folder
        if parts[: len(prefix)] != prefix or len(parts) == len(prefix):
            continue
        rel = parts[len(prefix):]
        if skipped(rel):
            continue
        if m.issym() or m.islnk():
            errs.append(f"the source has a link, which app pack refuses: {'/'.join(rel)}")
        elif m.isfile():
            files["/".join(rel)] = tf.extractfile(m).read()
            if modes is not None:
                modes["/".join(rel)] = m.mode
    if not files:
        where = f" under {src['path']}" if prefix else ""
        errs.append(f"no files in {src['repo']} at {src['tag']}{where}")
    return files, errs


def compare(archive, source):
    errs = []
    extra = sorted(set(archive) - set(source))
    missing = sorted(set(source) - set(archive))
    differ = sorted(k for k in set(archive) & set(source) if archive[k] != source[k])
    for label, names in (("not in the source", extra), ("in the source but not in the archive", missing),
                         ("different from the source", differ)):
        if names:
            shown = ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
            errs.append(f"files {label}: {shown}")
    if errs:
        errs.append("pack the archive from the source at that tag: desktop-ultra app pack <folder>")
    return errs


def check_archive(p):
    data = fetch(p["download"])
    sha = hashlib.sha256(data).hexdigest()
    if sha != p["sha256"]:
        return [f"sha256 mismatch: the archive's is {sha}"]
    files, errs = archive_files(read_tar(data, "the download"))
    if errs:
        return errs
    errs = check_manifest(p, files)
    if errs:
        return errs
    src, src_errs = source_files(p["source"])
    return src_errs + compare(files, src)


def check_manifest(p, files):
    """The app's manifest agrees with its entry."""
    errs = []
    if "manifest.json" not in files:
        return ["no manifest.json at the top of the archive (or in its single folder)"]
    try:
        man = json.loads(files["manifest.json"])
    except ValueError:
        return ["manifest.json is not valid JSON"]
    for k in ("id", "version", "name", "requires"):
        if man.get(k) != p.get(k):
            errs.append(f"{k}: the catalog says {p.get(k)!r}, the app's manifest says {man.get(k)!r}")
    if catalog_text(man) != (p.get("translations") or {}):
        errs.append("translations: list the manifest's names and descriptions as they are (app pack prints them)")
    declared = set(man.get("permissions", [])) | ({"backend"} if man.get("backend") else set())
    if declared != set(p.get("permissions", [])):
        errs.append(f"permissions: the manifest asks for {sorted(declared)}; list exactly those in the catalog")
    return errs


def pack(app_id, files, modes):
    """The archive "desktop-ultra app pack" makes: <id>/ and the files, sorted,
    with no dates or owners, so the same source always gives the same bytes."""
    names = sorted(files)
    dirs = sorted({"/".join(n.split("/")[:i]) for n in names for i in range(1, n.count("/") + 1)})
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name in sorted(dirs + names):
            info = tarfile.TarInfo(f"{app_id}/{name}" + ("/" if name in dirs else ""))
            info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
            if name in dirs:
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                tf.addfile(info)
                continue
            data = files[name]
            executable = modes.get(name, 0) & 0o111 or data.startswith(b"#!")
            info.size, info.mode = len(data), 0o755 if executable else 0o644
            tf.addfile(info, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0, filename="") as gz:
        gz.write(raw.getvalue())
    return out.getvalue()


def check_source(p):
    """For an entry the catalog packs: the source at the tag is an app that agrees with it."""
    modes = {}
    files, errs = source_files(p["source"], modes)
    return files, modes, errs or check_manifest(p, files)


def check_packed(p, before):
    """An entry the catalog packs: its source, and the archive already
    published for this version still being what the tag holds."""
    files, modes, errs = check_source(p)
    old = before.get(p["id"])
    if not errs and old and old.get("version") == p["version"] and old.get("source") == p["source"]:
        sha = hashlib.sha256(pack(p["id"], files, modes)).hexdigest()
        if sha != old.get("sha256"):
            errs.append(f"{p["source"]["tag"]} no longer holds what was published for {p["version"]}: was the tag moved?")
    return errs


def check_pr(base, head, author, trusted):
    """Only an app's maintainers may add, change or remove its entry; only the
    catalog's own maintainers may change the revoked list."""
    if trusted:
        return []
    errs = []
    me = author.lower()
    before, after = base["apps"], head["apps"]
    for i in sorted(set(before) | set(after), key=str):
        old, new = before.get(i), after.get(i)
        if old == new:
            continue
        if old is None:
            if me not in lower(new.get("maintainers") or []):
                errs.append(f"{i}: add your GitHub account ({author}) to its maintainers")
        elif me not in lower(old.get("maintainers") or []):
            errs.append(f"{i}: only its maintainers ({', '.join(old.get('maintainers') or [])}) may change or remove it")
        elif new is not None and new.get("version") == old.get("version") and \
                any(new.get(k) != old.get(k) for k in ("source", "download", "sha256")):
            errs.append(f"{i}: version {old.get('version')} is published: give the new code a new version")
    if base["revoked"] != head["revoked"]:
        errs.append("revoked: only the catalog's maintainers change this list; open an issue to report an app")
    return errs


def load_catalog(root):
    """{"apps": {id: entry}, "revoked": [...]} and the errors found reading it."""
    errs, apps = [], {}
    folder = os.path.join(root, "apps")
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    for name in names:
        path = os.path.join(folder, name)
        where = f"apps/{name}"
        if not name.endswith(".json") or os.path.islink(path) or not os.path.isfile(path):
            errs.append(f"{where}: apps/ only holds <id>.json files")
            continue
        try:
            with open(path, encoding="utf-8") as f:
                entry = json.load(f)
        except ValueError as e:
            errs.append(f"{where}: invalid JSON: {e}")
            continue
        if not isinstance(entry, dict):
            errs.append(f"{where}: one app entry, a JSON object")
            continue
        if entry.get("id") != name[: -len(".json")]:
            errs.append(f"{where}: the file is named after the app's id: apps/{entry.get('id')}.json")
            continue
        apps[entry["id"]] = entry
    lists = {}
    for name in ("revoked",):
        lists[name] = []
        path = os.path.join(root, name + ".json")
        if os.path.isfile(path) and not os.path.islink(path):
            try:
                with open(path, encoding="utf-8") as f:
                    lists[name] = json.load(f)
            except ValueError as e:
                errs.append(f"{name}.json: invalid JSON: {e}")
    return {"apps": apps, **lists}, errs


def published(path):
    """What index.json already gives for each app: {id: entry}."""
    try:
        with open(path, encoding="utf-8") as f:
            return {e["id"]: e for e in json.load(f).get("apps", [])}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def archive_for(p, before, out, url):
    """download and sha256 for an entry the catalog packs: the archive it
    already published for this version, or a new one written to out."""
    old = before.get(p["id"])
    if old and old.get("version") == p["version"] and old.get("source") == p["source"] and old.get("sha256"):
        return old["download"], old["sha256"]
    files, modes, errs = check_source(p)
    if errs:
        raise ValueError("; ".join(errs))
    data = pack(p["id"], files, modes)
    name = f"{p['id']}-{p['version']}.tar.gz"
    with open(os.path.join(out, name), "wb") as f:
        f.write(data)
    return f"{url.rstrip('/')}/{name}", hashlib.sha256(data).hexdigest()


def write_index(cat, path, out=None, url=None):
    before = published(path)
    apps = []
    for i in sorted(cat["apps"]):
        p = dict(cat["apps"][i])
        if "download" not in p:
            if not out or not url:
                raise ValueError(f"{i}: the catalog packs it: give --pack and --archives")
            p["download"], p["sha256"] = archive_for(p, before, out, url)
        apps.append(p)
    index = {"apps": apps, "revoked": cat["revoked"]}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".", help="folder holding apps/ and revoked.json")
    ap.add_argument("--download", action="store_true", help="check archives (all, or those given with --only)")
    ap.add_argument("--only", nargs="*", default=None, help="ids whose archives to check")
    ap.add_argument("--build", action="store_true", help="write index.json in --root")
    ap.add_argument("--pack", help="with --build: folder for the archives the catalog packs")
    ap.add_argument("--archives", help="with --build: the address those archives are published at")
    ap.add_argument("--base", help="the catalog before the pull request: check what it adds or changes")
    ap.add_argument("--author", default="", help="GitHub account that opened the pull request")
    ap.add_argument("--trusted", action="store_true", help="the author maintains the catalog")
    a = ap.parse_args()

    cat, errs = load_catalog(a.root)
    failed = bool(errs)
    for e in errs + check_revoked(cat["revoked"]):
        print(f"FAIL {e}")
        failed = True

    only = a.only
    before = published(os.path.join(a.root, "index.json"))
    if a.base:
        base, _ = load_catalog(a.base)
        for e in check_pr(base, cat, a.author, a.trusted):
            print(f"FAIL {e}")
            failed = True
        only = [i for i, p in cat["apps"].items() if base["apps"].get(i) != p]
        a.download = True

    for i in sorted(cat["apps"]):
        p = cat["apps"][i]
        errs = check_entry(p)
        if not errs and a.download and (only is None or i in only):
            try:
                errs += check_archive(p) if "download" in p else check_packed(p, before)
            except Exception as e:  # network errors, broken archives
                errs.append(f"check failed: {e}")
        status = "FAIL" if errs else "ok"
        print(f"{status:4} {i} {p.get('version')}")
        for e in errs:
            print(f"     - {e}")
        failed |= bool(errs)
    print(f"{len(cat['apps'])} app(s), {len(cat['revoked']) if isinstance(cat['revoked'], list) else 0} revoked")
    if a.build and not failed:
        if a.pack:
            os.makedirs(a.pack, exist_ok=True)
        try:
            write_index(cat, os.path.join(a.root, "index.json"), a.pack, a.archives)
        except Exception as e:
            print(f"FAIL {e}")
            return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
