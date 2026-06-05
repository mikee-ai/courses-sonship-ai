#!/usr/bin/env python3
"""Extract the 5 World Missions Ministries course zips, organize audio/covers/
workbooks under site/courses/<slug>/, and generate site/data/courses.json.

Idempotent: safe to re-run. Run on spark from ~/srv/courses.sonship.ai/.
"""
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

BASE = Path.home() / "srv" / "courses.sonship.ai"
SRC = BASE / "_src"
SITE = BASE / "site"

COURSES = [
    {
        "slug": "faith",
        "zip": "World Missions Ministries - Faith.zip",
        "title": "Faith",
        "subtitle": "The nature, growth, and substance of biblical faith.",
        "description": "A complete teaching series on faith — what it is, the four kinds of faith, how faith grows, and how it is brought into reality by the spoken Word of God.",
    },
    {
        "slug": "living-kingdom",
        "zip": "World Missions Ministries - The Living Kingdom.zip",
        "title": "The Living Kingdom",
        "subtitle": "The sevenfold Spirit of the Lord and the Kingdom that lives.",
        "description": "A journey into the living Kingdom of God and the seven Spirits of the Lord — the Spirit of rest, wisdom, understanding, counsel, might, and knowledge.",
    },
    {
        "slug": "sonship",
        "zip": "World Missions Ministries - Sonship.zip",
        "title": "Sonship",
        "subtitle": "Discover the power to become a son of God.",
        "description": "From servant to mature son — the new creation, the blood of Jesus, three reasons Jesus came, and the proof and calling of your sonship. Includes the School of Ministry Sonship Workbook.",
    },
    {
        "slug": "word-of-god",
        "zip": "World Missions Ministries - The Word Of God.zip",
        "title": "The Word of God",
        "subtitle": "God's revelation to us of His living Word.",
        "description": "Ten sessions on the power of God's Word — His revelation, talking to the downcast soul, our position over principalities and powers, repentance, the living Kingdom, and eternal life.",
    },
    {
        "slug": "mastering-the-human-mind",
        "zip": "World Missions Ministries - Mastering The Human Mind.zip",
        "title": "Mastering the Human Mind",
        "subtitle": "Renewing and mastering the mind in light of Scripture.",
        "description": "A practical teaching series on understanding and mastering the human mind — eight lessons that follow the Mastering the Human Mind manual.",
    },
]

AUDIO_EXT = (".mp3",)
COVER_EXT = (".jpg", ".jpeg", ".png", ".webp")
WORKBOOK_EXT = (".pdf", ".doc", ".docx")


def ffprobe_duration(path: Path) -> str:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=60,
        ).stdout.strip()
        secs = int(float(out))
    except Exception:
        return ""
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_lesson(member: str):
    """'World Missions Ministries - Faith - 01 Faith Introduction.mp3' -> (1, 'Faith Introduction')."""
    base = os.path.basename(member)
    tail = base.rsplit(" - ", 1)[-1]            # '01 Faith Introduction.mp3'
    stem = os.path.splitext(tail)[0]            # '01 Faith Introduction'
    m = re.match(r"^\s*(\d+)\s*(.*?)\s*$", stem)
    if m:
        title = re.sub(r"\.+$", ".", m.group(2).strip()) or f"Session {int(m.group(1))}"
        return int(m.group(1)), title
    return 9999, stem


def convert_to_pdf(src: Path, out_dir: Path) -> Path | None:
    soffice = shutil.which("libreoffice") or shutil.which("soffice")
    if not soffice:
        return None
    try:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir",
                        str(out_dir), str(src)], capture_output=True, timeout=180, check=True)
    except Exception:
        return None
    produced = out_dir / (src.stem + ".pdf")
    if produced.exists():
        target = out_dir / "workbook.pdf"
        if produced != target:
            shutil.move(str(produced), str(target))
        return target
    return None


def rel(p: Path) -> str:
    return str(p.relative_to(SITE))


def main():
    courses_out, lessons_out, warnings = [], [], []

    for c in COURSES:
        slug = c["slug"]
        zpath = SRC / c["zip"]
        cdir = SITE / "courses" / slug
        audio_dir = cdir / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        (cdir / "transcripts").mkdir(parents=True, exist_ok=True)

        if not zpath.exists():
            warnings.append(f"MISSING ZIP: {zpath}")
            continue

        cover_field = None
        workbook_field = None
        seen_n = {}
        with zipfile.ZipFile(zpath) as z:
            members = z.namelist()

            # audio lessons
            parsed = sorted((parse_lesson(m) + (m,) for m in members
                             if m.lower().endswith(AUDIO_EXT)), key=lambda t: t[0])
            for n, title, member in parsed:
                if n in seen_n:
                    warnings.append(f"{slug}: duplicate session number {n} ({title}) — skipped second")
                    continue
                seen_n[n] = True
                dest = audio_dir / f"{n:02d}.mp3"
                with z.open(member) as fsrc, open(dest, "wb") as fdst:
                    shutil.copyfileobj(fsrc, fdst)
                lessons_out.append({
                    "course": slug, "n": n, "title": title,
                    "audio": rel(dest),
                    "transcript": f"courses/{slug}/transcripts/{n:02d}.txt",
                    "duration": ffprobe_duration(dest),
                })

            # cover
            covers = [m for m in members
                      if os.path.basename(m).lower().startswith("cover")
                      and m.lower().endswith(COVER_EXT)]
            if covers:
                ext = os.path.splitext(covers[0])[1].lower()
                dest = cdir / f"cover{ext}"
                with z.open(covers[0]) as fsrc, open(dest, "wb") as fdst:
                    shutil.copyfileobj(fsrc, fdst)
                cover_field = rel(dest)
            else:
                warnings.append(f"{slug}: no cover image found")

            # workbook (manual)
            wbs = [m for m in members if m.lower().endswith(WORKBOOK_EXT)
                   and not os.path.basename(m).lower().startswith("cover")]
            if wbs:
                ext = os.path.splitext(wbs[0])[1].lower()
                orig = cdir / f"workbook-original{ext}"
                with z.open(wbs[0]) as fsrc, open(orig, "wb") as fdst:
                    shutil.copyfileobj(fsrc, fdst)
                if ext == ".pdf":
                    shutil.copy(orig, cdir / "workbook.pdf")
                    workbook_field = f"courses/{slug}/workbook.pdf"
                else:
                    pdf = convert_to_pdf(orig, cdir)
                    if pdf:
                        workbook_field = f"courses/{slug}/workbook.pdf"
                    else:
                        workbook_field = rel(orig)
                        warnings.append(f"{slug}: could not convert workbook to PDF; serving {ext}")

        courses_out.append({
            "slug": slug, "title": c["title"], "subtitle": c["subtitle"],
            "description": c["description"], "cover": cover_field,
            "workbook": workbook_field, "lesson_count": sum(1 for n in seen_n),
        })
        print(f"{slug}: {sum(1 for n in seen_n)} lessons, cover={'y' if cover_field else 'N'}, "
              f"workbook={'y' if workbook_field else 'N'}")

    (SITE / "data").mkdir(parents=True, exist_ok=True)
    out = {"courses": courses_out, "lessons": lessons_out}
    with open(SITE / "data" / "courses.json", "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    print(f"\nWrote {SITE/'data'/'courses.json'}: {len(courses_out)} courses, {len(lessons_out)} lessons")
    if warnings:
        print("\nWARNINGS:")
        for w in warnings:
            print("  -", w)


if __name__ == "__main__":
    main()
