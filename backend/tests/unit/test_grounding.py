from app.domain.grounding import change_supported, ground, phrase_in
from app.domain.promise import Field
from tests.fakes import REP_LINE, draft


def test_grounded_draft_keeps_details() -> None:
    result = ground(draft(), REP_LINE)
    assert result is not None
    assert result.reference == "4729"
    assert result.due_text == "by noon tomorrow"


def test_evidence_not_in_transcript_rejects_the_promise() -> None:
    assert ground(draft(evidence="We'll refund you forty dollars"), REP_LINE) is None


def test_evidence_match_ignores_case_and_punctuation() -> None:
    evidence = "we'll email you, by noon tomorrow; showing that a van with a ramp has been assigned"
    assert ground(draft(evidence=evidence), REP_LINE) is not None


def test_invented_details_are_blanked() -> None:
    result = ground(
        draft(
            reference="9999",
            amount_minor=4000,
            currency="USD",
            rep_first_name="Dana",
            due_text="by Monday",
        ),
        REP_LINE,
    )
    assert result is not None
    assert result.reference is None
    assert result.amount_minor is None
    assert result.currency is None
    assert result.rep_first_name is None
    assert result.due_text is None


def test_amount_in_words_is_grounded() -> None:
    transcript = "We'll refund forty dollars to your card by Friday."
    result = ground(
        draft(
            evidence="We'll refund forty dollars to your card by Friday",
            amount_minor=4000,
            currency="usd",
            due_text="by Friday",
            reference=None,
        ),
        transcript,
    )
    assert result is not None
    assert result.amount_minor == 4000
    assert result.currency == "USD"


def test_digits_in_action_must_be_heard() -> None:
    assert ground(draft(what="an email about van 12"), REP_LINE) is None


def test_phrase_in_tolerates_one_changed_word() -> None:
    assert phrase_in(
        "we will email you by noon tomorrow showing",
        "We'll email you by noon tomorrow showing that",
    )
    assert not phrase_in("refund", REP_LINE)


def test_change_needs_new_value_in_recent_speech() -> None:
    recent = "Sorry, the last two digits are nine two. It's four seven nine two."
    assert change_supported(Field.REFERENCE, "4729", "4792", recent)
    assert not change_supported(Field.REFERENCE, "4729", "4792", "Thanks, that's all")
    # The extractor may not rephrase a field nobody corrected.
    assert not change_supported(
        Field.WHAT,
        "an email showing a van with a ramp is assigned",
        "a confirmation email about the accessible vehicle",
        recent,
    )
    assert not change_supported(Field.PARTY, "company", "user", recent)


def test_spelled_alphanumeric_reference_is_grounded() -> None:
    from app.domain.grounding import reference_in

    assert reference_in("KL7701", "Your case number is K L seven seven zero one.")
    assert reference_in("KL-7701", "case KL7701")
    assert not reference_in("KL7702", "Your case number is K L seven seven zero one.")
