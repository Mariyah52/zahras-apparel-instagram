"""Publish today's item from output/week-*/ to Instagram (Graph API).

Needs two secrets (GitHub repo -> Settings -> Secrets and variables -> Actions):
  IG_USER_ID       Instagram professional account ID
  IG_ACCESS_TOKEN  long-lived access token
Without them, or with DRY_RUN=1, it only prints what it would post.
"""
import datetime as dt, glob, json, os, sys, time, urllib.error, urllib.parse, urllib.request

GRAPH = "https://graph.facebook.com/v21.0"
ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("GITHUB_REPOSITORY", "")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
UID = os.environ.get("IG_USER_ID", "").strip()
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
DRY = bool(os.environ.get("DRY_RUN")) or not (UID and TOKEN)


def api(method, path, params):
    params = dict(params, access_token=TOKEN)
    body = urllib.parse.urlencode(params)
    if method == "GET":
        req = urllib.request.Request("%s/%s?%s" % (GRAPH, path, body))
    else:
        req = urllib.request.Request("%s/%s" % (GRAPH, path), data=body.encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit("Instagram API error %s: %s" % (e.code, e.read().decode()[:600]))


def raw_url(path):
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    return "https://raw.githubusercontent.com/%s/%s/%s" % (REPO, BRANCH, urllib.parse.quote(rel))


def wait_public(url):
    for _ in range(12):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30):
                return
        except Exception:
            time.sleep(10)
    sys.exit("Media URL is not reachable yet: " + url)


def wait_ready(cid):
    for _ in range(40):
        st = api("GET", cid, {"fields": "status_code"}).get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            sys.exit("Instagram could not process the media (%s)." % st)
        time.sleep(15)
    sys.exit("Timed out waiting for Instagram to process the media.")


def publish(creation_id):
    res = api("POST", "%s/media_publish" % UID, {"creation_id": creation_id})
    print("Published, media id:", res.get("id"))
    day = os.environ.get("POST_DATE") or dt.date.today().isoformat()
    os.makedirs(os.path.join(ROOT, "output", "posted"), exist_ok=True)
    with open(os.path.join(ROOT, "output", "posted", day + ".posted"), "w") as f:
        f.write("media id %s\n" % res.get("id"))


def check_connection():
    """Read-only test: shows which Instagram account the secrets point to. Posts nothing."""
    if not (UID and TOKEN):
        sys.exit("IG_USER_ID and IG_ACCESS_TOKEN secrets are not both set.")
    info = api("GET", UID, {"fields": "username,media_count"})
    print("Connection OK. Instagram account: @%s (%s posts)" % (info.get("username"), info.get("media_count")))


def clean_caption(text):
    """Drop the 'Hashtags' heading and the whole 'SEO' section; keep the hashtags themselves."""
    out, skip = [], False
    for line in text.splitlines():
        if line.strip() == "SEO":
            skip = True
            continue
        if skip:
            continue
        if line.strip() == "Hashtags":
            continue
        out.append(line)
    return "\n".join(out).strip()


def main():
    if os.environ.get("CHECK_ONLY"):
        return check_connection()
    today = os.environ.get("POST_DATE") or dt.date.today().isoformat()
    files = sorted(glob.glob(os.path.join(ROOT, "output", "week-*", today + "_*")))
    caps = [f for f in files if f.endswith(".txt")]
    media = [f for f in files if f.endswith((".jpg", ".mp4"))]
    if not caps or not media:
        print("Nothing scheduled for", today)
        return
    marker = os.path.join(ROOT, "output", "posted", today + ".posted")
    if os.path.exists(marker) and not os.environ.get("CHECK_ONLY"):
        print("Already posted for", today, "- skipping so nothing is posted twice.")
        return
    caption = clean_caption(open(caps[0], encoding="utf-8").read())
    kind = "REEL" if media[0].endswith(".mp4") else ("CAROUSEL" if len(media) > 1 else "IMAGE")
    print("Date:", today, "| type:", kind, "|", len(media), "file(s)")
    print("Caption:\n" + caption + "\n")
    if DRY:
        print("DRY RUN (no secrets or dry_run on): nothing was posted.")
        return
    for m in media:
        wait_public(raw_url(m))
    if kind == "IMAGE":
        c = api("POST", "%s/media" % UID, {"image_url": raw_url(media[0]), "caption": caption})
        wait_ready(c["id"])
        publish(c["id"])
    elif kind == "CAROUSEL":
        kids = []
        for m in media:
            k = api("POST", "%s/media" % UID, {"image_url": raw_url(m), "is_carousel_item": "true"})
            wait_ready(k["id"])
            kids.append(k["id"])
        c = api("POST", "%s/media" % UID, {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": caption})
        wait_ready(c["id"])
        publish(c["id"])
    else:
        c = api("POST", "%s/media" % UID, {"media_type": "REELS", "video_url": raw_url(media[0]),
                                            "caption": caption, "share_to_feed": "true"})
        wait_ready(c["id"])
        publish(c["id"])


if __name__ == "__main__":
    main()
