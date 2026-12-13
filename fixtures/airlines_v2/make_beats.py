import json, sys
def stock(q, move="push_in", **kw):
    cam = {"move": move} | ({"from": 1.0, "to": 1.1} if move in ("push_in",) else {})
    return {"type": "stock", "prompt_or_query": q + ", no logos, no text", "camera": cam, "fallback": ["ai_still"], **kw}
def still(q, move="push_in", **kw):
    return {"type": "ai_still", "prompt_or_query": q + ", no logos, no text", "camera": {"move": move}, **kw}
def graphic(comp, props, bd, dim=0.6, blur=0.0, bdtype="stock"):
    return {"type": "motion_graphic", "graphic": {"component": comp, "props": props},
            "backdrop": {"type": bdtype, "query": bd + ", no logos, no text", "dim": dim, "blur": blur,
                         "fallback": ["ai_still"]}}
B = []
def beat(id, span, role, intent, shot, **kw): B.append({"id": id, "span": span, "role": role, "intent": intent, "shot": shot, **kw})

# --- cold open ---
beat("c01", "June 2020.", "hook", "Drop straight into the stillness of 2020.",
     stock("rows of grounded airliners parked in desert storage at dusk", "parallax",
           overlay={"kind": "date_stamp", "text": "June 2020"}))
beat("c02", "Hundreds of jets sit in the desert, wingtip to wingtip.", "hook", "Scale of the shutdown: jets packed wingtip to wingtip.",
     stock("aerial view of airliners packed wingtip to wingtip on a desert airfield"), transition_in="crossfade")
beat("c03", "United Airlines is burning cash every single day.", "setup", "Name the protagonist over an empty terminal.",
     {**stock("empty airport terminal at night, dark departure board", "pan_left"),
      "graphic_overlays": [{"on": "United", "graphic": {"component": "lower_third",
                            "props": {"title": "United Airlines", "subtitle": "Summer 2020 · burning cash daily"}}}]})
beat("c04", "So it goes to Wall Street and asks for billions.", "setup", "Where the money is: towers and a trading floor.",
     stock("glass office towers at night with a lit trading floor", "pan_right"), transition_in="crossfade")
beat("c05", "The lenders want collateral.", "open_loop", "The term sheet's empty collateral line: the question of the video.",
     graphic("document", {"title": "Summary of Terms", "issuer": "Secured term loan · recreation",
                          "page_label": "Page 1 of 14",
                          "lines": ["Borrower: the airline", "Facility: senior secured term loan",
                                    "Amount: to be agreed", "Collateral: see Schedule A",
                                    "Covenants: minimum liquidity"],
                          "highlight": {"line": 3, "text": "Collateral"}, "source": "Illustrative recreation"},
             "dim boardroom table with loan papers under a desk lamp at night"),
     sync=[{"on": "collateral.", "event": "highlight"}])
# --- stakes ---
beat("s01", "Normally that means planes.", "context", "Obvious collateral #1: the planes.",
     stock("wide dim aircraft hangar with a parked airliner"), energy="high", cut_snap="stress", transition_in="whip")
beat("s02", "Engines.", "context", "Obvious collateral #2.", stock("extreme close-up of jet engine fan blades", "static"),
     energy="high", cut_snap="stress")
beat("s03", "Landing slots.", "context", "Obvious collateral #3.", stock("runway approach lights at dusk", "pan_left"), energy="high")
beat("s04", "But nobody wants a grounded jet in a pandemic.", "escalation", "Why none of that works: idle, covered engines.",
     stock("jet engine wrapped in a protective cover inside a dim hangar"))
beat("s05", "If this loan fails, United runs out of runway.", "escalation", "Stakes: the end of the runway, into darkness.",
     stock("runway at night with lights receding into darkness", "pull_out"), picture_offset=0.4)
# --- mystery ---
beat("m01", "So United offers something else.", "open_loop", "A hand, a boarding pass: something small.",
     stock("close-up of hands holding a paper boarding pass at an airport gate"))
beat("m02", "Something you can't even touch.", "open_loop", "Intangible: the pass dissolves into light.",
     still("a boarding pass on a dark table dissolving into soft particles of light, cinematic"))
