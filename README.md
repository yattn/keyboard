# keyboard

右親指で操作するトラックボールと、左右のパームスイッチを備えた無線分割キーボード。現在の試作基準は通常41キー＋PALM 2キー・Orbit 40mm球の試作C4（実物評価後に正式配列を確定）。

日常のプログラミングやPC操作に使いながら、手に合わせて改良を続けることを目指す。

## 特徴

- 左右分割、平面カラムスタッガード、試作C4は43スイッチ（MX互換・ホットスワップ）。旧YAMLの53キー配列は比較・互換用
- 右親指40mmトラックボール（PAW3222、固定セラミック球3点支持）
- 左右の手のひらで操作するモーメンタリレイヤースイッチ（既製1.5Uキーキャップ）
- BMP Boost ×2、ZMK、Bluetooth/USB、左右各1本の単3電池（NiMHまたはアルカリ）
- 3Dプリント筐体、独立プレート
- 標準C4の配置・外形寸法は共通JSON、部品の寸法包絡はYAMLを正本とする

## 開発状況

C4の配列・実寸モックを試作済み。40mm球と56°の保持部でポインターの基本動作を確認した。現在の収容確認CADは左右各単3電池・torabo-tsuki LP M付属ホルダーの仮包絡とBMP Boostの内側並列配置、PCB切り欠き・端子穴、USB仮開口、底面セル交換口を対象とする。実PCB、電池蓋、固定方法、現物適合は未検証。

- [仕様](SPEC.md)
- [開発計画](ROADMAP.md)
- [開発規約](AGENTS.md)
- [電気・機構の参考資料](docs/hardware-references.md)

## 配列プレビュー

必要なホストツール：rootless Podman、mise。

```sh
mise run env
mise run validate
mise run test
mise run preview
```

生成された `generated/layout.html` または `generated/layout.svg` をブラウザで開く。設計データを変更して再実行する。コンテナ構築時のみネットワークを利用し、生成・検証はネットワークなしで実行する。

この静的プレビューは旧YAML基準の比較用。現行C4は下記の統合エディター・収容確認CADを使用する。回路・実部品・印刷公差の確認前に製造には使用しない。

- [ツール選定メモ](docs/tooling.md)

## 配列キャリブレーション

