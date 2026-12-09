# 電気・機構の参考資料

## 採用部品

BMP Boost 2枚と14mm PAW3222マウスセンサーモジュール1枚を流用する。torabo-tsuki LPで同じ部品構成の製作実績がある。

| 資料 | 確認項目 |
|---|---|
| [BMP Boost](https://shop.yushakobo.jp/products/10737) | 電源、ピン、基板リビジョン |
| `sekigon-gonnoc/small-mouse-sensor-module` | センサー基板、レンズ、FPC、電源 |
| `sekigon-gonnoc/torabo-tsuki-lp` | build-guide.md、KiCad回路図、FreeCAD球ケース |
| `sekigon-gonnoc/zmk-keyboard-torabo-tsuki-lp` | config/west.yml、input-trackball snippet、左右shield |
| `sekigon-gonnoc/zmk-component-bmp-boost` | ボード定義・電源制御 |
| `sekigon-gonnoc/zmk-driver-paw3222` | センサー駆動・省電力設定 |

参考ファームウェアはZMK v0.3、BMP Boostコンポーネントv0.2、PAW3222ドライバーのtorabo-tsuki系統を使用している。参照コミット候補と電源・GPIO・KiCadパッド番号の照合結果は [電気設計候補](c4-electrical.md) に記録した。実際の依存リビジョンは互換性を確認してから固定する。FPCは参考構成で0.5mmピッチ6P。同じ基板リビジョンか確認し、回路図と信号電圧・電源経路を照合する。

## トラックボール

参考機の19mm・25mm球用ホルダーは40mm球に適合しない。C4の40mm球、固定セラミック球3点支持、PAW3222の取付位置を単体試作で検証する。既存の支持テスト片は design/orbit40-test.yaml と scripts/orbit_support.py を参照。支持球は窒化ケイ素3mmを初期候補とする。[3点支持の試験とセンサー配置](orbit40-support.md)を参照。保持と滑り抵抗、読み取り距離、ケース高さへの適合は未確認。

参考データを取り込む場合はライセンス・利用条件を確認する。

C4の4×6マトリクスとセンサーのGPIO候補は [電気設計候補](c4-electrical.md) を参照。
