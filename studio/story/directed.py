"""The directed script: assembled from sequence drafts, rendered for people, TTS and the old consumers.

    assemble(...)            SequenceDrafts (author self-labels) -> DirectedScriptV4 (one object per sentence)
    shooting_script_md(s)    the human-readable table (time, VO, visual, sound/delivery, loops, facts)
    tts_text(s)              the narration with SSML-like breaks and emphasis for the voice stage
    plain_texts(s)           final.txt / final_display.txt (what studio.factcheck and the old tools read)
    to_voice_directed(s)     studio.schemas.voice.DirectedScript, the format studio.make and the back end consume
    from_lines(...)          a script given as plain text (ep02 final.txt, the champion) -> DirectedScriptV4
"""

from __future__ import annotations

import re

from ..script_engine import text as T
from .schemas import (Architecture, Delivery, DirectedScriptV4, DirectedSentence, DParagraph, LoopEvent, SequenceDraft)


def _events(ev: list[str]) -> tuple[list[LoopEvent], list[str]]:
    loops, reveals = [], []
    for e in ev or []:
        e = e.strip()
        m = re.match(r"^([+~\-])(L\d+[a-z]?)$", e)
        if m:
            loops.append(LoopEvent(op={"+": "open", "~": "raise", "-": "close"}[m.group(1)], id=m.group(2)))
            continue
        m = re.match(r"^([PR]):(R\d+[a-z]?)$", e)
        if m:
            reveals.append(f"{m.group(1)}:{m.group(2)}")
    return loops, reveals


def assemble(*, story_id: str, title: str, promise: str, arch: Architecture | None,
             drafts: list[tuple[str, SequenceDraft]], wpm: int = 155, series: str = "") -> DirectedScriptV4:
    qtext = {lp.id: lp.question for lp in (arch.loops if arch else [])}
    out: list[DirectedSentence] = []
    pn = 0
    for seq_id, d in drafts:
        for para in d.paragraphs:
            pieces = []
            for s in para.sentences:
                parts = T.sentences(s.vo.strip()) or ([s.vo.strip()] if s.vo.strip() else [])
                for k, vo in enumerate(parts):
                    pieces.append((vo, s if k == 0 else None, s))
            if not pieces:
                continue
            pn += 1
            for k, (vo, lab, src) in enumerate(pieces):
                loops, reveals = _events(lab.ev if lab else [])
                for e in loops:
                    e.q = qtext.get(e.id, "")
                out.append(DirectedSentence(
                    id=f"P{pn:02d}.s{k + 1}", t_start=0, t_end=0, vo=vo, display=vo, beat=f"P{pn:02d}", sequence=seq_id,
                    link=para.link if k == 0 else None, loops=loops, reveals=reveals, facts=list(src.f),
                    scene=bool(src.scene), spine_cue=(lab.spine if lab else ""), spine_word=(lab.spine_word if lab else "")))
    s = DirectedScriptV4(story_id=story_id, title=title, promise=promise, series=series, wpm=wpm, sentences=out,
                         logline=arch.logline if arch else "", thesis=arch.thesis if arch else "",
                         metaphor_family=arch.visual.metaphor_family if arch else "",
                         spine_name=arch.visual.spine_name if arch else "",
                         spine_states=arch.visual.spine_states if arch else [],
                         characters=[c.name for c in arch.characters] if arch else [],
                         protagonist=(arch.protagonist().name if arch and arch.protagonist() else ""),
                         loops=arch.loops if arch else [], reveals=arch.reveals if arch else [],
                         embargo=arch.embargo if arch else [])
    from .checks import retime
    return retime(s)


def to_drafts(s: DirectedScriptV4) -> list[tuple[str, SequenceDraft]]:
    """The inverse of assemble (for repairs that work on the author's format)."""
    from .schemas import DSentence
    out: list[tuple[str, SequenceDraft]] = []
    for p in s.paragraphs():
        seq = p[0].sequence
        para = DParagraph(link=p[0].link or "OPEN", sentences=[DSentence(
            vo=x.vo, ev=[{"open": "+", "raise": "~", "close": "-"}[e.op] + e.id for e in x.loops] + list(x.reveals),
            f=list(x.facts), spine=x.spine_cue, spine_word=x.spine_word, scene=x.scene) for x in p])
        if out and out[-1][0] == seq:
            out[-1][1].paragraphs.append(para)
        else:
            out.append((seq, SequenceDraft(paragraphs=[para], value_shift="")))
    return out


def numbered(s: DirectedScriptV4, with_labels: bool = True) -> str:
    """The script as the author sees it in repair prompts: one sentence per line, global index, labels."""
    L = []
    cur = None
    for i, x in enumerate(s.sentences):
        if x.beat != cur:
            cur = x.beat
            L.append(f"\n## {x.beat} ({x.sequence}, {T.mmss(x.t_start)}, link {x.link or 'OPEN'})")
        lab = ""
        if with_labels:
            ev = [{"open": "+", "raise": "~", "close": "-"}[e.op] + e.id for e in x.loops] + x.reveals
            lab = f"  [{' '.join(ev)}{' F:' + ','.join(x.facts) if x.facts else ''}{' scene' if x.scene else ''}" \
                  f"{' ' + x.spine_cue if x.spine_cue else ''}]"
        L.append(f"{i}: {x.vo}{lab}")
    return "\n".join(L).strip()


def plain_texts(s: DirectedScriptV4) -> tuple[str, str]:
    sp = "\n\n".join(" ".join(x.vo for x in p) for p in s.paragraphs())
    dp = "\n\n".join(" ".join(x.display or x.vo for x in p) for p in s.paragraphs())
    return sp, dp


