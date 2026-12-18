"""The fact gate reads a long script in chunks, and a gate that read nothing is never LOCKED (the salad-oil run's
one-call extraction hit max_tokens and the gate locked a 1,900-word script with zero claims checked)."""
from studio.factcheck import gate as G
from studio.script_engine import pairs as P


class _Ck:
    def step(self, name, schema, fn):
        return fn()


def _gate(fail_chunks=()):
    g = G.FactGate.__new__(G.FactGate)
    g.notes, g.ck, g.calls = [], _Ck(), []

    def call(sp, dp, facts, a=0, b=None):
        g.calls.append((a, b))
        if a in fail_chunks:
            raise RuntimeError("hit max_tokens")
        return G.Claims(claims=[G.Claim(id="C01", sentence=i, kind="event", claim=sp[i], spoken_span=sp[i],
                                        display_span=dp[i], quote="", on_screen=False, fact_ids=[], priority="normal")
                                for i in range(a, b)])
    g._extract_call = call
    return g


def _pair(n):
    text = " ".join(f"Sentence number {i} says a thing happened." for i in range(n))
    return P.ScriptPair.from_text(text, text)


def test_long_script_is_extracted_in_chunks_with_unique_ids():
    g = _gate()
    c = g.extract(_pair(100), "")
    assert g.calls == [(0, 45), (45, 90), (90, 100)]
    assert len(c.claims) == 100 and len({x.id for x in c.claims}) == 100


def test_a_failed_chunk_is_noted_and_the_rest_still_read():
    g = _gate(fail_chunks={45})
    c = g.extract(_pair(100), "")
    assert {x.sentence for x in c.claims} >= set(range(45)) | set(range(90, 100))
    assert any(n.startswith("claim extraction failed for sentences 45-89") for n in g.notes)