beat("m03", "And the lenders say yes.", "evidence", "The deal made the papers; hold in silence.",
     graphic("headline", {"publication": "The Financial Ledger", "headline": "Lenders back airline's unusual $6.8 billion loan",
                          "deck": "The collateral is not aircraft", "date": "June 2020", "style": "newspaper",
                          "highlight": "unusual", "source": "Illustrative recreation; generic masthead"},
             "folded newspapers on a desk in morning light", dim=0.45, blur=4),
     energy="hold", sync=[{"on": "yes.", "event": "highlight"}])
# --- reveal ---
beat("r01", "The collateral is its frequent flyer program.", "payoff", "The reveal: a loyalty card glowing in the dark.",
     still("a glowing loyalty membership card on a dark table, cinematic, rim light"),
     energy="hold", transition_in="dip_to_black")
beat("r02", "Appraisers put MileagePlus at about $22 billion.", "evidence", "The number lands on 'billion'.",
     {**still("macro of a membership card edge with gold bokeh", "push_in"),
      "graphic_overlays": [{"on": "$22", "graphic": {"component": "number_callout",
                            "props": {"value": 22, "from": 0, "prefix": "$", "suffix": "B", "decimals": 0,
                                      "label": "MileagePlus, appraised", "position": "left"}}}]},
     sync=[{"on": "billion.", "event": "land"}], picture_offset=0.9)
beat("r03", "That's more than the whole airline is worth on the stock market.", "evidence", "The share price slide that makes the gap real.",
     graphic("ticker", {"symbol": "UAL", "name": "United Airlines Holdings", "price": 35.0, "change_pct": -60.0,
                        "points": [88, 84, 70, 42, 30, 24, 28, 35], "date": "June 2020",
                        "source": "Illustrative; verify against exchange data"},
             "blurred trading screens in a dark room", dim=0.6, blur=8),
     sync=[{"on": "market.", "event": "land"}], picture_offset=0.3)
# --- escalation ---
beat("e01", "How can points", "escalation", "Fast: the gate.", stock("busy airport gate with travellers, motion blur", "pan_right"),
     energy="high", cut_snap="stress")
beat("e02", "be worth more", "escalation", "Fast: the card terminal.", stock("glowing card payment terminal close-up", "static"),
     energy="high", cut_snap="stress")
beat("e03", "than planes?", "escalation", "Fast: a phone wallet.", stock("smartphone wallet screen over a passport, close-up", "static"),
     energy="high")
beat("e04", "Because airlines don't give miles away.", "context", "The crowd: millions of members.",
     stock("busy departures hall wide shot with travellers", "pan_left"), transition_in="whip")
beat("e05", "They sell them.", "payoff", "Miles turned into money.",
     still("glowing coins pouring from the silhouette of an airliner, stylized illustration"))
beat("e06", "Banks buy them by the boatload, then hand them to card customers.", "evidence", "Who buys: a card tapped on a reader.",
     stock("credit card tapped on a payment reader, close-up"))
beat("e07a", "In 2024, Delta said", "evidence", "Set up the second company: a different airline's apron at night.",
     stock("night airport apron with a taxiing airliner, lights reflecting on wet tarmac", "pan_left"), transition_in="crossfade")
beat("e07", "its American Express deal brought in more than $7 billion.", "evidence",
     "The proof, highlighted on the number as it is spoken.",
     graphic("news_card", {"kind": "wire", "outlet": "Wire report", "speaker": "Delta Air Lines",
                           "text": "Delta says its American Express partnership brought in more than $7 billion in 2024.",
                           "date": "2024", "highlight": "more than $7 billion",
                           "source": "Company statement; verify before publishing"},
             "night airport apron with aircraft lights, bokeh", dim=0.65, blur=6),
     sync=[{"on": "$7", "event": "highlight"}])
# --- payoff ---
beat("p01", "Flying is a brutal business.", "context", "The hard part: a cockpit in rain.",
     stock("airliner cockpit at night on approach through rain, instrument glow", "push_in"), transition_in="crossfade")
beat("p02", "Fuel, crews and jets eat almost every fare.", "context", "Costs: refuelling at night.",
     stock("fuel truck refuelling an airliner at night", "pan_right"))
