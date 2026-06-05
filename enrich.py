#!/usr/bin/env python3
"""Turn every lesson transcript into a full, detailed study guide using spark's
local LLM (Ollama / qwen3-vl:30b-a3b-instruct). Writes site/courses/<slug>/lessons/NN.json.

Idempotent (skips lessons already done). Run detached on spark:
    nohup python3 enrich.py >> _src/enrich.log 2>&1 &
"""
import json, time, urllib.request, urllib.error
from pathlib import Path

BASE = Path.home() / "srv" / "courses.sonship.ai"
SITE = BASE / "site"
COURSES = json.load(open(SITE / "data" / "courses.json"))
MODEL = "qwen3-vl:30b-a3b-instruct"
OLLAMA = "http://localhost:11434/api/chat"

TITLE = {c["slug"]: c["title"] for c in COURSES["courses"]}

SCHEMA = """{
  "overview": "2-3 full paragraphs summarizing the lesson's core message, flow, and why it matters",
  "key_teachings": [ 4 TO 7 items, each {"heading":"short title","detail":"2-4 sentence explanation"} ],
  "scriptures": [ EVERY passage referenced or clearly relevant, each {"ref":"Book 0:0","note":"how it is used in the lesson"} ],
  "key_terms": [ 3 TO 6 items, each {"term":"word or phrase","definition":"clear definition as used here"} ],
  "reflection_questions": [ 5 OR 6 thoughtful questions that help the listener examine or apply the teaching ],
  "application": [ 4 OR 5 concrete, practical ways to live out this lesson ],
  "quotes": [ 3 OR 4 notable lines from the transcript, lightly cleaned for readability ],
  "further_study": [ 4 OR 5 items, each {"resource":"a related Bible passage or topic","why":"how it deepens understanding"} ]
}"""

SYS = ("You are an expert Bible-teaching study-guide writer for the World Missions Ministries "
"School of Ministry. You turn a raw audio-lesson transcript into a faithful, well-structured, "
"genuinely useful study guide. Base everything strictly on what the speaker actually teaches in the "
"transcript — do not invent doctrine they did not teach. Standardize all Bible references to standard "
"form like 'Hebrews 11:1'. The transcript is auto-generated and may contain transcription errors; "
"interpret charitably and silently correct obvious mishearings. Be thorough and specific. Write warm, "
"clear, accessible prose. Output ONLY valid JSON matching the requested schema — no markdown, no extra keys.")

REQUIRED = ["overview", "key_teachings", "scriptures", "key_terms",
            "reflection_questions", "application", "quotes", "further_study"]


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def enrich(course_slug, title, transcript):
    user = (f"COURSE: {title}\nLESSON: {title}\n\nWrite a thorough, complete study guide for this lesson. "
            f"Be generous and detailed — fill every section fully with the counts indicated. "
            f"Return JSON with exactly these keys (respect the quantities shown):\n{SCHEMA}\n\nTRANSCRIPT:\n{transcript}")
    payload = {"model": MODEL, "format": "json", "stream": False, "keep_alive": "1h",
               "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": user}],
               "options": {"temperature": 0.3, "num_predict": 4000, "num_ctx": 16384}}
    data = json.dumps(payload).encode()
    for attempt in range(6):
        try:
            req = urllib.request.Request(OLLAMA, data=data, headers={"Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=1200))
            parsed = json.loads(r["message"]["content"])
            if all(k in parsed for k in REQUIRED):
                return parsed
            log(f"  missing keys {[k for k in REQUIRED if k not in parsed]}, retry")
        except (urllib.error.HTTPError, urllib.error.URLError) as e:
            log(f"  attempt {attempt+1}: {e}, wait 10s")
        except (json.JSONDecodeError, KeyError) as e:
            log(f"  attempt {attempt+1}: parse error {e}, retry")
        time.sleep(10)
    return None


def main():
    lessons = sorted(COURSES["lessons"], key=lambda l: (l["course"], l["n"]))
    done = skipped = failed = 0
    for l in lessons:
        slug, n = l["course"], l["n"]
        out = SITE / "courses" / slug / "lessons" / f"{n:02d}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and out.stat().st_size > 200:
            skipped += 1
            continue
        tx = SITE / "courses" / slug / "transcripts" / f"{n:02d}.txt"
        if not tx.exists():
            log(f"SKIP {slug}/{n:02d}: no transcript")
            continue
        transcript = tx.read_text().strip()
        log(f"enriching {slug}/{n:02d} ({len(transcript.split())} words) — {l['title'][:50]}")
        t0 = time.time()
        result = enrich(slug, l["title"], transcript)
        if result:
            result["_generated"] = {"model": MODEL, "title": l["title"], "n": n, "course": slug}
            out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
            done += 1
            log(f"  done in {time.time()-t0:.0f}s -> {out.name}")
        else:
            failed += 1
            log(f"  FAILED {slug}/{n:02d}")
    log(f"=== COMPLETE: {done} generated, {skipped} skipped, {failed} failed ===")


if __name__ == "__main__":
    main()