[ブラウザで配列エディターを開く](https://yattn.github.io/keyboard/)（GitHub Pages）。編集・JSON保存・実寸印刷ができる。公開版には同じ編集状態で2D・3D外形プレビュー・生成CADを切り替える表示タブがある。生成CADは登録案と一致する場合だけ表示し、部品レイヤーとダウンロードを提供する。旧個別URLは統合画面の対応タブに転送する。登録モデルを開くと、CADが出力した外周が画面と実寸印刷に入る。編集した案はブラウザに保存される。GitHub上で再生成する手順は [C4の筐体収容確認CAD](#c4の筐体収容確認cad) を参照。

ローカルで使う場合：

```sh
mise run env
mise run calibrate
```

`generated/calibration.html` をFirefoxで開く。自由配置、左右連動、実寸校正、紙上試作に対応する。2D・3D共通の `keyboard-shape.json` を `generated/` に保存する。旧 `generated/layout-candidate.json` は新しいファイルがない場合に使用する。

```sh
mise run calibrate:validate
mise run cad:trial
```

試作プレートは `generated/trial-cad/` に生成する。CADイメージがなければ先に `mise run cad:env`。試作案は正式YAMLや既存のCAD出力を変更しない。正式採用は仕様との整合を確認した別の変更で行う。旧形式（v1）の `calibrate:apply` は互換用で、新形式には使用しない。

- [エディター操作ガイド](docs/designer.md)

## 3D形状調整

[Web版3D形状調整](https://yattn.github.io/keyboard/?view=3d)は統合エディターの3Dタブ。外形・寸法を確認し、精密な収容確認には生成CADタブを使う。

ローカルでも `mise run env` のあと、`mise run calibrate` で `generated/calibration.html` を生成する。詳しくは [3D形状調整](docs/shape-preview.md)を参照。

## 配列試作 C（暫定標準）

[試作C4の寸法JSON](trials/fan-C4.json) を2D・3Dエディターの初期設定とする。ケース高さ20mm、球露出25mm、キー上面32mm、球底5mm。PALMは左右とも既製1.5U（カタログ仮外形27.525×18mm）、通常キーと同じ上面高さ。旧保存案は位置・角度を保ったまま1.5Uへ移行し、専用高さ・傾斜設定は取り除く。「登録案に戻す」はページ登録時の案へ戻り、試作配列「標準C4」は標準案へ戻る。以前の[試作C](trials/balanced-C.json)・[試作C3](trials/fan-C3.json)もJSONから読み込める。

```sh
mise run cad:trial-c4
```

出力は `generated/trial-c4-cad/`。配列プレートのみで、20mmの完成筐体・球保持機構・基板は含まない。[試作C4の評価項目](docs/trial-fan-c4.md)を参照。

## 配列試作 B：Orbit 40mm（比較用）

[試作B](docs/trial-orbit40-b.md) と [試作A](docs/trial-ergonomic-a.md)（34mm）は比較用に保存。正式配列は実物評価後に確定する。

```sh
mise run cad:trial-b
mise run cad:orbit-support
mise run cad:orbit-sensor
```

出力は `generated/trial-b-cad/` と `generated/orbit-support/`。後者は3点支持リング、嵌合比較片、水平センサー単体治具。完成ホルダーではない。[評価手順](docs/orbit40-support.md)を参照。Web版では [試作B JSON](trials/orbit40-B.json) をJSON読込から開く。

## 配列試作 A（比較用）

```sh
mise run cad:trial-a
```

CADイメージの構築後に実行すると `generated/trial-a-cad/` に試作プレートを生成する。Web版では [試作案JSON](trials/ergonomic-A.json) をダウンロードし、JSON読込から開ける。

## 配列試作用CAD

```sh
mise run env
mise run cad:env
mise run cad:test
mise run cad:coupon
mise run cad:plate
```

`generated/cad/` にSTLとSTEPを出力する。先にテスト片を印刷し、実際のスイッチで角穴寸法を確認してから、左右の試作プレートを印刷する。

- [試作手順・注意事項](docs/prototype-plate.md)

## 参考

- [コードベースのキーボード設計事例](https://sizu.me/imaimai17468/posts/cve6x01isdfs)
- [参考実装](https://github.com/imaimai17468/keyboard)

参考実装のコードや設計データは、ライセンスと利用条件を確認してから利用する。

## 印刷用ケースモック

[Print mock](https://github.com/yattn/keyboard/actions/workflows/print-mock.yml) から共通JSONの薄肉ケース・球受け（PALMも通常MX穴）をSTL生成し、Artifacts の keyboard-print-mock を取得する。標準案はC4。ローカルは `mise run mock:env`、`mise run mock`。詳細は[印刷モック](docs/print-mock.md)。完成機CADではない。

## C4の筐体収容確認CAD

[C4の収容確認CADをブラウザで開く](https://yattn.github.io/keyboard/?view=cad)。左右のプレート・底板・部品包絡を切り替え、外寸を確認できる。個別STL、組立STEP、検証結果、生成時の配列・寸法JSONを保存できる。

1. 標準C4は [Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) で `main` の成功した実行を開く。手動で再生成するときは **Run workflow** で入力を空にする。
2. 編集案を生成するには、エディターの **JSON保存** で得たファイルを対象ブランチにコミットする。**Run workflow** でそのブランチを選び、`shape` にJSONのリポジトリ内パスを入れる。高さ20 mm・40 mm球・球の露出25 mm・等しい外周余白が基準。生成時に干渉と開口を検査する。
3. 実行結果の **c4-integration-cad** からSTL・STEP・組立STEP・設計JSON・検証結果をダウンロードする。**c4-editors** には同じ出力から組み立てたプレビュー一式が入る。ZIPを展開し、そのディレクトリで `python3 -m http.server 8000` を実行すると `http://localhost:8000/` を開ける。Pagesには `main` の標準C4を公開する。

ローカルでは `mise run cad:c4-integration` で生成し、`mise run pages` でPagesと同じ構成にまとめる。暫定寸法は [統合設計と未確定事項](docs/c4-integration.md) を参照。

共通JSONの `electronics` で電池・BMP Boostの右側座標・回転角度とコンスルー間隔を変更できる。左右対称の開口と部品包絡はCAD生成で追従する。公開版の統合エディターでは「電子部品を編集（内部表示）」を有効にすると2Dでドラッグ、2D/3Dで座標・回転・コンスルー間隔を数値編集できる。部品配置から外枠と必要なPCB包絡を再計算する。造形範囲・壁厚・部品干渉などの条件を満たさなければCAD生成を停止する。編集中の表示は寸法包絡によるプレビューで、製造可能性を保証しない。詳しくは [C4統合設計](docs/c4-integration.md) を参照。

左右ケース間隔は共通の `dimensions.gap` で編集する（旧 `candidate.view.gap` は読み込み時に除去する）。標準C4と変更済みJSONのCAD生成・統合エディター読込をCIで検証する。
