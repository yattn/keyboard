# keyboard

右親指の40mmトラックボールと左右のパームスイッチを備えた無線分割キーボード。MX互換43キー、BMP Boost ×2、ZMK、左右各単3電池1本。

[設計エディター](https://yattn.github.io/keyboard/) · [仕様](SPEC.md) · [開発タスク](https://github.com/yattn/keyboard/issues)

## 試作

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の main の成功した実行から成果物を取得する。

| 成果物 | 用途 |
|---|---|
| c4-integration-cad | 筐体・プレート・電池蓋・部品位置確認板のSTL/STEP |
| c4-editors | エディターとCADビューアー |
| c4-dpad-candidate | 十字キーを組み込んだC4の無通電CAD候補・エディター（本体印刷用ではない） |
| prototype-cad | MX固定、十字キー（`dpad-trial/`）、電池蓋（`aa-hatch-trial/`）の単体試験片 |
| orbit-support-cad | 球支持・センサー保持部の試験片 |

[筐体の印刷と組立](docs/c4-integration.md) · [MX固定試験](docs/prototype-plate.md) · [十字キー単体試験](docs/dpad-trial.md) · [十字キーの筐体統合案](docs/c4-dpad.md) · [電池蓋単体試験](docs/aa-hatch-trial.md) · [球支持試験](docs/orbit40-support.md) · [薄肉ケースモック](docs/print-mock.md)

## ローカル開発

必要なツール: Podman（rootless）、mise。

```sh
mise run env
mise run validate
mise run test
mise run cad:env
mise run cad:test
mise run cad:c4-integration
```

初回のCAD出力は `generated/c4-integration/`。既存の出力は上書きしないので、再生成には新しい出力先を指定する。再生成とエディターの公開手順は [エディターガイド](docs/designer.md) を参照。

## 設計データ

- [keyboard-shape.json](design/keyboard-shape.json): 標準の配置・寸法・電子部品位置
- [case.yaml](design/case.yaml): 筐体・プレート・締結・造形条件
- [electronics.yaml](design/electronics.yaml): 電子部品の収容寸法
- [orbit40-test.yaml](design/orbit40-test.yaml): 球支持・センサー
- [catalog.yaml](design/catalog.yaml): 部品カタログ・現行の保存形式ID

[開発規約](AGENTS.md)
