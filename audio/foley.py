"""Courtyard: original generated effects for a 9 s / 25 Hz study (no source media).
The production entry point is deliberately restricted to the selected Actions repo.
Only Python's standard library is used.
"""
import argparse
from array import array
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import random
import sys
import wave

SR, FPS, FRAMES = 48_000, 25, 225
STEP = SR // FPS
SAMPLES = FRAMES * STEP
BOUNCES = (7, 22, 36, 51, 65, 80, 94, 109, 123, 138)
DEFAULT_SEED = 20407
TAU = math.tau


@dataclass(frozen=True)
class Cue:
    frame: int  # zero-based, never Blender's 1-based frame number
    kind: str
    duration_ms: int
    gain: float
    pan: float
    ratio: float

    @property
    def sample(self):
        return self.frame * STEP


def cues(seed=DEFAULT_SEED):
    """Direct impacts and touches, not a recording or an inference about the source mix."""
    r = random.Random(seed)
    result = []
    for f in BOUNCES:
        # Keep reflections of the previous bounce alive in the next shot.
        wide = 66 <= f < 138
        result.append(Cue(f, 'bounce', 333, (.52 if wide else .77) * r.uniform(.94, 1.02),
                          -.26 if wide else -.07, r.uniform(.974, 1.029)))
    for f in (14, 29, 43, 58, 72, 87, 101, 116, 130, 145):
        wide = 66 <= f < 138
        result.append(Cue(f, 'palm', 100, .12 if wide else .18, -.25 if wide else -.05,
                          r.uniform(.945, 1.07)))
    # Map three kinds of contact to the generated choreography, not a generic walk loop.
    # Smaller accents at F198, F209 join the three more audible shoes at 193, 203, 210.
    result += [
        Cue(152, 'grip', 205, .13, .04, .96),
        Cue(173, 'swing', 612, .095, -.14, 1.0),
        Cue(193, 'shoe', 126, .32, -.14, 1.012),
        Cue(198, 'shoe', 117, .19, -.11, 1.126),
        Cue(203, 'shoe', 132, .37, .00, .94),
        Cue(209, 'shoe', 97, .15, .09, 1.17),
        Cue(210, 'brake', 146, .43, .11, .89),
        Cue(214, 'squeak', 103, .104, .13, 1.0),
        Cue(217, 'release', 249, .41, .15, 1.0),
        Cue(218, 'dust', 259, .104, .13, 1.0),
    ]
    return sorted(result, key=lambda c: c.frame)


def mono(cue, seed, limit=None):
    """Modal decays plus dynamically filtered noise; a fresh PRNG per contact."""
    rng = random.Random(seed + cue.frame * 104729 + sum(map(ord, cue.kind)))
    n = int(SR * cue.duration_ms / 1000)
    m = min(n, limit) if limit is not None else n
    scale = cue.ratio
    ph = 0
    lp, hp, slow = 0., 0., 0.
    # Single-pole differences create independent colored noise bands.
    for i in range(m):
        t = i / SR
        w = rng.uniform(-1., 1.)
        lp += .44 * (w-lp)
        hp += .13 * (w-hp)
        slow += .022 * (w-slow)
        hiss, mids, rumble = w-lp, lp-hp, hp-slow
        if cue.kind == 'bounce':
            # Chirped low body, two membrane partials, then short rubber-and-grit contact.
            u = t * scale
            body = math.sin(TAU * (87*u + .46*(1-math.exp(-119*u))))
            shell = math.sin(TAU * (171*u + .22*(1-math.exp(-115*u))))
            overtone = math.sin(TAU * 298*u)
            x = (.70 * body * math.exp(-23*u) + .37 * shell * math.exp(-29*u)
                 + .24 * overtone * math.exp(-49*u)
                 + (.58*mids + .31*hiss) * math.exp(-262*u)
                 + .19*rumble*math.exp(-63*u))
        elif cue.kind in ('grip', 'palm'):
            # Deadened, higher-pitched hand slap, not a second floor impact.
            u = t*scale
            x = .39*math.sin(TAU*228*u)*math.exp(-85*u)
            x += (.82*mids + .57*rumble + .14*hiss)*math.exp(-95*u)
            if cue.kind == 'grip':
                x += 1.2*mids*(math.sin(math.pi*t/.205)**2)*math.exp(-7*t)
        elif cue.kind in ('shoe', 'brake'):
            u = t*scale
            heel = .61*math.sin(TAU*(117*u+.122*(1-math.exp(-180*u))))*math.exp(-57*u)
            x = heel + (.52*mids+.72*rumble+.14*hiss)*math.exp(-91*u)
            if t > .018:
                x += .58*mids * math.exp(-100*(t-.018))
            if cue.kind == 'brake':
                x += 1.04*(mids + .44*rumble)*math.exp(-21*u)
        elif cue.kind == 'squeak':
            q = i/n
            freq = 805 + 327*math.sin(math.pi*q) + 15*math.sin(129*t)
            ph += TAU*freq/SR
            x = (math.sin(ph)*.65+.21*math.sin(2*ph)+.14*mids)*math.sin(math.pi*q)**1.8
        elif cue.kind == 'release':
            x = .54*math.sin(TAU*(77*t+.51*(1-math.exp(-120*t))))*math.exp(-28*t)
            x += (.48*mids+.28*hiss)*math.exp(-170*t)
            x += 1.15*rumble*(1-math.exp(-64*t))*math.exp(-16*t)
        elif cue.kind == 'dust':
            q = i/n
            x = (.60*mids+.38*hiss)*math.sin(math.pi*q)**1.2*(1-q)**.7
        elif cue.kind == 'swing':
            q = i/n
            x = (1.1*rumble + .34*mids)*math.sin(math.pi*q)**1.8
        else:
            raise ValueError('Unrecognized cue: '+cue.kind)
        # Only sub-millisecond onset management for percussive events, tail cosine fade.
        edge = min(1., (n-1-i)/max(1, SR*.012))
        yield x * min(1.,i/18.) * (.5 - .5*math.cos(math.pi*edge))


