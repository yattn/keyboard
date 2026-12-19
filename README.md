# keyboard

右親指の40mmトラックボールと左右のパームスイッチを備えた無線分割キーボード。MX互換43キー、BMP Boost ×2、ZMK、左右各単3電池1本。

[設計エディター](https://yattn.github.io/keyboard/) · [仕様](SPEC.md) · [開発タスク](https://github.com/yattn/keyboard/issues)

## 試作

[底板の4点圧入](docs/c4-integration.md#印刷と組立)は、対象版の印刷承認後に**右の実筐体を無通電で**評価する。左は右の合格後。

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の**対象コミット**で成功した実行から成果物を取得する。公開エディターはmainの登録案。[底板](https://github.com/yattn/keyboard/issues/81)の専用試験片は不要。上殻・底板・位置確認板は別の生成回と混ぜない。[十字キーは別体ドーム式を採用](https://github.com/yattn/keyboard/issues/140)し、単体の再印刷は不要。

| 成果物 | 用途 |
|---|---|
| c4-integration-cad | 4点圧入の上殻・底板、右の別体球受け、電池蓋、位置確認板。十字キー別部品の印刷姿勢も同梱 |
| c4-editors | 同じ組立候補を登録した設計エディター（2D・3D・生成CAD・暫定PCB） |
| prototype-cad | 単3樹脂ダミー、電池蓋と受けの試験片、MX固定の試験片 |
| orbit-support-cad | 球支持・センサー保持部の試験片 |

[筐体の印刷と組立](docs/c4-integration.md) · [MX固定試験](docs/prototype-plate.md) · [十字キーの筐体統合案](docs/c4-dpad.md) · [折り返し爪式の電池蓋](docs/aa-hatch-trial.md) · [単3端子の寸法確認](docs/aa-contact-trial.md) · [球支持試験](docs/orbit40-support.md) · [薄肉ケースモック](docs/print-mock.md)

## ローカル開発

必要なツール: Podman（rootless）、mise。

```sh
mise run env
mise run validate
mise run test
mise run cad:env
mise run cad:test
mise run cad:c4-dpad
mise run pages
```

初回のCAD出力は `generated/c4-dpad/`。既存の出力は上書きしないので、再生成には新しい出力先を指定する。再生成とエディターの公開手順は [エディターガイド](docs/designer.md) を参照。

## 設計データ

- [keyboard-shape.json](design/keyboard-shape.json): [組立候補](docs/c4-dpad.md)の配置・寸法・電子部品位置。エディターとCADで共用
- [case.yaml](design/case.yaml): 筐体・プレート・締結・造形条件
- [electronics.yaml](design/electronics.yaml): 電子部品の収容寸法
- [aa-hatch.yaml](design/aa-hatch.yaml)・[aa-contact-test.yaml](design/aa-contact-test.yaml): 電池蓋と端子支持部の仮寸法
- [dpad-test.yaml](design/dpad-test.yaml): 共通PCB面の十字キー
- [orbit40-test.yaml](design/orbit40-test.yaml): 球支持・センサー
- [catalog.yaml](design/catalog.yaml): 部品カタログ・現行の保存形式ID

[開発規約](AGENTS.md)
