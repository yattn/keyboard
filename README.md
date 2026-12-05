# keyboard

右親指で操作するトラックボールと、左右のパームスイッチを備えた無線分割キーボード。現在の試作基準は41キー・Orbit 40mm球の試作C4（実物評価後に正式配列を確定）。

日常のプログラミングやPC操作に使いながら、手に合わせて改良を続けることを目指す。

## 特徴

- 左右分割、平面カラムスタッガード、試作C4は41キー（MX互換・ホットスワップ）。旧YAMLの53キー配列は比較・互換用
- 右親指40mmトラックボール（PAW3222、固定セラミック球3点支持）
- 左右の手のひらで操作するモーメンタリレイヤースイッチ（初号機は既製1.5Uキーキャップ）
- BMP Boost ×2、ZMK、Bluetooth/USB、左右各1本の乾電池またはNiMHを候補
- 3Dプリント筐体、独立プレート
- YAMLを正本とするコードベースの設計

## 開発状況

C4の配列・実寸モックを試作済み。次は40mm球の支持・センサー取付、PALMの可動機構、電気・ZMKの単体検証。完成機のPCB・筐体は未設計。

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

現時点で検証するのは上面視の配列と部品の仮外形のみ。回路、筐体、実部品の干渉、印刷公差は未検証。製造には使用しない。

- [ツール選定メモ](docs/tooling.md)

## 配列キャリブレーション

[ブラウザで配列エディターを開く](https://yattn.github.io/keyboard/)（GitHub Pages）。インストール不要で、編集・保存・実寸印刷ができる。試作案はブラウザ内に保存され、GitHubへ送信されない。STL/STEPの生成はローカルで行う。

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

[Web版3D形状調整](https://yattn.github.io/keyboard/shape.html)で、試作C4を回しながらケースの高さ・幅の余白・奥行きの余白を調整できる。上面と側面に寸法線を表示し、トラックボールの断面でケース底との位置関係を確認できる。2Dと共通のJSON・自動保存状態・名前付き保存案を使う。旧配列JSONも読み込める。

ローカルでは `mise run env` のあと、`mise run calibrate:3d` で `generated/shape.html` を生成する。詳しくは [3D形状調整](docs/shape-preview.md)を参照。

## 配列試作 C（暫定標準）

[試作C4の寸法JSON](trials/fan-C4.json) を2D・3Dエディターの初期設定とする。ケース高さ20mm、球露出25mm、キー上面32mm、球底5mm。PALMは28×20mm、中央高さ14.5mm、前後傾斜10°。既存のブラウザ保存案は維持する。2Dの「初期配置」、3Dの配列メニュー「試作C4」で標準案に戻せる。以前の[試作C](trials/balanced-C.json)・[試作C3](trials/fan-C3.json)もJSONから読み込める。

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

[Print mock](https://github.com/yattn/keyboard/actions/workflows/print-mock.yml) から共通JSONの薄肉ケース・球受け・固定PALMをSTL生成し、Artifacts の keyboard-print-mock を取得する。標準案はC4。ローカルは `mise run mock:env`、`mise run mock`。詳細は[印刷モック](docs/print-mock.md)。完成機CADではない。

## C4の筐体収容確認CAD

[製造モデルをブラウザで開く](https://yattn.github.io/keyboard/cad.html)。左右のプレートと底板を回転・拡大し、表示を切り替えて外寸を確認できる。表示に使っているSTLは部品ごとにダウンロードできる。

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の `c4-integration-cad` にSTL・STEPと収容確認レポートがそろう。ローカルでは `mise run cad:c4-integration` で生成する。モデルは部品の収容確認用。暫定寸法は [統合設計と未確定事項](docs/c4-integration.md) を参照。
