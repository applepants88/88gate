#!/usr/bin/env python3
"""88番ゲートの紹介文を1日1本、Xへ自動投稿する。

GitHub Actions (.github/workflows/x-post.yml) から毎日呼ばれる。
投稿の中身は日付から決まるので、状態の保存は不要。
  日ごとに アイテム紹介 → ミニゲーム紹介 → 人狼の役職紹介 → 参加のよびかけ を順番に回す。

環境変数:
  X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_SECRET  XのAPIキー(未設定なら何もせず終了)
  X_POST_LINK=1   本文にサイトのURLを入れる(XのAPIはリンク付き投稿の料金が高いので既定は入れない)
  DRY_RUN=1       投稿せず、本文を表示するだけ
"""
import base64, datetime, hashlib, hmac, json, os, random, secrets, sys, time
import urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JST = datetime.timezone(datetime.timedelta(hours=9))
JOIN = [
    "「マイクラ、一緒にやる人いない」って人へ。\n毎日30〜50人が集まってイベントをやっています。VCは任意、ひとり参加も大歓迎。Java版・統合版どちらでもOK。",
    "スマホ・タブレットの統合版からも、Java版の人と一緒に遊べるマイクラサーバーです。\nミニゲーム60種類以上、毎日イベント開催中。申請なしで誰でも入れます。",
    "ミニゲーム60種類以上、特殊アイテムたっぷりの生活サーバー、人狼、バトロワ。\n全部ひとつのマイクラサーバーで遊べます。参加は無料、申請もいりません。",
]


def cut(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"


def pick(seq, day, salt):
    """同じものが続かないよう、固定の並べ替えを日数で順にたどる。"""
    order = list(range(len(seq)))
    random.Random(salt).shuffle(order)
    return seq[order[day % len(order)]]


def build(today, with_link):
    items = json.load(open(os.path.join(ROOT, "assets", "items.json"), encoding="utf-8"))
    d = json.load(open(os.path.join(ROOT, "assets", "post-data.json"), encoding="utf-8"))
    day = today.toordinal()
    kind, n = day % 4, day // 4

    def tail(label, path):
        if with_link:
            return f"\n\n{label}はこちら\n{d['base']}{path}?ref=x-auto"
        return f"\n\n{label}は、プロフィールのサイトから見られます。"

    if kind == 0:
        it = pick(items["items"], n, "item")
        text = (f"【今日のアイテム】{it[0]}({items['rarities'][it[1]]}・{items['cats'][it[2]]})\n{cut(it[4][0] if it[4] else '', 70)}"
                + tail(f"特殊アイテム{len(items['items'])}種の図鑑", f"items-{d['slugs'][it[2]]}.html") + "\n#マイクラ #マイクラサーバー")
    elif kind == 1:
        g = pick(d["games"], n, "game")
        text = f"【ミニゲーム紹介】{g[0]}\n{cut(g[1], 70)}" + tail(f"全{d['ngames']}種の遊び方", "nandemo.html") + "\n#マイクラ #マイクラミニゲーム"
    elif kind == 2:
        r = pick(d["roles"], n, "role")
        text = f"【マイクラ人狼の役職】{r[0]}\n{cut(r[1], 70)}" + tail(f"全{d['nroles']}役職の一覧", "jinrou.html") + "\n#マイクラ人狼 #マイクラ"
    else:
        text = pick(JOIN, n, "join") + tail("入り方", "join.html") + "\n#マイクラ参加型 #マイクラサーバー"
    return text


def q(s):
    return urllib.parse.quote(str(s), safe="-._~")


def post(text, key, secret, token, token_secret):
    """OAuth 1.0a (HMAC-SHA1) で POST /2/tweets を呼ぶ。JSON本文は署名に含めない。"""
    url = "https://api.x.com/2/tweets"
    oauth = {
        "oauth_consumer_key": key, "oauth_nonce": secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())), "oauth_token": token, "oauth_version": "1.0",
    }
    base = "&".join(["POST", q(url), q("&".join(f"{q(k)}={q(v)}" for k, v in sorted(oauth.items())))])
    sig = hmac.new(f"{q(secret)}&{q(token_secret)}".encode(), base.encode(), hashlib.sha1).digest()
    oauth["oauth_signature"] = base64.b64encode(sig).decode()
    header = "OAuth " + ", ".join(f'{q(k)}="{q(v)}"' for k, v in sorted(oauth.items()))
    req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(), method="POST",
                                 headers={"Authorization": header, "Content-Type": "application/json", "User-Agent": "x-daily-post"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.load(res)
    except urllib.error.HTTPError as err:
        sys.exit(f"Xへの投稿に失敗しました: HTTP {err.code}\n{err.read().decode(errors='replace')}")


def main():
    today = datetime.datetime.now(JST).date()
    if len(sys.argv) > 1:
        today = datetime.date.fromisoformat(sys.argv[1])
    text = build(today, os.environ.get("X_POST_LINK") == "1")
    print(text)
    names = ["X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"]
    creds = [os.environ.get(n, "").strip() for n in names]
    if os.environ.get("DRY_RUN") == "1":
        print("\n(DRY_RUN: 投稿していません)")
        return
    if not all(creds):
        print("\n(XのAPIキーが未設定のため、投稿していません)")
        return
    res = post(text, *creds)
    print("\n投稿しました: https://x.com/i/status/" + res["data"]["id"])


if __name__ == "__main__":
    main()