beat("p03a", "Miles are different.", "payoff", "The turn: from heavy metal to something weightless.",
     still("a single boarding pass floating in warm light above a dark runway, stylized", "push_in"))
beat("p03", "Cash up front, for a promise the airline controls.", "payoff",
     "The model in one picture: cash flows in, miles flow out.",
     graphic("route_map", {"title": "Who pays whom", "points": [{"x": 0.18, "y": 0.62, "label": "Bank"},
                                                               {"x": 0.5, "y": 0.34, "label": "Airline"},
                                                               {"x": 0.82, "y": 0.62, "label": "You"}],
                           "routes": [{"from": 0, "to": 1, "tone": "positive"}, {"from": 1, "to": 2, "dashed": True}],
                           "region_label": "Cash in, miles out"},
             "dark stylized night map texture with faint grid lines", dim=0.3, bdtype="ai_still"),
     sync=[{"on": "Cash", "event": "reveal", "target": "0"}, {"on": "promise", "event": "reveal", "target": "1"}])
beat("p04", "That's why the lenders said yes.", "payoff", "Loop closed: the parked jets again, now at dawn.",
     stock("rows of parked airliners at dawn, warm sunrise light"), energy="hold", transition_in="crossfade")
# --- exit ---
beat("x01", "Next time you board, look around.", "outro", "Back to the viewer: a cabin boarding.",
     stock("airplane cabin aisle as passengers board, warm light"))
beat("x02", "You're sitting inside a bank with wings.", "outro", "The title line, held.",
     still("airplane cabin interior in warm light, overhead bins shaped like vault doors, stylized"), energy="hold")

acts = [{"id": "cold_open", "name": "The desert, 2020", "start_beat": "c01", "music": "tense"},
        {"id": "stakes", "name": "Nothing to pledge", "start_beat": "s01", "music": "tense"},
        {"id": "mystery", "name": "Something you can't touch", "start_beat": "m01", "music": "curious"},
        {"id": "reveal", "name": "The collateral", "start_beat": "r01", "music": "reveal"},
        {"id": "escalation", "name": "Airlines sell miles", "start_beat": "e01", "music": "drive"},
        {"id": "payoff", "name": "The real business", "start_beat": "p01", "music": "resolve"}]
# Real-media searches, the way a researcher types them: the real place, thing or event first.
SEARCH = {
    "c01": ["Southern California Logistics Airport stored aircraft", "Victorville airport stored airliners",
            "aircraft boneyard desert"],
    "c02": ["Victorville airport aerial", "Pinal Airpark stored aircraft", "aircraft boneyard aerial"],
    "c03": ["United Airlines Boeing 777", "United Airlines terminal O'Hare", "empty airport terminal 2020"],
    "c04": ["Wall Street New York Stock Exchange", "Manhattan financial district skyline night", "NYSE trading floor"],
    "s01": ["Boeing 777 hangar maintenance", "airliner in hangar"],
    "s02": ["jet engine fan blades", "turbofan engine maintenance"],
    "s03": ["Chicago O'Hare airport runway", "airport runway approach lights", "Newark airport runway"],
    "s04": ["stored aircraft engine covers", "airliner storage engine cover"],
    "s05": ["airport runway at night", "runway lights night"],
    "m01": ["boarding pass airport gate", "passengers boarding gate"],
    "e01": ["airport gate passengers", "Denver International Airport concourse"],
    "e02": ["contactless payment terminal", "credit card payment terminal"],
    "e03": ["mobile wallet payment smartphone", "passport and boarding pass"],
    "e04": ["airport departures hall", "check-in hall airport"],
    "e06": ["credit card payment", "contactless card payment"],
    "e07a": ["Delta Air Lines Boeing night", "airliner taxiing at night"],
    "p01": ["airliner cockpit night approach", "cockpit instruments night"],
    "p02": ["aircraft refueling truck", "airliner refueling"],
    "p04": ["stored airliners sunrise", "Southern California Logistics Airport aircraft"],
    "x01": ["airplane cabin boarding passengers", "airliner cabin aisle"],
}
for b in B:
    if b["id"] in SEARCH:
        b["shot"]["search"] = SEARCH[b["id"]]
json.dump({"acts": acts, "beats": B}, open(sys.argv[1], "w"), indent=1)
print(len(B), "beats")
