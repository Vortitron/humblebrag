# Humblebrag

**Your house, on LinkedIn.** A Home Assistant integration that lets your home post to LinkedIn as you (the house can even write its own humblebrags), and that tells your home what is happening on your LinkedIn.

> I'm thrilled to announce that the solar panels and I generated 42 kWh today.
>
> It wasn't easy. There were clouds.
>
> But here's what the sun taught me about leadership: show up, every single day, even when nobody is watching.
>
> Agree? ☀️ #Solar #Resilience #Leadership

## Useful, or silly?

Mostly silly. Two parts are genuinely useful:

- **A LinkedIn message is a Home Assistant event.** LinkedIn's API normally won't give you your inbox. EU law (the Digital Markets Act) makes LinkedIn give members in the EEA and Switzerland access to their own activity, and this integration polls that feed. A new message, invitation, comment or reaction fires an event you can automate on, for example to flash a lamp when a recruiter says "opportunity".
- **Posting from automations.** For example, share a project update when a build finishes, or post a camera snapshot.

The rest is a joke, but a shareable one: `humblebrag.brag` has your AI turn a dull fact ("the dishwasher finished") into LinkedIn-influencer prose.

## What you get

**Posting sign-in** (Share on LinkedIn):

| | |
|---|---|
| `notify.…_post` | `notify.send_message` publishes a post. The title becomes the first line. |
| `humblebrag.post` | Post text, with an optional camera or image snapshot. Returns the post URL. |
| `humblebrag.brag` | Turns a fact into a post with your [AI Task](https://www.home-assistant.io/integrations/ai_task/) entity. Styles: humblebrag, thought leader, humbled & grateful, broetry, plain. It **returns the text and does not post** unless you set `publish: true`. |
| `sensor.…_sign_in_expires` | Posting tokens last 60 days. Use this to remind yourself to sign in again. |

**Activity sign-in** (Member Data Portability, EEA and Switzerland only):

| | |
|---|---|
| `humblebrag_activity` event | One event per new item, with `kind` (`message_received`, `message_sent`, `invitation_received`, `invitation_sent`, `reaction`, `comment`, `post`, `other`), `actor_name`, `text`, `thread`, `captured_at`. |
| `event.…_activity` | The same, as an event entity. It carries no message text, so text never reaches the recorder. |
| Sensors | Counts over the last 24 hours (messages received, invitations, reactions, comments, posts), plus who messaged you last. |

The feed is polled every 15 minutes by default (change it in the options, minimum 5). LinkedIn processes events with a delay, so expect minutes, not seconds.

## Privacy

- Posts go live straight away. They are visible to your **connections** by default; you can change that per call or in the options.
- `brag` sends the fact, and any image you attach, to whichever AI provider your AI Task entity uses. The prompt tells the AI not to invent numbers and not to name the people who live in the house or say where it is. Check the text before you publish anyway (see the approval example below).
- Activity text appears only in the `humblebrag_activity` bus event. The entities hold counts and names.
- Everything runs in your Home Assistant. Nothing goes through a third-party server.

## Setup

LinkedIn makes you create your own developer app, and the activity feed needs a second app, because each LinkedIn app is tied to one company page and the activity product only accepts LinkedIn's own placeholder page.

1. Install with HACS (add this repository as a custom repository), or copy `custom_components/humblebrag` into your config folder. Then restart.
2. **Posting app.** At [linkedin.com/developers/apps](https://www.linkedin.com/developers/apps), create an app. It needs a company page you administer. Under **Products**, request **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**; both are approved instantly. Under **Auth**, add `https://my.home-assistant.io/redirect/oauth` as an authorized redirect URL.
3. **Activity app (optional, EEA/CH).** Create a second app and choose the company page **[Member Data Portability (Member) Default Company](https://www.linkedin.com/company/member-data-portability-member-default-company)**. Request **Member Data Portability API (Member)**, and add the same redirect URL.
4. In Home Assistant, go to **Settings → Devices & services → Add integration → Humblebrag**. Choose *Let the house post as me* or *Tell the house about my LinkedIn activity*. When asked, enter that app's Client ID and Secret, and give the credential a name that says which app it is.
5. When a token runs out, Home Assistant asks you to sign in again. LinkedIn doesn't give self-serve apps refresh tokens. Posting tokens last 60 days; activity tokens last about a year.

## Examples

### Weekly solar humblebrag, with an approval tap

```yaml
alias: Weekly solar humblebrag
triggers:
  - trigger: time
    at: "18:00:00"
conditions:
  - condition: time
    weekday: fri
actions:
  - action: humblebrag.brag
    data:
      config_entry_id: YOUR_POSTING_ENTRY_ID
      fact: "The solar panels made {{ states('sensor.solar_energy_this_week') }} kWh this week."
      style: humblebrag
    response_variable: brag
  - action: notify.mobile_app_your_phone
    data:
      title: Post this to LinkedIn?
      message: "{{ brag.text }}"
      data:
        actions:
          - action: HUMBLEBRAG_POST
            title: Post it
  - wait_for_trigger:
      - trigger: event
        event_type: mobile_app_notification_action
        event_data:
          action: HUMBLEBRAG_POST
    timeout: "02:00:00"
    continue_on_timeout: false
  - action: humblebrag.post
    data:
      config_entry_id: YOUR_POSTING_ENTRY_ID
      message: "{{ brag.text }}"
```

### Recruiter lamp

```yaml
alias: Recruiter lamp
triggers:
  - trigger: event
    event_type: humblebrag_activity
    event_data:
      kind: message_received
conditions:
  - "{{ 'opportunity' in (trigger.event.data.text or '') | lower }}"
actions:
  - action: light.turn_on
    target:
      entity_id: light.office
    data:
      color_name: red
      flash: long
```

### Doomscroll guard

```yaml
alias: Go outside
triggers:
  - trigger: numeric_state
    entity_id: sensor.linkedin_activity_reactions_24_h
    above: 30
actions:
  - action: tts.speak
    target:
      entity_id: tts.home_assistant_cloud
    data:
      media_player_entity_id: media_player.kitchen
      message: You have liked thirty LinkedIn posts today. The sun is out.
```

### The garden cam has thoughts

```yaml
action: humblebrag.brag
data:
  config_entry_id: YOUR_POSTING_ENTRY_ID
  fact: "A fox walked across the lawn this morning."
  image_entity: camera.garden
  alt_text: A fox crossing a garden lawn
  style: thought_leader
  publish: true
```

## Development

```bash
uv venv -p 3.13 .venv && uv pip install -r requirements-test.txt
.venv/bin/pytest
```

Not affiliated with or endorsed by LinkedIn. LinkedIn is a trademark of LinkedIn Corporation.
