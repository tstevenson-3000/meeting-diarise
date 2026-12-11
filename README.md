# meeting-diarise

Turns an audio recording into a speaker-labelled transcript on an Apple silicon Mac.
Written with Claude and described in [Smarter meeting recordings (part 2)](https://rrows.net/2026/12/11/smarter-meeting-recordings-part.html) on rrows.net.

## How it works

1. [Voz](https://huggingface.co/desert-ant-labs/voz) transcribes the audio, timing every word, with an optional vocabulary list.
2. [Nemotron 3 Diarization](https://huggingface.co/FluidInference/nemotron-3-diarization-coreml), run through [FluidAudio](https://github.com/FluidInference/FluidAudio), works out who spoke when. It runs three times.
3. The three runs vote on the speaker for each word.
4. Fillers are removed, your corrections and speaker names are applied and doubtful passages are listed for checking.

## Requirements

An Apple silicon Mac, Python 3, git and Swift 6.2 or later (Xcode). Tested on an M4 Max with macOS 27.2.1 and Swift 6.4.2. No Python packages needed.

## Install

    git clone https://github.com/tstevenson-3000/meeting-diarise.git
    cd meeting-diarise
    ./setup.sh

About 800 MB of models download on the first run.

## Use

    python3 diarise_transcript.py recording.mp3 --vocab examples/vocab.txt --rules examples/rules.json --out transcripts

Run it once without `--names` to see who is Speaker 1, 2 and so on, then add `--names "First,Second"`. All options: `python3 diarise_transcript.py -h`.

## How good is it

One test only: [AMI meeting](https://groups.inf.ed.ac.uk/ami/corpus/) ES2004a, four speakers, 17.5 minutes.

| Recording | Word error rate | Word error rate counting speakers |
|---|---|---|
| Four headsets mixed to one track | 16.8% | 17.3% |
| One distant microphone | 26.6% | 26.9% |

It struggles with people talking over each other. The list of doubtful passages misses many speaker errors on meetings, so don't treat unflagged text as checked.

## Licences and privacy

The code here is MIT licensed. The tools and models it downloads are not covered by that licence:

- Desert Ant Labs SDK and Voz: [source-available licence](https://license.desertant.com). Check it before commercial use. Production use needs a free API key.
- NVIDIA Parakeet TDT 0.6B v3, which Voz is built from: CC BY 4.0.
- FluidAudio: Apache 2.0.
- Nemotron 3 Diarization: OpenMDW 1.1.

Audio and text stay on your Mac. The Voz SDK sends an install ID and model name to events.desertant.com. Its privacy manifest says no audio or text is sent.

Check consent and recording laws before you record people.
