#!/usr/bin/env python3
r"""diarise_transcript.py: audio recording -> speaker-labelled transcript (macOS, Apple silicon)

Audio and text stay on this Mac. The network is used to download models on first run,
and the Voz SDK sends an install ID and model name to events.desertant.com.

PROCESS
  1. Voz transcribes the audio and records a start and end time for every word.
     An optional vocabulary file nudges it towards your names and jargon.
  2. Nemotron 3 Diarization works out who spoke when. It runs three times
     (fast128, offline, c128-split-w8a8).
  3. Each word is matched to a speaker in each run. The majority wins; if all
     three differ, fast128 wins.
  4. Optional smoothing (--smooth N), off by default.
  5. um/uh/erm removed, replacement rules applied, speaker names applied.
  6. Doubtful passages are listed for you to check by ear.

USAGE
  python3 diarise_transcript.py AUDIO [options]

  AUDIO                 recording to process (tested with mp3 and wav)
  --out DIR             output folder (default: current folder)
  --vocab FILE          text file, one name, organisation or term per line
  --rules FILE          JSON find and replace rules, either
                          [{"find": "Batam", "replacement": "Badham"}]
                        or {"ep181": [ ...same objects... ]}
  --rules-key KEY       which list to use when the rules file is the second form
  --names "A,B,C"       speaker names in order of first appearance. Run once
                        without it to see who is Speaker 1, 2 and so on
  --keep-fillers        keep um, uh and erm
  --smooth N            within a sentence, give stray runs of up to N words to the
                        main speaker. 3 tidies broadcasts; it made errors slightly
                        worse on a meeting recording (AMI ES2004a)

  Example
    python3 diarise_transcript.py ~/Downloads/meeting.mp3 \
        --vocab examples/vocab.txt \
        --rules examples/rules.json \
        --names "Chair,Secretary,Treasurer" \
        --out ~/Documents/transcripts

OUTPUT (in --out)
  <audio name>.speakers.md    the transcript
  <audio name>.review.md      passages to check by ear
  .work/<audio name>/         word timings and speaker segments (RTTM)

DEPENDENCIES
  Python 3, standard library only (tested on 3.12). No pip installs.
  Two compiled tools in the bin/ folder beside this script:

  bin/vozbench         small Swift wrapper around the Voz SDK
    SDK     Desert Ant Labs desert-ant-core v6.1.0
            https://github.com/Desert-Ant-Labs/desert-ant-core
    Model   Voz v0.5.0, a compressed Core ML build of NVIDIA Parakeet TDT 0.6B v3
            https://huggingface.co/desert-ant-labs/voz
            https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
    Licence Desert Ant Labs Source-Available (https://license.desertant.com),
            commercial licence needed at scale; Parakeet weights CC BY 4.0.
            Production use needs a free API key.
    Cache   ~/Library/Caches/desert-ant-models (about 320 MB; if macOS or a
            cleaner clears it, the model downloads again)

  bin/fluidaudiocli    command line tool from FluidAudio
    Code    FluidAudio, commit 21da845, Apache 2.0
            https://github.com/FluidInference/FluidAudio
    Model   Nemotron 3 Diarization (NVIDIA, up to 8 speakers), Core ML conversion
            by FluidInference, OpenMDW 1.1
            https://huggingface.co/FluidInference/nemotron-3-diarization-coreml
            https://huggingface.co/nvidia/Nemotron-3-Diarization
    Cache   ~/Library/Application Support/FluidAudio/Models (about 480 MB)

  Tested on an M4 Max, macOS 27.2.1, Swift 6.4.2.

BUILDING bin/ (needs Swift 6.2+ and git)
  ./setup.sh
"""
import argparse, collections, itertools, json, os, re, subprocess, sys, time
from pathlib import Path

BIN = Path(__file__).resolve().parent / 'bin'
VARIANTS = ['fast128', 'offline', 'c128-split-w8a8']   # first one is the anchor