def add_event(left, right, cue, seed):
    if cue.sample >= len(left):
        return
    # Two first reflections from courtside boundaries outlive camera cuts.
    taps = [(0, 1., cue.pan), (int(.042*SR), .093, -.54), (int(.079*SR), .064, .62)]
    for j, x in enumerate(mono(cue, seed, len(left)-cue.sample)):
        for offset, level, pan in taps:
            pos = cue.sample + offset + j
            if pos >= len(left):
                continue
            vol = x*cue.gain*level
            left[pos] += vol*math.sqrt((1-pan)*.5)
            right[pos] += vol*math.sqrt((1+pan)*.5)


def atmosphere(left, right, seed):
    # Low-level patch of outdoor air: it crosses cuts without discontinuity.
    rng = random.Random(seed+4637)
    for buf in (left, right):
        s, p = 0., 0.
        for i in range(len(buf)):
            s += .087*(rng.uniform(-1, 1)-s)
            p += .009*(s-p)
            buf[i] += .011*(s-p)*(1 + .18*math.sin(i*TAU*.44/SR))


def master(channels):
    """High-pass at 24 Hz, fade first/last 20 ms and soft peak limit (−2 dBFS)."""
    peak = 0.
    for buf in channels:
        prev, hp = 0., 0.
        a = math.exp(-TAU*24/SR)
        for i, x in enumerate(buf):
            hp = a*(hp+x-prev)
            prev = x
            fade = min(1.,i/(SR*.02),(len(buf)-1-i)/(SR*.02))
            buf[i] = hp*fade
            peak = max(peak,abs(buf[i]))
    if not 1.e-8 < peak < 10 or not math.isfinite(peak):
        raise ValueError('Unexpected pre-limit peak')
    ceiling = 10**(-2/20)
    gain = min(1.7, 1.16/peak)
    data = array('h')
    sq = 0.
    for frame in zip(*channels):
        for x in frame:
            v = ceiling * math.tanh(gain*x)
            sq += v*v
            data.append(round(32767*v))
    stats = dict(sample_peak_dbfs=round(20*math.log10(max(map(abs,data))/32767),3),
                 rms_dbfs=round(10*math.log10(sq/len(data)),3))
    if sys.byteorder != 'little':
        data.byteswap()
    return data.tobytes(),stats


def wav(target, data):
    with wave.open(target, 'wb') as fp:
        fp.setnchannels(2)
        fp.setsampwidth(2)
        fp.setframerate(SR)
        fp.writeframes(data)


def on_selected_runner():
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    expected = os.environ.get('BLENDER_CI_ALLOWED_REPOSITORY','')
    return (os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('CI') == 'true'
            and repo.count('/') == 1 and all(repo.split('/')) and repo.lower() == expected.lower())


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True, help='new WAV under RUNNER_TEMP')
    p.add_argument('--seed', type=int, default=DEFAULT_SEED)
    args=p.parse_args()
    if not on_selected_runner() or not os.environ.get('RUNNER_TEMP'):
        p.error('Run the soundtrack inside the selected GitHub Actions repository only.')
    path=args.output.resolve()
    info = path.with_suffix('.json')
    if (path.suffix.lower() != '.wav' or not path.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve())
            or path.exists() or info.exists()):
        p.error('Output must be a new WAV/JSON pair inside RUNNER_TEMP.')
    timeline = cues(args.seed)
    left,right = (array('d',[0.])*SAMPLES for _ in range(2))
    atmosphere(left,right,args.seed)
    for c in timeline:
        add_event(left,right,c,args.seed)
    pcm,stats=master((left,right))
    if len(pcm) != SAMPLES*4:
        raise RuntimeError("PCM length mismatch")
    path.parent.mkdir(parents=True, exist_ok=True)
    wav(str(path),pcm)
    with wave.open(str(path),'rb') as probe:
        if (probe.getnchannels(),probe.getsampwidth(),probe.getframerate(),probe.getnframes()) != (2,2,SR,SAMPLES):
            raise RuntimeError("Unexpected WAV layout")
    meta=dict(track='Original synthetic foley; no source audio, speech or music', seed=args.seed, fps=FPS,
              zero_based=True, sample_rate=SR, samples_per_channel=SAMPLES, frames=FRAMES, **stats,
              cues=[dict(**asdict(c),start_sample=c.sample) for c in timeline])
    info.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()
