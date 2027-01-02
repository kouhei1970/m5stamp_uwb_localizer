# 機器管理ダッシュボード 設計（第 1 段階: USB）

Mac で動かし、ブラウザで操作する。対象は **アンカー = Stamp-S3 Mini DIP**、**タグ = StampFly または Stamp-S3 Mini DIP**。
タグの ID はファームに 0x0001 と固定で書かれている。タグは複数台登録できるが、**同時に電源を入れるのは 1 台だけ**
（ID も Wi-Fi 名 `uwb-tag` も同じため）。どのタグを使うかの設定は持たない（電源を入れた 1 台が使うタグ）。
第 2 段階（無線更新）は本書の対象外。

**最初の利用場面:** アンカー用の Mini DIP 4 台と StampFly 1 台を、どれも本ツールでは未登録・ファーム未書き込みとして扱い、
1 台ずつ「登録 → 書き込みと設定 → 照合」を行う。アンカーの ID は 0x0002〜0x0005 になる。
以前の試験でタグやアンカーのファームを書いた Mini DIP が混ざっていても、同じ手順で書き直す。
台帳に無い機器が古い ID のまま動いていると重複するので、画面で「使わない機器は電源を切る」と案内する。
Mini DIP の役割を変えるときは「登録を消す」→ 役割を選び直して登録 → 書き込み。役割の違うファームが入っていても登録・書き込みできる。

## 守ること（これを破る実装は不可）

1. **機器は MAC アドレスで識別する。** ポート名で識別しない。処理の各段の直前に、MAC からポートを引き直す。
2. **基板の種類が合わないファームは書かない。** 次の 3 つが一致したときだけ書く。
   台帳の board ／ イメージの manifest の board ／ 実チップのパッケージ（esptool の chip description）。
   - `stamps3mini` = `ESP32-S3-PICO-1`、`stampfly` = `ESP32-S3 (QFN56)`。それ以外は拒否。
   - 認める (役割, 基板) の組は (anchor, stamps3mini)、(tag, stampfly)、(tag, stamps3mini) だけ。(anchor, stampfly) は拒否する。
3. **NVS（0x9000–0xEFFF）に書かない。** bootloader 0x0、partition table 0x8000、app 0x10000 の 3 つだけを書く。
   merged-firmware.bin は使わない。書く範囲が NVS と重なる manifest は読み込み時に拒否する。erase_flash は実装しない。
4. **Stamp-C5 に esptool を使わない。** C5 も USB の VID:PID が同じ（303A:1001）。未登録の機器には、利用者が基板の種類を
   明示して登録するまで esptool を一切実行しない。esptool は必ず `--chip esp32s3`。
   コンソールの `info` の board が対象外の名前なら登録も拒否する。Mini DIP は役割によらず、登録時と書き込み前に `info` の基板名を確かめる。
5. **StampFly に初めて書く前に、フラッシュ全体（8 MB）を保存する。** 今入っているのが本リポジトリの `uwb_tag` と確認できない限り、
   保存が成功しサイズと sha256 を記録するまで書かない。保存したものは同じ MAC の機器にだけ書き戻せる。
   飛行用ファームのコンソールには何も送らない。今の中身が本リポジトリのファームと分かったときだけ、コンソールで基板名を確かめる
   （QFN56 のチップだけでは素の M5StampS3A と区別できないため）。飛行用ファームが入った素の M5StampS3A は見分けられない。
   8 MB の保存、「飛行用ファームに戻す」、プロペラの確認は board が stampfly のときだけ。Mini DIP のタグでは保存の段を skipped にする。
6. **アンカーの ID は重複させない。タグは全台 0x0001 で、電源を入れるのは 1 台だけ。** アンカーは 0x0002〜0xFFFE、0x0001 はタグ用。
   アンカー同士、アンカーとタグの重複は台帳への登録時に拒否する。
7. **「完了」は読み戻しで判定する。** 保存 → 再起動 → コンソールから読み戻し → 台帳と一致、で初めて verified。
   途中で失敗したら verified を外し、失敗した段と理由を表示する。推測で成功にしない。
