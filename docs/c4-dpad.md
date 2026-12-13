# サターン風十字キーの筐体統合案（REQ-038 / HW-003）

左の操作円盤をPALM側へ寄せ、BMP Boostを左右とも電池側へ配置した、C4の無通電候補。43個のMXを維持する。標準C4と区別し、この候補を本体印刷や実PCBの発注には使わない。

## CADとエディター

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の `c4-dpad-candidate` を展開する。CAD側に組立STEPと検証レポート、エディター側に2D・3D・登録CADがある。登録CADの円盤・押圧部は組立座標にあり、印刷には `prototype-cad` → `dpad-trial/` の造形姿勢のファイルを使う。登録CADを見る場合はエディターのフォルダーを `python3 -m http.server --bind 127.0.0.1` で配信し、http://localhost:8000 を開く。ローカル生成は既存のCAD環境で `mise run cad:c4-dpad`。編集する場合は出力の `keyboard-shape.json` をエディターで開き、保存した共通JSONを、CAD環境で `python -m scripts.c4_integration --dpad --input … --output …` に渡す。

## 構造と評価

- 円盤と押圧部は[単体試験](dpad-trial.md)と同じ機構。上面の丸穴で球面支点を受け、下面の案内で押圧部の回り過ぎを抑える。
- 位置確認板に伝達部の逃げを設け、底側にラバー座を置く。ラバーの中央に穴を開けず、取り外せるようにする。実接点基板の代わりに無通電の支持面を使う。
- CADの傾動確認は芯ずれ0.15 mm・回転±1°までの標本。4°ねじったまま真っすぐ7°傾けた負例で、案内と干渉した。組立時は押圧部の向きを合わせ、引っ掛かった場合は力を加えない。角穴の実保持・ラバーの実ストロークと復帰は現物で確認する。
- 評価は[機構試験 #52](https://github.com/yattn/keyboard/issues/52)に従う。まず単体で着脱と保持、標準パッドとの大きさ・高さ比較、ラバーの無加工装着、上下左右・斜め・相反位置の押し込み・復帰を確かめる。本体はB2と右側の評価が済んでから。実接点の設計・通電は別工程。
