"""テストスコア集計ツール

CSVファイル（列: 名前, 日付, 科目, スコア）を読み込み、
参加者ごとの平均点・最高点・最低点を計算して表示する。

使い方:
    python score_summary.py              … 画面（ボタン操作）で使う
    python score_summary.py data.csv     … 結果をターミナルに表示する
    python score_summary.py data.csv -o result.csv  … 結果をCSVにも保存する

Windows / Mac の両方で動く。Python 3.9 以上、標準ライブラリだけを使う。
"""

from __future__ import annotations

import argparse
import csv
import sys
import unicodedata
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

# 入力CSVで必要な列
COL_NAME = "名前"
COL_SUBJECT = "科目"
COL_SCORE = "スコア"
REQUIRED_COLUMNS = (COL_NAME, COL_SCORE)

# 読み込みを試す文字コード（UTF-8 → Windows版ExcelのShift_JIS）
INPUT_ENCODINGS = ("utf-8-sig", "cp932")

# 出力CSVの文字コード（BOM付きUTF-8: Excelで開いても文字化けしない）
OUTPUT_ENCODING = "utf-8-sig"

OUTPUT_HEADER = ["名前", "件数", "平均点", "最高点", "最高点の科目", "最低点", "最低点の科目"]


class ScoreFileError(Exception):
    """CSVファイルを読めないときのエラー（メッセージは先生向けの日本語）"""


# ---------------------------------------------------------------------------
# データの入れ物
# ---------------------------------------------------------------------------

@dataclass
class ScoreRecord:
    name: str
    subject: str
    score: Decimal


@dataclass
class StudentSummary:
    name: str
    count: int
    average: Decimal
    highest: Decimal
    highest_subjects: list[str] = field(default_factory=list)
    lowest: Decimal = Decimal(0)
    lowest_subjects: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 1. 読み込み
# ---------------------------------------------------------------------------

def _read_text(path: Path) -> str:
    """文字コードを自動で判定してファイルを読む"""
    if not path.exists():
        raise ScoreFileError(f"ファイルが見つかりません：\n{path}")
    if not path.is_file():
        raise ScoreFileError(f"ファイルではありません：\n{path}")
    data = path.read_bytes()
    for encoding in INPUT_ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ScoreFileError(
        "ファイルの文字コードを判別できませんでした。\n"
        "CSV（UTF-8 または Shift_JIS）で保存し直してください。"
    )


def load_scores(path: str | Path) -> tuple[list[ScoreRecord], list[str]]:
    """CSVを読み込み、(正しく読めた行, 飛ばした行の警告) を返す"""
    path = Path(path)
    text = _read_text(path)
    reader = csv.DictReader(text.splitlines())

    header = [h.strip() for h in (reader.fieldnames or [])]
    reader.fieldnames = header
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ScoreFileError(
            f"必要な列が見つかりません：{'、'.join(missing)}\n"
            f"1行目に「{'、'.join(REQUIRED_COLUMNS)}」などの見出しがあるか確認してください。"
        )

    records: list[ScoreRecord] = []
    warnings: list[str] = []
    # 1行目は見出しなので、データは2行目から
    for line_no, row in enumerate(reader, start=2):
        name = (row.get(COL_NAME) or "").strip()
        subject = (row.get(COL_SUBJECT) or "").strip()
        raw_score = (row.get(COL_SCORE) or "").strip()

        if not name and not raw_score:
            continue  # 空行は黙って飛ばす
        if not name:
            warnings.append(f"{line_no}行目：名前が空なので飛ばしました")
            continue
        if not raw_score:
            warnings.append(f"{line_no}行目：{name}さんのスコアが空なので飛ばしました")
            continue
        try:
            score = Decimal(raw_score)
            if not score.is_finite():
                raise ValueError
        except (ArithmeticError, ValueError):
            warnings.append(
                f"{line_no}行目：{name}さんのスコア「{raw_score}」が数字ではないので飛ばしました"
            )
            continue

        records.append(ScoreRecord(name=name, subject=subject, score=score))

    if not records:
        raise ScoreFileError("集計できるデータが1件もありませんでした。")
    return records, warnings


# ---------------------------------------------------------------------------
# 2. 集計
# ---------------------------------------------------------------------------

def round_half_up(value: Decimal, digits: int = 1) -> Decimal:
    """四捨五入（Pythonのround()は偶数丸めなので使わない）"""
    return value.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)


def summarize(records: list[ScoreRecord], sort_by_average: bool = False) -> list[StudentSummary]:
    """参加者ごとに件数・平均・最高・最低を計算する（並び順はCSVに出てきた順）"""
    grouped: dict[str, list[ScoreRecord]] = {}
    for r in records:
        grouped.setdefault(r.name, []).append(r)

    summaries = []
    for name, rows in grouped.items():
        scores = [r.score for r in rows]
        highest = max(scores)
        lowest = min(scores)
        summaries.append(
            StudentSummary(
                name=name,
                count=len(scores),
                average=round_half_up(sum(scores) / len(scores)),
                highest=highest,
                highest_subjects=_unique([r.subject for r in rows if r.score == highest and r.subject]),
                lowest=lowest,
                lowest_subjects=_unique([r.subject for r in rows if r.score == lowest and r.subject]),
            )
        )

    if sort_by_average:
        summaries.sort(key=lambda s: s.average, reverse=True)
    return summaries