8. 同時に実行する処理は 1 つだけ。処理中は他の書き込み操作を 409 で断る。
9. サーバは 127.0.0.1 だけで待ち受ける。Host が localhost/127.0.0.1 でない要求と、POST で Origin が自分以外のもの、
   Content-Type が application/json でないものを 403 で断る。シェルを介してコマンドを実行しない。
   Wi-Fi のパスワードは台帳・ログ・API 応答に残さない。

## ファイル

| ファイル | 内容 |
|---|---|
| `manager.py` | 入口と HTTP サーバ（標準ライブラリのみ）。`python3 tools/manager/manager.py [--port 8765] [--fake] [--no-open]` |
| `registry.py` | 台帳。`~/.m5stamp_uwb/registry.json`（環境変数 `UWB_MANAGER_HOME` で変更可）。一時ファイル + rename で保存、直前の版を `backups/` に残す |
| `images.py` | イメージの読み込みと検査 |
| `package.py` | ビルドとイメージ作成。`python3 tools/manager/package.py [anchor-stamps3mini] [tag-stamps3mini] [tag-stampfly]` |
| `device.py` | ポート一覧、esptool の実行、コンソール通信。実機用と偽物（`FakeBackend`）を同じ形で持つ |
| `jobs.py` | 下記の処理の流れ |
| `index.html` | 画面 1 枚。外部のライブラリ・フォント・CDN は使わない |
| `tests/` | `python3 -m unittest discover -s tools/manager/tests`（実機なし、1 分以内） |
| `assets/devices/`（リポジトリ直下） | 機器の絵の PNG（`anchor.png`、`tag_minidip.png`、`tag_stampfly.png`）。無ければ画面は線画を使う。Mini DIP のタグはアンカーと同じケースなので、絵の台座の色だけを変えて見分ける |
| `images/`（.gitignore） | `images/<variant>/` に 3 つの .bin と `manifest.json` |

variant（イメージの種類）の一覧。役割と基板の組は「守ること」2 の組と一致する。

| variant | role | board | app | ビルド |
|---|---|---|---|---|
| `anchor-stamps3mini` | anchor | stamps3mini | `uwb_anchor` | `tools/build_stamps3mini.sh anchor build` |
| `tag-stamps3mini` | tag | stamps3mini | `uwb_tag` | `tools/build_stamps3mini.sh tag build`（`firmware/tag/build_stamps3mini`） |
| `tag-stampfly` | tag | stampfly | `uwb_tag` | `idf.py`（`firmware/tag/build_manager_stampfly`） |

manifest.json: `{"variant","role","board","version","git","dirty","built_at","files":[{"offset":"0x0","name":"bootloader.bin","sha256","size"},…]}`。
role/board は名前からでなく、**ビルドした sdkconfig の `CONFIG_UWB_{TAG,ANCHOR}_BOARD_*=y` から決める**。version は app の記述子
（app .bin の先頭 0x20 から始まる esp_app_desc_t。magic 0xABCD5432、version は +16 から 32 B、project_name は +48 から 32 B）から読む。
書き込み直前に sha256 を照合し直す。

## 台帳

```json
{"schema":1,"devices":{"7C:E8:B1:E3:C3:10":{
  "mac":"…","role":"anchor|tag","board":"stamps3mini|stampfly","label":"A0003","auto_label":true,"addr":"0x0003",
  "x":0.0,"y":0.0,"z":0.0,"delay_m":0.0,"enabled":true,
  "wifi_ssid":"uwb-tag",
  "firmware":{"variant","version","sha256","flashed_at"},
  "verified":{"ok":true,"at":"…","detail":{}},
  "table_hash":"…（tag のみ。最後に照合が通ったアンカー表のハッシュ）",
  "backup":{"path","sha256","size","at"}}}}
```
**アンカーの呼び名は、測位の画面と同じ「A + ID の 4 桁」（`0x0002` → `A0002`）。** 名前を ID から作る（`auto_label: true`）。
- 自動の名前は、ID を変えると一緒に変わる。利用者が付けた名前（`auto_label: false`）は変えない。
- ID と違う番号に読める名前（ID `0x0002` に `A0003` など）は断る。空か、ID どおりの名前にすると自動に戻る。
- `auto_label` の無い記録は以前の版のもの。登録順に付けた `A1`〜`A99` の形の名前は自動とみなし、ID から作った名前で表示する。
  読むだけでは台帳を書き換えない。ID と位置は変えない。

