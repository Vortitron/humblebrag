"""Constants for Humblebrag."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "humblebrag"

OAUTH2_AUTHORIZE: Final = "https://www.linkedin.com/oauth/v2/authorization"
OAUTH2_TOKEN: Final = "https://www.linkedin.com/oauth/v2/accessToken"

# Each LinkedIn developer app can only hold the products its company page
# allows, so posting and reading your own activity need two separate apps,
# and therefore two config entries of different kinds.
CONF_KIND: Final = "kind"
KIND_POST: Final = "post"
KIND_ACTIVITY: Final = "activity"

SCOPES: Final = {
    # "Share on LinkedIn" + "Sign In with LinkedIn using OpenID Connect".
    # openid/profile are only there to learn who "me" is (the post author).
    KIND_POST: ["openid", "profile", "w_member_social"],
    # "Member Data Portability API (Member)" — EEA and Switzerland only.
    KIND_ACTIVITY: ["r_dma_portability_self_serve"],
}

CONF_PERSON_URN: Final = "person_urn"
CONF_VISIBILITY: Final = "visibility"
CONF_SCAN_MINUTES: Final = "scan_minutes"

VISIBILITY_PUBLIC: Final = "PUBLIC"
VISIBILITY_CONNECTIONS: Final = "CONNECTIONS"
VISIBILITIES: Final = [VISIBILITY_CONNECTIONS, VISIBILITY_PUBLIC]
DEFAULT_VISIBILITY: Final = VISIBILITY_CONNECTIONS

# LinkedIn asks for no more than hourly per member; one person every
# 15 minutes is still a handful of calls an hour.
DEFAULT_SCAN_MINUTES: Final = 15
MIN_SCAN_MINUTES: Final = 5

# How far back the activity sensors count.
ACTIVITY_WINDOW: Final = timedelta(hours=24)

EVENT_ACTIVITY: Final = f"{DOMAIN}_activity"

KIND_MESSAGE_RECEIVED: Final = "message_received"
KIND_MESSAGE_SENT: Final = "message_sent"
KIND_INVITATION_RECEIVED: Final = "invitation_received"
KIND_INVITATION_SENT: Final = "invitation_sent"
KIND_REACTION: Final = "reaction"
KIND_COMMENT: Final = "comment"
KIND_POST_CREATED: Final = "post"
KIND_OTHER: Final = "other"

ACTIVITY_KINDS: Final = [
    KIND_MESSAGE_RECEIVED,
    KIND_MESSAGE_SENT,
    KIND_INVITATION_RECEIVED,
    KIND_INVITATION_SENT,
    KIND_REACTION,
    KIND_COMMENT,
    KIND_POST_CREATED,
    KIND_OTHER,
]

STYLE_HUMBLEBRAG: Final = "humblebrag"
STYLE_THOUGHT_LEADER: Final = "thought_leader"
STYLE_GRATEFUL: Final = "grateful"
STYLE_BROETRY: Final = "broetry"
STYLE_PLAIN: Final = "plain"
STYLES: Final = [
    STYLE_HUMBLEBRAG,
    STYLE_THOUGHT_LEADER,
    STYLE_GRATEFUL,
    STYLE_BROETRY,
    STYLE_PLAIN,
]

# LinkedIn's commentary limit is 3000 characters.
MAX_POST_LENGTH: Final = 3000
