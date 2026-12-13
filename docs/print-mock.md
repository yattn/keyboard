# 配列確認用の薄肉モック

電子部品を含まない、手の位置・高さ確認用ケース。統合筐体の印刷は [機構試作](https://github.com/yattn/keyboard/blob/main/docs/c4-integration.md) を参照。

共通JSONに十字キーの座標があっても、薄肉モックには十字キーの開口や機構はない。傾動や着脱時の干渉は[十字キー統合案](https://github.com/yattn/keyboard/blob/main/docs/c4-dpad.md)で確認する。

## 生成

[Print mock](https://github.com/yattn/keyboard/actions/workflows/print-mock.yml) の Run workflow で `shape` を空欄（標準）またはJSONのリポジトリ内パスにする。通常のCIでは標準の `keyboard-print-mock` のみを生成する。薄壁との比較が必要なときだけ手動実行で `compare_fast` を選ぶと、追加の `keyboard-print-mock-fast` と形状体積の比較を得られる。

```sh
mise run mock:env
mise run mock
```

出力は `generated/print-mock/`。再生成する場合は出力先を空にする。別案は `generated/keyboard-shape.json` に置いて `mise run mock:custom`。薄壁版は `mise run mock:fast`。

## 印刷

左右の `shell-*.stl` は上面がベッドに接する出力済みの向きで印刷する。取り外して反転し、通常MX軸・キーキャップ（PALMは左1.5U・右2.25U）を装着する。右の静的支持リップに40mm球を置く。保持機構がないため球を載せたまま持ち上げない。

0.4mmノズル、積層0.20mm、ウォール3、インフィル0%、上下面各4層以上を初期値とする。薄壁版は側壁0.9mm、押出幅0.45mm・2ウォールを出発点とし、スライスで上面・壁・球受けの連続性を確認する。CF入り材料には耐摩耗ノズルを使う。

`report.json` は外寸と形状体積を記録する。使用材料量・印刷時間はスライサーで確認する。外周は統合筐体と同じ生成処理を使う。
