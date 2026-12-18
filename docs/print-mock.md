# 配列確認用の薄肉モック

手の位置と高さを確認するためのケース。電子部品や底板はなく、共通JSONに十字キーの座標があっても開口や機構はない。以下の印刷設定は薄肉モック専用。

**実筐体には `shell-*.stl` を使わない。** `yattn/keyboard` の対象コミットで `docs/c4-integration.md`（印刷と組立）と `docs/c4-dpad.md`（左の十字キー）を参照する。印刷承認後、底板の4点圧入は右の実筐体で無通電評価し、左は右の合格後に印刷する。

右上殻は天面を下にする。対象コミットの Layout check 成果物 `c4-integration-cad` の `c4-right-upper.stl` はX軸回りに180°回転する。右球受けは別体の `c4-right-cup.stl` を使い、対象版の印刷手順に従う。旧一体版のZIPは使用しない。

## 生成

[Print mock](https://github.com/yattn/keyboard/actions/workflows/print-mock.yml) の Run workflow で `shape` を空欄（標準）またはJSONのリポジトリ内パスにする。通常のCIでは標準の `keyboard-print-mock` のみを生成する。薄壁との比較が必要なときだけ手動実行で `compare_fast` を選ぶと、追加の `keyboard-print-mock-fast` と形状体積の比較を得られる。

```sh
mise run mock:env
mise run mock
```

出力は `generated/print-mock/`。再生成する場合は出力先を空にする。別案は `generated/keyboard-shape.json` に置いて `mise run mock:custom`。薄壁版は `mise run mock:fast`。

## 印刷

左右の `shell-*.stl` は上面がベッドに接する出力済みの向きで印刷する。取り外して反転し、通常MX軸・キーキャップ（PALMは左1.5U・右2.25U）を装着する。右の静的支持リップに40mm球を置く。保持機構がないため球を載せたまま持ち上げない。

対象コミットの `SPEC.md`（REQ-015）の機種・ノズル・標準積層を使う。モック専用の初期値はウォール3、インフィル0%、上下面各4層以上とする。薄壁版は側壁0.9mm、押出幅0.45mm・2ウォールを出発点とし、スライスで上面・壁・球受けの連続性を確認する。CF入り材料には耐摩耗ノズルを使う。

`report.json` は外寸と形状体積を記録する。使用材料量・印刷時間はスライサーで確認する。外周は統合筐体と同じ生成処理を使う。
