# Zahra's Apparel - Instagram content system

Builds branded posts (cream background, logo on top, colour details), writes captions and hashtags,
and posts them to Instagram on a fixed weekly schedule.

| Day | Post |
|---|---|
| Monday | single post |
| Tuesday | carousel of 5 |
| Wednesday | single post |
| Thursday | reel (fast glimpses of the catalogue) |
| Friday | single post |

Every design is used once before any repeats. New photos added to `catalogue/` are queued first.

## How it runs
- **Build next week's posts**: every Sunday, builds the next Monday-Friday pack into `output/`.
- **Post to Instagram**: every weekday at 6:00 PM Pakistan time (13:00 UTC), posts that day's item.
  WhatsApp number used in captions: +92 333 3619916 (change `WHATSAPP` in `zahras.py`).
  It only posts for real once the two secrets below exist.

## One-time Instagram setup
1. The Instagram account must be a Business or Creator account linked to a Facebook Page.
2. Create a Meta developer app with the Instagram Graph API, and generate a long-lived access token
   with the `instagram_basic` and `instagram_content_publish` permissions.
3. In this repo: Settings -> Secrets and variables -> Actions -> New repository secret, add:
   - `IG_USER_ID` - the Instagram professional account ID
   - `IG_ACCESS_TOKEN` - the long-lived token (renew before it expires, about every 60 days)
4. Actions tab -> "Post to Instagram" -> Run workflow, leave "dry run" on, and check the log.
   Untick dry run only when you want a real post.

## Files
- `designs.csv` - one row per design: name, colours, details, and `include` (yes/no).
- `catalogue/` - design photos.
- `zahras.py` - builds the posts and captions.
- `publish_instagram.py` - publishes to Instagram.
