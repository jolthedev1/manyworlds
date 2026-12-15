from studio.slate_audit import audit_slate, script_similarity, title_shape


def test_titles_with_one_skeleton_share_a_shape():
    a = title_shape("Why United Is Secretly Worth $22 Billion")
    b = title_shape("Why Delta Is Secretly Worth $9 Billion")
    c = title_shape("The airline that became a bank")
    assert a == b and a != c


def test_swapped_names_and_numbers_read_as_the_same_script():
    a = ("In 2020 United had a problem. Its planes were parked and it burned $40 million a day. "
         "So it went to the lenders and offered them the miles.")
    b = ("In 2021 Hertz had a problem. Its cars were parked and it burned $9 million a day. "
         "So it went to the lenders and offered them the cars.")
    c = "Grocery stores make almost nothing on food. The money is in the real estate under them."
    assert script_similarity(b, a) > 0.35
    assert script_similarity(c, a) < 0.1


def test_shared_intro_does_not_count():
    intro = "Welcome back to the ledger where we follow the money. "
    a = intro + "Costco makes its profit on membership fees, not on the goods it sells."
    b = intro + "Cruise lines borrow against ships that are worth less every single year."
    boiler = {intro.strip().lower()}
    assert script_similarity(b, a, boiler) < 0.1


def test_slate_scores_follow_the_policy_bands():
    tmpl = "Why {} Is Secretly Worth ${} Billion"
    varied = ["The airline that became a bank", "Costco's real product is a card",
              "How cruise lines borrow against rust", "Grocery stores are landlords"]
    repetitive = [{"id": f"r{k}", "title": tmpl.format(n, k + 3)} for k, n in
                  enumerate(["United", "Delta", "Costco", "Hertz", "Marriott", "Ford"])]
    res = audit_slate(repetitive)
    assert res.score == 100 and res.band == "high" and len(res.rules[0].hits) == 6
    ok = audit_slate([{"id": f"v{k}", "title": t} for k, t in enumerate(varied)])
    assert ok.score == 0 and ok.band == "low"


def test_newest_videos_moving_away_lowers_a_level():
    tmpl = "Why {} Is Secretly Worth ${} Billion"
    old = [{"id": f"o{k}", "title": tmpl.format("Brand", k)} for k in range(12)]
    new = [{"id": f"n{k}", "title": t} for k, t in enumerate(
        ["The airline that became a bank", "Costco's real product is a card", "Grocery stores are landlords",
         "How cruise lines borrow against rust", "Hotels don't own hotels", "Gift cards are free loans",
         "Your bank wants you to overdraw", "Insurers are investment funds", "Casinos sell time",
         "Theme parks sell lines"])]
    res = audit_slate(old + new)  # 12 of 22 share a shape (over half) but none of the newest ten do
    assert res.rules[0].score == 60