def run(step, total, label, cmd):
    t0, spin, i = time.time(), '|/-\\', 0
    with open(os.devnull, 'w') as null:
        p = subprocess.Popen(cmd, stdout=null, stderr=subprocess.PIPE, text=True)
        while True:
            try:
                _, err = p.communicate(timeout=0.5); break
            except subprocess.TimeoutExpired:
                if sys.stderr.isatty():
                    print(f'\r[{step}/{total}] {label} {spin[i % 4]} {time.time()-t0:4.0f}s', end='', file=sys.stderr); i += 1
    if p.returncode:
        sys.exit(f'\n{label} failed:\n{err[-2000:]}')
    print(f'\r[{step}/{total}] {label} done in {time.time()-t0:.1f}s' + ' ' * 8, file=sys.stderr)

def rttm(path):
    return [(float(p[3]), float(p[3]) + float(p[4]), p[7]) for p in (l.split() for l in open(path)) if p]

def assign(words, segs):
    labels, overlap = [], []
    for w in words:
        s, e = w['s'], max(w['e'], w['s'] + 0.08)
        o = collections.Counter()
        for a, b, k in segs:
            x = min(e, b) - max(s, a)
            if x > 0: o[k] += x
        if o:
            top = o.most_common()
            labels.append(top[0][0]); overlap.append(len(top) > 1 and top[1][1] >= 0.5 * (e - s))
        else:
            mid = (s + e) / 2
            labels.append(min(segs, key=lambda g: max(g[0] - mid, mid - g[1], 0))[2]); overlap.append(False)
    return labels, overlap

def remap(labels, ref):
    m = {}
    for (a, b), _ in collections.Counter(zip(labels, ref)).most_common():
        if a not in m and b not in m.values(): m[a] = b
    return [m.get(x, 'extra_' + x) for x in labels]

def sentences(words):
    start = 0
    for i, w in enumerate(words):
        if re.search(r'[.?!]["\')\]]?$', w['w']) or i == len(words) - 1:
            yield start, i + 1
            start = i + 1

FILLER = re.compile(r'^(um+|uh+|erm)[,.?!]?$', re.I)
def defill(tokens):
    out, cap = [], False
    for t in tokens:
        if FILLER.match(t):
            if t[-1] in '.?!' and out: out[-1] = out[-1].rstrip(',') + ('' if out[-1][-1] in '.?!' else t[-1])
            cap = cap or t[0].isupper()
            continue
        if cap: t = t[0].upper() + t[1:]; cap = False
        out.append(t)
    return out

