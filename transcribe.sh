#!/usr/bin/env bash
# Transcribe every lesson MP3 -> site/courses/<slug>/transcripts/NN.txt
# Uses whisper.cpp (large-v3-turbo). Idempotent: skips files already done.
# Run detached:  nohup bash transcribe.sh >/dev/null 2>&1 &
set -uo pipefail

BASE="$HOME/srv/courses.sonship.ai"
COURSES="$BASE/site/courses"
MODEL="$HOME/whisper.cpp/models/ggml-large-v3-turbo.bin"
WCLI="$HOME/whisper.cpp/build/bin/whisper-cli"
LOG="$BASE/_src/transcribe.log"

echo "=== transcription start $(date) ===" >> "$LOG"
shopt -s nullglob

total=0; done=0
for cdir in "$COURSES"/*/; do
  mkdir -p "${cdir}transcripts"
  for mp3 in "${cdir}audio/"*.mp3; do
    total=$((total+1))
    nn="$(basename "$mp3" .mp3)"
    out="${cdir}transcripts/${nn}.txt"
    if [ -s "$out" ]; then continue; fi
    wav="$(mktemp --suffix=.wav)"
    if ! ffmpeg -nostdin -v error -y -i "$mp3" -ar 16000 -ac 1 "$wav"; then
      echo "[$(date +%H:%M:%S)] FFMPEG FAIL $mp3" >> "$LOG"; rm -f "$wav"; continue
    fi
    "$WCLI" -m "$MODEL" -f "$wav" -l en -nt -mc 0 -bs 5 --entropy-thold 2.8 -otxt -of "${cdir}transcripts/${nn}" >> "$LOG" 2>&1
    rm -f "$wav"
    if [ -s "$out" ]; then
      done=$((done+1))
      echo "[$(date +%H:%M:%S)] OK $(basename "$cdir")/${nn}  ($done done)" >> "$LOG"
    else
      echo "[$(date +%H:%M:%S)] WHISPER FAIL $(basename "$cdir")/${nn}" >> "$LOG"
    fi
  done
done
echo "=== ALL DONE $(date) — $done newly transcribed of $total total ===" >> "$LOG"