def tts_text(s: DirectedScriptV4) -> str:
    """Narration for the voice stage: <break time="0.6s"/> for pauses, *word* for stress, [slow]/[brisk] pace tags
    per sentence. Paragraphs are blank-line separated."""
    out = []
    for p in s.paragraphs():
        parts = []
        for x in p:
            d = x.delivery
            t = x.vo
            for w in sorted(set(d.stress), key=len, reverse=True):
                if w.strip():
                    t = re.sub(r"(?<![\w*])" + re.escape(w) + r"(?![\w*])", f"*{w}*", t, count=1)
            if d.pace != "normal":
                t = f"[{d.pace}] {t}"
            if d.pause_before_s >= 0.3:
                t = f'<break time="{d.pause_before_s:.1f}s"/> {t}'
            if d.pause_after_s >= 0.4:
                t = f'{t} <break time="{d.pause_after_s:.1f}s"/>'
            parts.append(t)
        out.append(" ".join(parts))
    return "\n\n".join(out) + "\n"


def excerpt(s: DirectedScriptV4, seconds: float = 90.0) -> DirectedScriptV4:
    """The opening `seconds` (whole sentences) as its own script: the owner listens to this first."""
    keep = [x for x in s.sentences if x.t_start < seconds]
    return s.model_copy(update={"sentences": keep})


def shooting_script_md(s: DirectedScriptV4) -> str:
    L = [f"# {s.title}", "", f"*{s.promise}*", "", f"Logline: {s.logline}", "", f"Metaphor family: {s.metaphor_family}. "
         f"Spine: {s.spine_name}.", "", "Loop events: +L opens, ~L re-arms, -L closes. P:R plants a reveal, R:R pays it.", "",
         "| t | VO | Visual (engine: what) | On screen | Sound / delivery | Loops | Facts |", "|---|---|---|---|---|---|---|"]
    for x in s.sentences:
        v = x.visual
        vis = f"{v.engine}: {v.what}" if v else ""
        if v and v.spine:
            vis += f" (spine {v.spine.from_ or '?'}->{v.spine.to} on '{v.spine.on_word}')"
        if v and v.builds:
            vis += "; builds: " + "; ".join(v.builds)
        if v and v.doc_quote:
            vis += f"; DOC QUOTE ({v.doc_quote.source}): \"{v.doc_quote.text}\""
        snd = ", ".join(filter(None, [x.audio.music, *x.audio.sfx]))
        d = x.delivery
        dl = ", ".join(filter(None, [d.pace if d.pace != "normal" else "", f"stress {'/'.join(d.stress)}" if d.stress else "",
                                     f"pause {d.pause_after_s:.1f}s" if d.pause_after_s >= 0.4 else "", d.note]))
        ev = " ".join([{"open": "+", "raise": "~", "close": "-"}[e.op] + e.id for e in x.loops] + x.reveals)
        cells = [T.mmss(x.t_start), x.vo, vis, " / ".join(v.on_screen) if v else "", "; ".join(filter(None, [snd, dl])), ev,
                 ",".join(x.facts)]
        L.append("| " + " | ".join(c.replace("|", "/").replace("\n", " ") for c in cells) + " |")
    L += ["", "## Loop ledger", "", "| Loop | Question | Kind |", "|---|---|---|"]
    L += [f"| {lp.id} | {lp.question} | {lp.kind} |" for lp in s.loops]
    return "\n".join(L) + "\n"


def to_voice_directed(s: DirectedScriptV4, *, video_id: str, channel: str, voice_id: str):
    """The format studio.make and the back end consume (studio.schemas.voice.DirectedScript), one section per
    sequence and one line per sentence. Every v4 field rides along in the line's optional fields (schema 1.1)."""
    from ..schemas.voice import DirectedLine, DirectedScript, DirectedSection
    secs: list[DirectedSection] = []
    for x in s.sentences:
        v = x.visual
        pace = {"slow": 0.9, "brisk": 1.1}.get(x.delivery.pace)
        line = DirectedLine(
            text=x.vo, direction=x.delivery.note, pause_after=min(3.0, max(0.0, x.delivery.pause_after_s)),
            emphasis=list(x.delivery.stress), visual_cue=(f"SHOW: {v.engine}: {v.what}" if v else ""), pace=pace,
            sentence_id=x.id, display=x.display, fact_ids=list(x.facts), role=x.role,
            visual=v.model_dump(by_alias=True) if v else None, audio=x.audio.model_dump(),
            loops=[e.model_dump() for e in x.loops])
        if secs and secs[-1].id == x.sequence:
            secs[-1].lines.append(line)
        else:
            music = x.audio.music or None
            secs.append(DirectedSection(id=x.sequence, title=x.sequence, lines=[line], music=music))
    return DirectedScript(video_id=video_id, channel=channel, title=s.title, voice_id=voice_id, sections=secs)


def from_text(text: str, *, story_id: str, title: str, wpm: int = 155) -> DirectedScriptV4:
    """A plain-text script (paragraphs) as a directed script with no labels: for judging and reports."""
    out = []
    for pn, para in enumerate([p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()], 1):
        for k, vo in enumerate(T.sentences(" ".join(para.split()))):
            out.append(DirectedSentence(id=f"P{pn:02d}.s{k + 1}", t_start=0, t_end=0, vo=vo, display=vo,
                                        beat=f"P{pn:02d}", sequence="Q?", delivery=Delivery()))
    from .checks import retime
    return retime(DirectedScriptV4(story_id=story_id, title=title, promise="", wpm=wpm, sentences=out))