def overall_average(records: list[ScoreRecord]) -> Decimal:
    """全員・全科目の平均点"""
    return round_half_up(sum(r.score for r in records) / len(records))


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


# ---------------------------------------------------------------------------
# 3. 表示・保存
# ---------------------------------------------------------------------------

def fmt_score(value: Decimal) -> str:
    """91 → "91"、91.5 → "91.5"（不要な .0 を付けない）"""
    if value == value.to_integral_value():
        return str(value.to_integral_value())
    return format(value.normalize(), "f")


def fmt_average(value: Decimal) -> str:
    return f"{value:.1f}"


def summary_rows(summaries: list[StudentSummary]) -> list[list[str]]:
    """画面・CSV共通の表データ（OUTPUT_HEADER の順）"""
    return [
        [
            s.name,
            str(s.count),
            fmt_average(s.average),
            fmt_score(s.highest),
            "・".join(s.highest_subjects),
            fmt_score(s.lowest),
            "・".join(s.lowest_subjects),
        ]
        for s in summaries
    ]


def _display_width(text: str) -> int:
    """全角文字を幅2として数える（ターミナルで列をそろえるため）"""
    return sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in text)


def _pad(text: str, width: int, right: bool = False) -> str:
    space = " " * max(width - _display_width(text), 0)
    return space + text if right else text + space


def format_table(summaries: list[StudentSummary], overall: Decimal | None = None) -> str:
    """ターミナル表示用の表を作る"""
    rows = summary_rows(summaries)
    # 数字の列は右寄せ
    right_align = [False, True, True, True, False, True, False]
    widths = [
        max(_display_width(x) for x in [OUTPUT_HEADER[i]] + [r[i] for r in rows])
        for i in range(len(OUTPUT_HEADER))
    ]

    def line(cells: list[str]) -> str:
        return "  ".join(_pad(c, w, ra) for c, w, ra in zip(cells, widths, right_align)).rstrip()

    total_width = sum(widths) + 2 * (len(widths) - 1)
    out = ["===== スコア集計結果 =====", line(OUTPUT_HEADER), "-" * total_width]
    out += [line(r) for r in rows]
    out.append("-" * total_width)
    if overall is not None:
        out.append(f"全体の平均点：{fmt_average(overall)}点（{len(summaries)}名）")
    return "\n".join(out)


def save_summary(path: str | Path, summaries: list[StudentSummary]) -> None:
    """集計結果をCSVに保存する（元のデータは書き換えない）"""
    with open(path, "w", encoding=OUTPUT_ENCODING, newline="") as f:
        writer = csv.writer(f)
        writer.writerow(OUTPUT_HEADER)
        writer.writerows(summary_rows(summaries))


def default_output_path(input_path: str | Path) -> Path:
    """sample.csv → sample_集計結果.csv"""
    p = Path(input_path)
    return p.with_name(f"{p.stem}_集計結果.csv")


# ---------------------------------------------------------------------------
# 画面（tkinter）
# ---------------------------------------------------------------------------