def stamp(s):
    s = int(s); return f'{s//3600}:{s%3600//60:02d}:{s%60:02d}'

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('audio')
    ap.add_argument('--vocab', help='one term per line (names, organisations, jargon)')
    ap.add_argument('--rules', help='JSON replacement rules: list of {find,replacement}, or dict of lists')
    ap.add_argument('--rules-key', help='key to use if --rules is a dict')
    ap.add_argument('--names', help='comma separated, in order of first appearance')
    ap.add_argument('--out', default='.')
    ap.add_argument('--keep-fillers', action='store_true')
    ap.add_argument('--smooth', type=int, default=0, help='within a sentence, move minority runs of up to N words to the majority speaker (default 0 = off; made errors worse on AMI)')
    a = ap.parse_args()
    audio, out = Path(a.audio).expanduser().resolve(), Path(a.out).expanduser()
    work = out / '.work' / audio.stem; work.mkdir(parents=True, exist_ok=True)
    total, t0 = len(VARIANTS) + 2, time.time()

    vocab = str(Path(a.vocab).expanduser().resolve()) if a.vocab else 'none'
    run(1, total, 'Voz transcription', [str(BIN / 'vozbench'), str(work), '1', str(audio), '--', f't={vocab}'])
    for n, v in enumerate(VARIANTS, 2):
        run(n, total, f'Nemotron 3 {v}', [str(BIN / 'fluidaudiocli'), 'nemotron3-diarize', str(audio), '--variant', v, '--output', str(work / f'{v}.rttm')])

    W = json.load(open(work / f'voz_{audio.stem}_t.words.json'))
    labs, ovs = [], []
    for v in VARIANTS:
        l, o = assign(W, rttm(work / f'{v}.rttm')); labs.append(l); ovs.append(o)
    labs = [labs[0]] + [remap(l, labs[0]) for l in labs[1:]]
    vote, split = [], []
    for col in zip(*labs):
        c = collections.Counter(col).most_common()
        vote.append(c[0][0] if c[0][1] > 1 else col[0]); split.append(len(c) > 1)

    final, flags, moved = list(vote), [], 0
    for i, j in sentences(W):
        c = collections.Counter(vote[i:j])
        best = max(c, key=lambda k: (c[k], k == vote[j-1]))   # ties go to the end of the sentence
        minority = (j - i) - c[best]
        x = i
        for lab, grp in itertools.groupby(vote[i:j]):
            n = len(list(grp))
            if lab != best and n <= a.smooth:          # boundary jitter only; longer runs are kept
                final[x:x+n] = [best] * n
                moved += n
            x += n
        why = []
        if minority >= 3 or (minority and minority / (j - i) >= 0.34): why.append('speaker changes mid-sentence')
        if sum(split[i:j]) >= 3: why.append('diariser runs disagree')
        if sum(ovs[0][i:j]) >= 3: why.append('overlapping speech')
        if why: flags.append((i, j, ', '.join(why)))

    order = list(dict.fromkeys(final))
    given = [n.strip() for n in a.names.split(',')] if a.names else []
    name = {k: (given[n] if n < len(given) else f'Speaker {n+1}') for n, k in enumerate(order)}

    rules = []
    if a.rules:
        r = json.load(open(Path(a.rules).expanduser()))
        rules = r if isinstance(r, list) else r.get(a.rules_key, [])
    def clean(tokens):
        if not a.keep_fillers: tokens = defill(tokens)
        t = ' '.join(tokens)
        for r in rules:
            t = re.sub(r'(?<![A-Za-z])' + re.escape(r['find']) + r'(?![a-z])', r['replacement'], t)
        return t

    turns = []   # [speaker, start, tokens]
    for n, w in enumerate(W):
        sentence_end = turns and re.search(r'[.?!]["\')\]]?$', turns[-1][2][-1])
        if turns and turns[-1][0] == final[n] and not (sentence_end and len(turns[-1][2]) > 110):
            turns[-1][2].append(w['w'])
        else:
            turns.append([final[n], w['s'], [w['w']]])
    md = [f'# {audio.stem}', '']
    for k, s, toks in turns:
        t = clean(toks)
        if t: md += [f'**{name[k]}** [{stamp(s)}] {t}', '']
    (out / f'{audio.stem}.speakers.md').write_text('\n'.join(md))

    rv = [f'# {audio.stem}: passages to check by ear', '', f'{len(flags)} flagged', '']
    for i, j, why in flags:
        rv.append(f'- [{stamp(W[i]["s"])}] **{name[final[i]]}** ({why}): {clean([w["w"] for w in W[i:j]])}')
    (out / f'{audio.stem}.review.md').write_text('\n'.join(rv) + '\n')

    json.dump([{**w, 'speaker': name[final[n]], 'raw': name.get(vote[n], vote[n]), 'runs_disagree': split[n]} for n, w in enumerate(W)],
              open(work / 'words.speakers.json', 'w'))
    fw = sum(j - i for i, j, _ in flags)
    print(f'[done] {time.time()-t0:.0f}s | {len(W)} words | {len(order)} speakers | {sum(split)} words where runs disagreed | '
          f'{moved} words moved by sentence smoothing | {len(flags)} passages to check ({100*fw/len(W):.1f}% of words)')

if __name__ == '__main__':
    main()
