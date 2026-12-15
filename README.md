# keyboard

右親指の40mmトラックボールと左右のパームスイッチを備えた無線分割キーボード。MX互換43キー、BMP Boost ×2、ZMK、左右各単3電池1本。

[設計エディター](https://yattn.github.io/keyboard/) · [仕様](SPEC.md) · [開発タスク](https://github.com/yattn/keyboard/issues)

## 試作

[底板固定の現物評価と本体への反映・再検証](docs/c4-integration.md#印刷と組立)が済むまで本体は印刷しない。

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の**対象コミット**で成功した実行から成果物を取得する。公開エディターはmainの登録案。PRの試験片はmainや別の生成回と混ぜず、[底板](https://github.com/yattn/keyboard/issues/81)・[十字キー](https://github.com/yattn/keyboard/issues/110)の指定版を確認する。

| 成果物 | 用途 |
|---|---|
| c4-integration-cad | 十字キーと底板一体の単3電池ケースを組み込んだ無通電の干渉確認用組立候補。本体印刷用ではない |
| c4-editors | 同じ組立候補を登録した設計エディター（2D・3D・生成CAD・暫定PCB） |
| prototype-cad | 短い爪の底板外枠（`hard-seat-trial/`）、T字ピン付き十字キー（`dpad-plate-key/`）、単3樹脂ダミー、MX固定の試験片 |
| orbit-support-cad | 球支持・センサー保持部の試験片 |

[筐体の印刷と組立](docs/c4-integration.md) · [MX固定試験](docs/prototype-plate.md) · [十字キー単体試験](docs/dpad-trial.md) · [十字キーの筐体統合案](docs/c4-dpad.md) · [短スライド式電池蓋](docs/aa-hatch-trial.md) · [単3端子の寸法確認](docs/aa-contact-trial.md) · [球支持試験](docs/orbit40-support.md) · [薄肉ケースモック](docs/print-mock.md)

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
- [aa-hatch.yaml](design/aa-hatch.yaml)・[aa-contact-test.yaml](design/aa-contact-test.yaml): 短スライド蓋と端子支持部の仮寸法
- [dpad-test.yaml](design/dpad-test.yaml): 共通PCB面の十字キー
- [orbit40-test.yaml](design/orbit40-test.yaml): 球支持・センサー
- [catalog.yaml](design/catalog.yaml): 部品カタログ・現行の保存形式ID

[開発規約](AGENTS.md)