def run_gui() -> None:
    try:
        import tkinter as tk
        from tkinter import filedialog, font as tkfont, messagebox, ttk
    except ImportError:
        print(
            "画面を表示するための tkinter が見つかりません。\n"
            "python.org の公式インストーラーで Python を入れ直してください。\n"
            "（ターミナルで使う場合: python score_summary.py ファイル名.csv）",
            file=sys.stderr,
        )
        sys.exit(1)

    root = tk.Tk()
    root.title("テストスコア集計ツール")
    root.geometry("820x520")
    root.minsize(640, 400)

    # OSごとに日本語フォントを選ぶ（なければ標準フォント）
    families = set(tkfont.families(root))
    for candidate in ("Yu Gothic UI", "Meiryo UI", "Hiragino Sans", "ヒラギノ角ゴシック"):
        if candidate in families:
            for named in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
                tkfont.nametofont(named).configure(family=candidate, size=12)
            break

    state: dict = {"path": None, "summaries": None}
    file_var = tk.StringVar(value="ファイルが選ばれていません")
    status_var = tk.StringVar(value="① CSVファイルを選んでください")
    sort_var = tk.BooleanVar(value=False)

    # --- 上部: 操作ボタン ---
    top = ttk.Frame(root, padding=10)
    top.pack(fill="x")

    def choose_file() -> None:
        path = filedialog.askopenfilename(
            title="スコアのCSVファイルを選んでください",
            filetypes=[("CSVファイル", "*.csv"), ("すべてのファイル", "*.*")],
        )
        if not path:
            return
        state["path"] = Path(path)
        state["summaries"] = None
        file_var.set(str(state["path"]))
        tree.delete(*tree.get_children())
        overall_var.set("")
        save_btn.state(["disabled"])
        status_var.set("② 「集計する」ボタンを押してください")

    def run_summary() -> None:
        if state["path"] is None:
            messagebox.showinfo("お知らせ", "先にCSVファイルを選んでください。")
            return
        try:
            records, warnings = load_scores(state["path"])
        except ScoreFileError as e:
            messagebox.showerror("読み込めませんでした", str(e))
            return
        except OSError as e:
            messagebox.showerror("読み込めませんでした", f"ファイルを開けませんでした。\n{e}")
            return

        summaries = summarize(records, sort_by_average=sort_var.get())
        state["summaries"] = summaries

        tree.delete(*tree.get_children())
        for row in summary_rows(summaries):
            tree.insert("", "end", values=row)
        overall_var.set(f"全体の平均点：{fmt_average(overall_average(records))}点（{len(summaries)}名）")
        save_btn.state(["!disabled"])
        status_var.set(f"集計しました（{len(records)}件）。③ 必要なら「CSVに保存」を押してください")

        if warnings:
            shown = "\n".join(warnings[:10])
            more = f"\n…ほか{len(warnings) - 10}件" if len(warnings) > 10 else ""
            messagebox.showwarning(
                "一部のデータを飛ばしました",
                f"次の行は集計に入れていません。CSVを確認してください。\n\n{shown}{more}",
            )

    def save_result() -> None:
        if not state["summaries"]:
            return
        suggested = default_output_path(state["path"])
        path = filedialog.asksaveasfilename(
            title="集計結果の保存先",
            initialdir=str(suggested.parent),
            initialfile=suggested.name,
            defaultextension=".csv",
            filetypes=[("CSVファイル", "*.csv")],
        )
        if not path:
            return
        if Path(path).resolve() == state["path"].resolve():
            messagebox.showerror("保存できません", "元のデータと同じファイルには保存できません。\n別の名前を付けてください。")
            return
        try:
            save_summary(path, state["summaries"])
        except OSError as e:
            messagebox.showerror(
                "保存できませんでした",
                f"ファイルを保存できませんでした。\nExcelなどで開いている場合は閉じてから、もう一度試してください。\n\n{e}",
            )
            return
        status_var.set(f"保存しました：{path}")
        messagebox.showinfo("保存しました", f"集計結果を保存しました。\n{path}")

    ttk.Button(top, text="① CSVファイルを選ぶ", command=choose_file).pack(side="left")
    ttk.Button(top, text="② 集計する", command=run_summary).pack(side="left", padx=8)
    save_btn = ttk.Button(top, text="③ CSVに保存", command=save_result)
    save_btn.pack(side="left")
    save_btn.state(["disabled"])
    ttk.Checkbutton(top, text="平均点の高い順に並べる", variable=sort_var).pack(side="left", padx=16)

    ttk.Label(root, textvariable=file_var, padding=(10, 0)).pack(fill="x")

    # --- 中央: 結果の表 ---
    middle = ttk.Frame(root, padding=10)
    middle.pack(fill="both", expand=True)
    tree = ttk.Treeview(middle, columns=OUTPUT_HEADER, show="headings")
    col_widths = [120, 60, 80, 80, 140, 80, 140]
    for col, width in zip(OUTPUT_HEADER, col_widths):
        anchor = "w" if col in ("名前", "最高点の科目", "最低点の科目") else "e"
        tree.heading(col, text=col, anchor="center")
        tree.column(col, width=width, anchor=anchor)
    scroll = ttk.Scrollbar(middle, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    # --- 下部: 全体の平均とお知らせ ---
    overall_var = tk.StringVar(value="")
    ttk.Label(root, textvariable=overall_var, padding=(10, 0)).pack(fill="x")
    ttk.Label(root, textvariable=status_var, padding=10, relief="sunken").pack(fill="x", side="bottom")

    root.mainloop()


# ---------------------------------------------------------------------------
# ターミナルで使う場合
# ---------------------------------------------------------------------------

def run_cli(args: argparse.Namespace) -> int:
    try:
        records, warnings = load_scores(args.csv)
    except ScoreFileError as e:
        print(f"エラー：{e}", file=sys.stderr)
        return 1

    for w in warnings:
        print(f"注意：{w}", file=sys.stderr)

    summaries = summarize(records, sort_by_average=args.sort)
    print(format_table(summaries, overall_average(records)))

    if args.output:
        if Path(args.output).resolve() == Path(args.csv).resolve():
            print("エラー：元のデータと同じファイルには保存できません。", file=sys.stderr)
            return 1
        try:
            save_summary(args.output, summaries)
        except OSError as e:
            print(f"エラー：保存できませんでした（{e}）", file=sys.stderr)
            return 1
        print(f"\n集計結果を保存しました：{args.output}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="テストスコア集計ツール")
    parser.add_argument("csv", nargs="?", help="集計するCSVファイル（省略すると画面が開きます）")
    parser.add_argument("-o", "--output", help="集計結果を保存するCSVファイル")
    parser.add_argument("--sort", action="store_true", help="平均点の高い順に並べる")
    args = parser.parse_args()

    if args.csv is None:
        run_gui()
    else:
        sys.exit(run_cli(args))


if __name__ == "__main__":
    main()
