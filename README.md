# keyboard

右親指で操作する19mmトラックボールと、左右のパームスイッチを備えた無線分割キーボード。

日常のプログラミングやPC操作に使いながら、手に合わせて改良を続けることを目指す。

## 特徴

- 左右分割、平面カラムスタッガード、53キー（MX互換・ホットスワップ）
- 右親指トラックボール（PMW3610）
- 左右の手のひらで操作するモーメンタリレイヤースイッチ
- XIAO nRF52840 Plus、ZMK、Bluetooth/USB
- 3Dプリント筐体、独立プレート
- YAMLを正本とするコードベースの設計

## 開発状況

要件定義完了。次は開発基盤の構築と配列・機能別試作。現時点では製造可能な設計や実機は存在しない。

- [仕様](SPEC.md)
- [開発計画](ROADMAP.md)
- [開発規約](AGENTS.md)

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

`generated/calibration.html` をFirefoxで開く。自由配置、左右連動、実寸校正、紙上試作に対応する。JSON保存で `generated/layout-candidate.json` に置く。

```sh
mise run calibrate:validate
mise run cad:trial
```

試作プレートは `generated/trial-cad/` に生成する。CADイメージがなければ先に `mise run cad:env`。試作案は正式YAMLや既存のCAD出力を変更しない。正式採用は仕様との整合を確認した別の変更で行う。旧形式（v1）の `calibrate:apply` は互換用で、新形式には使用しない。

- [エディター操作ガイド](docs/designer.md)

## 配列試作 A

次の実物評価には[試作A](docs/trial-ergonomic-a.md)（41キー・34mmボール）を使用する。正式仕様は評価後に更新する。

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