x/y/z は null を許す（未測量）。**座標が null の enabled アンカーがある間は、タグへの表の書き込みを断る。** アンカー表は最大 8 件、addr 昇順。

## HTTP API（JSON。エラーは `{"error":"日本語の説明"}` と 4xx）

- `GET /devices/<variant>.png` → 機器の絵（`image/png`）。`manager.py` の対応表にある 3 つの固定の名前だけを返し、ほかと無いときは 404
- `GET /api/state` → `{"ports":[{"mac","port","registered":bool}],"devices":[…台帳の各機器 + "connected":bool,"port":str|null,"update_available":bool,"table_stale":bool(tag)],
  "images":[manifest + "ok":bool,"error"],"next_addr":"0x0004","job":Job|null,"warnings":[str],"fake":bool}`
- `POST /api/device/probe {mac}` → コンソールの `info` を読むだけ（esptool を使わない）。`{"responding":bool,"board","app":"uwb_tag|uwb_anchor|null","addr","fw","raw"}`
- `POST /api/device/register {mac,role,board,label,addr?,confirm_board:true}`（addr を省くと next_addr、tag は 0x0001 固定。アンカーの label は空なら ID から作る）
- `POST /api/device/update {mac,label?,addr?,x?,y?,z?,delay_m?,enabled?}`（addr を変えたら verified を外す）
- `POST /api/device/remove {mac}`（台帳だけ。バックアップのファイルは消さない）
- `POST /api/job/setup {mac,flash:bool,wifi?:{ssid,password}}` → 書き込み（flash 時）→ 設定 → 照合
- `POST /api/job/verify {mac}` → 機器を再起動してから読み戻して照合する（保存されていない値を合格にしないため）。設定は変えない
- `POST /api/job/sync_table {mac}` → タグにアンカー表を書いて照合
- `POST /api/job/restore {mac}` → 保存したフラッシュを StampFly に書き戻す
- `POST /api/job/build {variants:[…]}` → package.py を実行
- `POST /api/job/cancel {}` → 利用者の操作を待つ段でだけ有効。フラッシュ書き込み中は断る
- `GET /api/job` → Job

Job: `{"id","kind","mac","state":"running|waiting_user|done|failed|cancelled","steps":[{"key","title","state":"pending|running|done|failed|skipped","detail"}],"progress":0-100|null,"prompt":str|null,"error":str|null,"log":[末尾 200 行]}`

## setup の流れ

1. `check` ポートと MAC、イメージの sha256、board/role を照合
2. `identify` esptool でチップのパッケージと MAC、フラッシュ上の app 記述子を読む
3. `backup` StampFly で必要なときだけ（Mini DIP は anchor も tag も skipped）
4. `flash` 3 領域を書く（esptool が書いたあとに行うハッシュ照合の成功を必須とする）
5. `replug` **USB を抜き差ししてもらう**（書き込み直後に USB が応答しなくなることがあるため毎回）。その MAC のポートが消えて、また現れるのを待つ。
   電池を付けている場合は電池も外すよう促す。制限時間 10 分
6. `configure` anchor: `addr set` → `save` →（wifi 指定時）`wifi set`。tag: アンカー表（座標が揃っている場合だけ。揃っていなければ skipped と理由）
7. `reboot` コンソールの `reboot`。30 秒以内に応答が戻らなければ抜き差しを促して待つ
8. `verify` `info` の board・addr、（wifi 指定時）`wifi` の saved ssid（接続できているかは結果に添えるだけで、合否には使わない）、tag は `anchor list` を台帳と照合

flash=false のときは 2〜5 を skipped にする。

## コンソールの注意

- ポートは DTR/RTS を False にしてから開く（リセットさせない）。`tools/serial/capture.py` の noreset を参照。
- プロンプトは `uwb-anchor>` / `uwb-tag>`。ログ（ESP_LOG）・JSON 行・ANSI エスケープが混ざるので、行単位で取り除いて解釈する。
- タグでは先に `output off`、終わったら（失敗時も）`output on`。
- タグの `anchor set` はテーブル内のアドレス重複を拒否する。並べ替えで失敗しないよう `anchor count 1` にしてから idx 0 から順に書く。
  delay・enable/disable も毎回すべて書く。
- SSID とパスワードは引用符とバックスラッシュを含む文字をエスケープし、制御文字を拒否する。ログでは伏せる。
