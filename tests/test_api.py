"""The parts of the client that need no network."""

from custom_components.humblebrag.api import escape_little_text, parse_activity

# Trimmed from LinkedIn's Member Changelog docs: someone else messaging the owner.
RECEIVED_MESSAGE = {
    "owner": "urn:li:person:2qXA98-mVk",
    "resourceId": "0-UzY2",
    "method": "CREATE",
    "activity": {
        "author": "urn:li:person:kAq_1ptj-v",
        "thread": "urn:li:messagingThread:0-NjU5",
        "content": {
            "format": "TEXT",
            "fallback": "Hello back to Sales Navigator inbox",
            "content": {"string": "Hello back to Sales Navigator inbox"},
        },
    },
    "resourceName": "messages",
    "actor": "urn:li:person:kAq_1ptj-v",
    "activityId": "c86c3c71",
    "processedAt": 1574449662997,
    "capturedAt": 1574449632331,
    "processedActivity": {
        "author~": {"localizedFirstName": "Jo", "localizedLastName": "Recruiter"},
    },
    "id": 978988628,
}


def test_escape_keeps_hashtags_and_escapes_markup() -> None:
    """Parentheses would otherwise truncate the post."""
    assert (
        escape_little_text("Solar (42 kWh) beat me_myself @ 3pm #energy #1")
        == "Solar \\(42 kWh\\) beat me\\_myself \\@ 3pm #energy #1"
    )


def test_escape_lone_hash_is_literal() -> None:
    """A # not starting a word is not a hashtag."""
    assert escape_little_text("we're # 1 and C# rocks") == "we're \\# 1 and C\\# rocks"


def test_escape_backslash() -> None:
    """Backslashes are escaped too."""
    assert escape_little_text("a\\b") == "a\\\\b"


def test_received_message() -> None:
    """Actor differs from owner, so it was received."""
    activity = parse_activity(RECEIVED_MESSAGE)
    assert activity.kind == "message_received"
    assert activity.actor_name == "Jo Recruiter"
    assert activity.text == "Hello back to Sales Navigator inbox"
    assert activity.thread == "urn:li:messagingThread:0-NjU5"
    assert activity.activity_id == "c86c3c71"


def test_sent_message() -> None:
    """Actor is the owner, so it was sent."""
    element = {**RECEIVED_MESSAGE, "actor": RECEIVED_MESSAGE["owner"]}
    assert parse_activity(element).kind == "message_sent"


def test_other_kinds() -> None:
    """Resource names map onto the kinds automations use."""
    base = {"owner": "a", "actor": "a", "activityId": "x", "processedAt": 1}
    for resource, kind in [
        ("invitations", "invitation_sent"),
        ("socialActions/likes", "reaction"),
        ("reactions", "reaction"),
        ("socialActions/comments", "comment"),
        ("ugcPosts", "post"),
        ("memberFollows", "other"),
    ]:
        assert parse_activity({**base, "resourceName": resource}).kind == kind


def test_long_text_is_snipped() -> None:
    """Event data stays small."""
    element = {
        **RECEIVED_MESSAGE,
        "activity": {"content": {"content": {"string": "x" * 2000}}},
    }
    assert len(parse_activity(element).text) == 500


def test_unprocessable_event_still_parses() -> None:
    """LinkedIn marks fields it could not process; we must not crash."""
    activity = parse_activity(
        {
            "activity": {},
            "activityId": "81fa",
            "actor": "urn:li:person:sFrA4B1w3F",
            "method": "UPDATE",
            "owner": "urn:li:person:sFrA4B1w3F",
            "processedActivity": {"message": "Unable to process this event."},
            "processedAt": 1494368009776,
            "resourceId": "Unable_to_process_this_field.",
            "resourceName": "mockSimpleKeyCollection",
        }
    )
    assert activity.kind == "other"
    assert activity.text is None
