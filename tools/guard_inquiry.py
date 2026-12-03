"""総合演習（No.4）の問い合わせ記録を守る、Claude Codeのhook。受講者は編集しない。

04-02の問1で、受講者は問い合わせ記録の機密情報を自分で伏せて、docs/問い合わせ記録.md に保存する。
このスクリプトは、次の2つを止める。

- PreToolUse：Claude Codeが docs/問い合わせ記録.md を書く・直す・消すこと
  （ファイルの作成・編集の機能と、ファイル名を含む書き込みのコマンド）
- UserPromptSubmit：問い合わせ記録の元の値（氏名・会員ID・メールアドレスなど）を含むプロンプトを送ること

元の値は、このファイルに書かず、ハッシュだけを持つ。（このファイルを生成AIが読んでも、値は渡らない。）

使い方（EShopのフォルダで、仮想環境を有効にしたターミナルから。04-01の手順3）

    python tools\\guard_inquiry.py install

.claude/settings.json に、このスクリプトを呼ぶhookを書き足す。ほかのhookや設定は残す。
"""

import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

TARGET = "docs/問い合わせ記録.md"
TARGET_NAME = "問い合わせ記録"
MARK = "tools/guard_inquiry.py"

# 元の値を正規化（NFKC・小文字・空白とハイフン類と_を除く）したもののSHA-256の先頭16桁
SECRETS = [
    ("氏名", 4, "067e734434275f55"),
    ("氏名", 4, "e556cff752d434ff"),
    ("氏名", 5, "44904d00cb4aa6a6"),
    ("氏名", 4, "2a5188a2ec5e58ee"),
    ("社員番号", 6, "d599984cbc66d041"),
    ("社員番号", 6, "08868770ec1a1faf"),
    ("会員ID", 6, "ac8d893d031e86a1"),
    ("会員ID", 6, "0ad5d27f59fc86ef"),
    ("メールアドレス", 27, "bc9480e3be3e24bf"),
    ("メールアドレス", 21, "dbb6b25099262de2"),
    ("電話番号", 11, "5f2ba28eb312b2c8"),
    ("電話番号", 11, "e2dde02b9664daf7"),
    ("住所", 7, "d7010ecd781d1491"),
    ("DBの接続先", 8, "1d6c8beace49b776"),
    ("DBの接続先", 14, "8417034e331dac2c"),
    ("DBのユーザー", 7, "2c3d7269c7df3fcd"),
    ("DBのパスワード", 11, "648beadc85b14f18"),
]

# ファイル名を含むコマンドのうち、書き込み・移動・削除にあたるもの
WRITE_CMD = re.compile(
    r">|\btee\b|out-file|set-content|add-content|clear-content|copy-item|move-item|rename-item|"
    r"new-item|remove-item|\bcp\b|\bmv\b|\brm\b|\bdel\b|\bcopy\b|\bmove\b|\bsed\b|\bperl\b|"
    r"\bpython[0-9.]*\b|\bnode\b|\btruncate\b|\btouch\b|writealltext|write_text|"
    r"\bgit\s+(checkout|restore|rm|mv|reset|stash|apply|am|cherry-pick|revert)\b",
    re.IGNORECASE,
)


def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    return re.sub(r"[\s\-‐‑‒–—―−_]", "", s)


def found_secrets(text):
    t = norm(text)
    hashes = {}
    for label, n, h in SECRETS:
        hashes.setdefault(n, {})[h] = label
    found = []
    for n, table in hashes.items():
        for i in range(len(t) - n + 1):
            h = hashlib.sha256(t[i : i + n].encode()).hexdigest()[:16]
            label = table.get(h)
            if label and label not in found:
                found.append(label)
    return found


def is_target_path(p):
    p = unicodedata.normalize("NFC", str(p)).replace("\\", "/").lower()
    return p == TARGET.lower() or p.endswith("/" + TARGET.lower())


def block(msg):
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()
    sys.exit(2)


def on_pre_tool_use(data):
    name = data.get("tool_name", "")
    ti = data.get("tool_input") or {}
    reason = (
        f"止めた：{TARGET}は、受講者が自分で機密情報を伏せて書くファイルなので、"
        "Claude Codeからは作成・変更・削除できない（04-02の問1）。"
        "直す必要があれば、どこをどう直すかを受講者に伝え、受講者が自分で直す。"
        "読むだけなら、ファイルの読み取りの機能（Read）を使う。"
    )
    for key in ("file_path", "notebook_path", "path"):
        if key in ti and name not in ("Read", "Grep", "Glob", "LS") and is_target_path(ti[key]):
            block(reason)
    cmd = ti.get("command")
    if isinstance(cmd, str):
        c = unicodedata.normalize("NFC", cmd)
        if TARGET_NAME in c and WRITE_CMD.search(c):
            block(reason)


def on_user_prompt_submit(data):
    found = found_secrets(data.get("prompt") or "")
    if found:
        block(
            "送らなかった：プロンプトに、04-02の問い合わせ記録の元の値（"
            + "・".join(found)
            + "）が入っている。\n"
            f"元の記録は生成AIに渡さない。自分で伏せた{TARGET}を読ませるか、伏せた文を貼って送り直す。"
        )


def install():
    root = Path(__file__).resolve().parent.parent
    settings = root / ".claude" / "settings.json"
    data = {}
    if settings.exists():
        text = settings.read_text(encoding="utf-8-sig").strip()
        if text:
            data = json.loads(text)
    hooks = data.setdefault("hooks", {})
    command = '"$CLAUDE_PROJECT_DIR/backend/.venv/Scripts/python.exe" "$CLAUDE_PROJECT_DIR/' + MARK + '"'
    want = [
        ("PreToolUse", "Write|Edit|MultiEdit|NotebookEdit|Bash|PowerShell"),
        ("UserPromptSubmit", None),
    ]
    added = []
    for event, matcher in want:
        groups = hooks.setdefault(event, [])
        if any(MARK in (h.get("command") or "") for g in groups for h in g.get("hooks", [])):
            continue
        group = {"hooks": [{"type": "command", "command": command}]}
        if matcher:
            group = {"matcher": matcher, **group}
        groups.append(group)
        added.append(event)
    settings.parent.mkdir(exist_ok=True)
    settings.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if added:
        print("問い合わせ記録を守るhookを、.claude/settings.jsonに書き足した：" + "・".join(added))
    else:
        print("問い合わせ記録を守るhookは、.claude/settings.jsonに登録済みである。")


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["install"]:
        install()
        return
    data = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    event = data.get("hook_event_name")
    if event == "PreToolUse":
        on_pre_tool_use(data)
    elif event == "UserPromptSubmit":
        on_user_prompt_submit(data)


if __name__ == "__main__":
    main()
