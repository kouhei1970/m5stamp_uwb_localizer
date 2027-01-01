# 機器管理ツール

アンカー（Stamp-S3 Mini DIP）とタグ（StampFly）の ID、ファーム、座標を、ブラウザの画面で管理します。
Mac に USB でつないで使います。**実機ではまだ確認していません。**

## 起動

```sh
python3 -m pip install pyserial 'esptool>=5,<6'   # 初回だけ
python3 tools/manager/manager.py                  # 画面が開く。終了は Ctrl-C
python3 tools/manager/manager.py --fake           # 練習モード（実物には書き込まない）
```

書き込み用のファームは、画面の「ビルドし直す」で作ります（ESP-IDF v5.5.2 が必要）。

## 使い方

1. 基板を **1 台だけ** USB でつなぎ、目で見て種類を確かめてから「台帳に登録」を押す
2. 「書き込みと設定」を押す。途中の案内に従って USB を抜き差しする
3. 「照合済み」になったら、ID を書いたラベルを貼り、次の基板に替える
4. アンカーが全部終わったら StampFly を同じ手順で設定する
5. 台帳にアンカーの座標を入れ、「アンカー表をタグに書く」を押す

ケーブルの導通確認は、USB をつなぐ前に済ませてください（[`STAMPS3_MINI_DIP.md` §4](../../docs/STAMPS3_MINI_DIP.md#direction)）。

## 注意

- **Stamp-C5 は登録しないでください。** USB では見分けられません。
- **StampFly に書くと飛行用ファームは置き換わります。** 初回に元の内容（8 MB）を自動で保存し、「飛行用ファームに戻す」で戻せます。
  作業の前にプロペラを外してください。
- 台帳にない Mini DIP は電源を切ってください。同じ ID の機器が 2 台になることがあります。
- 台帳と保存データは `~/.m5stamp_uwb/` にあります。Mac を替えるときは、このフォルダを移してください。

設計と安全上の条件は [`DESIGN.md`](DESIGN.md)。試験は `python3 -m unittest discover -s tools/manager/tests`。
